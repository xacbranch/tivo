// The box server. Serves the UI and streams programs: each film, episode, off-air
// recording or commercial is read from the media share, cut to 640x480 (letterboxed
// for 4:3) and encoded to H.264/AAC on the fly, starting at whatever second the
// schedule asks for. Live iptv-org channels go through the same pipeline. Clients
// ask by program id, never by path or URL, so the server only ever opens what's in
// ui/data/lineup.json.
import http from 'node:http';
import https from 'node:https';
import fs from 'node:fs';
import path from 'node:path';
import os from 'node:os';
import { spawn, spawnSync } from 'node:child_process';
import crypto from 'node:crypto';
import { fileURLToPath } from 'node:url';
import { Weather } from './weather.js';
import { GolfReport } from './golf.js';
import { plutoUrl, plutoGuide } from './pluto.js';
import { DVR } from './dvr.js';
import { LiveBuffer } from './livebuffer.js';
import { IAProxy } from './ia.js';

const here = path.dirname(fileURLToPath(import.meta.url));
const root = path.join(here, 'ui');
const port = Number(process.env.PORT) || 8640;
const host = process.env.HOST || '127.0.0.1';
// your own videos (folder() channels) and the DVR's recordings; default ./media
const mediaRoot = process.env.MEDIA_ROOT || path.join(here, 'media');
if (!process.env.MEDIA_ROOT) fs.mkdirSync(mediaRoot, { recursive: true });
// a Plex library's files (programs with lib: paths, from tools/plex.py), usually a mounted share
const libraryRoot = process.env.LIBRARY_ROOT || '/Volumes/PlexMediaServer';
const lineupPath = path.join(root, 'data', 'lineup.json');
const cacheDir = path.join(here, 'tools', '.cache', 'weather');
const weather = new Weather(cacheDir);
const golf = new GolfReport(weather);

const TYPES = {
  '.html': 'text/html; charset=utf-8', '.js': 'text/javascript; charset=utf-8', '.css': 'text/css; charset=utf-8',
  '.json': 'application/json', '.svg': 'image/svg+xml', '.png': 'image/png', '.webp': 'image/webp',
  '.wav': 'audio/wav', '.mp4': 'video/mp4', '.vtt': 'text/vtt; charset=utf-8',
};

// ── encoder: hardware where it's known to work, libx264 otherwise ─────────────
const encoders = spawnSync('ffmpeg', ['-hide_banner', '-encoders'], { encoding: 'utf8' }).stdout || '';
const ENCODER = process.env.ENCODER || (os.platform() === 'linux' && encoders.includes('h264_v4l2m2m') ? 'h264_v4l2m2m' : 'libx264');
const VIDEO_ARGS = {
  libx264: ['-c:v', 'libx264', '-preset', 'veryfast', '-tune', 'zerolatency', '-crf', '21', '-maxrate', '2500k', '-bufsize', '5000k'],
  h264_videotoolbox: ['-c:v', 'h264_videotoolbox', '-b:v', '2500k', '-realtime', '1'],
  h264_v4l2m2m: ['-c:v', 'h264_v4l2m2m', '-b:v', '2500k'],
}[ENCODER];
const HWDEC = os.platform() === 'darwin' ? ['-hwaccel', 'videotoolbox'] : [];

// square the pixels, fit inside 640x480, pad the rest black
const FIT = 'scale=trunc(iw*sar/2)*2:ih,setsar=1,scale=640:480:force_original_aspect_ratio=decrease:force_divisible_by=2,'
  + 'pad=640:480:-1:-1:color=black,format=yuv420p';
// Off-air recordings and commercials are 4:3 broadcasts, whatever shape the file
// was saved in (720x480 with square pixels, or stretched to 1920x1080): crop any
// pillarbox bars the build found and fill the screen. yadif only touches frames
// flagged interlaced, as VHS captures often are.
const fill43 = (p) => `yadif=deint=interlaced,${p.box ? `crop=${p.box[0]}:ih:${p.box[1]}:0,` : ''}`
  + 'scale=640:480,setsar=1,format=yuv420p';
const MP4_OUT = ['-g', '48', '-keyint_min', '48', '-sc_threshold', '0', '-c:a', 'aac', '-ac', '2', '-ar', '48000', '-b:a', '160k',
  '-f', 'mp4', '-movflags', 'frag_keyframe+empty_moov+default_base_moof', '-avoid_negative_ts', 'make_zero', 'pipe:1'];
// Level the sound of files like a cable headend. Films are mixed quiet and wide (often
// -40 LUFS and below) next to commercials at -14, so a CRT's speaker either can't get
// loud enough or the ads blast. The TV's own remote does the volume, so the box sends
// everything as loud as it goes without distorting: loudnorm levels to -11, then a
// limited +4 dB lands near -9. loudnorm looks 3 s ahead, which a file's 10 s opening
// burst covers; live streams arrive in real time and are left alone.
const LEVEL = ['-af', 'aformat=channel_layouts=stereo,loudnorm=I=-11:LRA=7:TP=-1,volume=4dB,'
  + 'alimiter=limit=0.93:attack=3:release=80:level=false,aresample=48000'];
// A live stream: a second of it tells ffmpeg all it needs (the default probes five), and a
// rendition pinned to a local playlist (oneRendition) reaches its pieces over https.
const HLS_IN = ['-analyzeduration', '1000000', '-probesize', '1000000', '-protocol_whitelist', 'file,http,https,tcp,tls,crypto,data'];
const RECONNECT = ['-reconnect', '1', '-reconnect_streamed', '1', '-reconnect_delay_max', '5', '-rw_timeout', '15000000'];
const liveInput = (u) => [...(u.startsWith('http') ? RECONNECT : []), ...HLS_IN, '-i', u];

// ── lineup (re-read when the build rewrites it) ───────────────────────────────
let lineup = { mtime: 0, programs: {}, channels: [], ia: new Set() };
function current() {
  const { mtimeMs } = fs.statSync(lineupPath);
  if (mtimeMs !== lineup.mtime) {
    const l = JSON.parse(fs.readFileSync(lineupPath, 'utf8'));
    lineup = { mtime: mtimeMs, programs: l.programs, channels: l.channels,
      ia: new Set(Object.values(l.programs).map((p) => p.ia).filter(Boolean)) };
  }
  return lineup;
}

// archive.org files reach ffmpeg through the box (ia.js): only ones the lineup names
const ia = new IAProxy({ dir: path.join(here, 'tools', '.cache', 'ia'), port, allowed: (file) => current().ia.has(file) });

function program(id) {
  if (id.startsWith('rec:')) return dvr.playable(id.slice(4));
  if (id.startsWith('buf:')) return liveBuffer.playable(id.slice(4));
  return current().programs[id];
}

// the channel a live program airs on
function channelOf(id) {
  const ch = current().channels.find((c) => c.live && Object.values(c.pools).some((p) => p.items?.includes(id)));
  return ch && { num: ch.num, call: ch.call, name: ch.name };
}

// a live channel's stream address right now (Pluto's are made per session), down to one rendition
function liveUrl(p) {
  return (p.u.startsWith('pluto:') ? plutoUrl(p.u.slice(6)) : Promise.resolve(p.u)).then(oneRendition);
}

// One rendition of a live stream, not the whole menu. Handed a master playlist, ffmpeg
// opens every rendition on it and reads seconds of each before it will start (6-9 s on
// PBS's four and Pluto's five; one rendition starts in about a second), and it takes
// the picture from the sharpest and the sound from the first: two downloads it lines up
// by timestamp, which freeze the picture for as long as the channel's clock jumps back
// (a free channel's EXT-X-DISCONTINUITY at a new episode or an ad). So the box picks one
// rendition itself: the smallest at least 480 lines tall (the box shows 480), else the
// tallest; without sizes on the menu, the lowest bandwidth from 1.4 Mb/s up. Its sound is
// usually in its own files; when the menu says it isn't (a codecs list with no audio),
// a two-line playlist of the rendition and its default sound is written for ffmpeg.
// Any trouble reading the menu keeps the master.
const hlsDir = path.join(here, 'tools', '.cache', 'hls');
async function oneRendition(url) {
  let text;
  let base = url;
  try {
    const res = await fetch(url, { signal: AbortSignal.timeout(5000) });
    if (!res.ok) return url;
    text = await res.text();
    base = res.url || url;
  } catch {
    return url;
  }
  if (!text.includes('#EXT-X-STREAM-INF:')) return url;
  const lines = text.split(/\r?\n/);
  const renditions = [];
  lines.forEach((line, i) => {
    if (!line.startsWith('#EXT-X-STREAM-INF:')) return;
    const uri = lines.slice(i + 1).find((l) => l.trim() && !l.startsWith('#'))?.trim();
    const codecs = line.match(/CODECS="([^"]*)"/)?.[1] || '';
    if (!uri || (codecs && !/avc|hvc|hev|vp0?9|av01/i.test(codecs))) return; // no picture in it
    renditions.push({ line, uri, codecs, h: Number(line.match(/RESOLUTION=\d+x(\d+)/)?.[1]) || 0,
      bw: Number(line.match(/[:,]BANDWIDTH=(\d+)/)?.[1]) || 0, audio: line.match(/AUDIO="([^"]*)"/)?.[1] });
  });
  let pick;
  if (renditions.some((r) => r.h)) {
    const tall = renditions.filter((r) => r.h >= 480);
    pick = (tall.length ? tall : renditions).sort((a, b) => (tall.length ? a.h - b.h : b.h - a.h) || b.bw - a.bw)[0];
  } else {
    const enough = renditions.filter((r) => r.bw >= 1400000);
    pick = (enough.length ? enough : renditions).sort((a, b) => (enough.length ? a.bw - b.bw : b.bw - a.bw))[0];
  }
  if (!pick) return url;
  const abs = (u) => { try { return new URL(u, base).href; } catch { return u; } };
  const sounds = lines.filter((l) => l.startsWith('#EXT-X-MEDIA:') && l.includes('TYPE=AUDIO') && l.includes('URI="')
    && pick.audio && l.includes(`GROUP-ID="${pick.audio}"`));
  if (!sounds.length || !pick.codecs || /mp4a|ac-3|ec-3|opus|flac/i.test(pick.codecs)) return abs(pick.uri);
  const sound = sounds.find((l) => l.includes('DEFAULT=YES')) || sounds[0];
  const list = ['#EXTM3U', ...lines.filter((l) => /^#EXT-X-(VERSION|INDEPENDENT-SEGMENTS)/.test(l)),
    sound.replace(/URI="([^"]*)"/, (_, u) => `URI="${abs(u)}"`),
    pick.line.replace(/,?(SUBTITLES|CLOSED-CAPTIONS)="[^"]*"/g, ''), abs(pick.uri), ''].join('\n');
  fs.mkdirSync(hlsDir, { recursive: true });
  const file = path.join(hlsDir, `${crypto.createHash('md5').update(list).digest('hex').slice(0, 12)}.m3u8`);
  fs.writeFileSync(file, list);
  return file;
}

// files that ship with the box (the weather channel's music)
function appFile(rel) {
  const file = path.resolve(here, rel);
  if (!file.startsWith(path.join(here, 'sounds') + path.sep)) throw new Error('outside sounds');
  return file;
}

// a program's file: under MEDIA_ROOT (f), or in the library (lib)
function mediaFile(p) {
  const base = p.lib ? libraryRoot : mediaRoot;
  const file = path.resolve(base, p.lib || p.f);
  if (!file.startsWith(path.resolve(base) + path.sep)) throw new Error('outside media root');
  return file;
}

// Where a program's picture comes from: a file under MEDIA_ROOT or in the library, or
// (p.ia: "identifier/file") streamed from archive.org as it plays, never saved. Seeking is
// HTTP ranges, so joining mid-episode costs a second or two; a dropped connection picks up
// where it was.
// An episode filed in parts (Plex's stacked "- pt1", "- pt2") plays as one, through ffmpeg's
// concat list, so seeking and the timeline run across the whole half hour.
// The list starts in the part t falls in, at that point (its inpoint), rather than seeking the
// joined input with -ss: with -readrate, ffmpeg paces a seeked concat from its start, so a
// tune-in halfway through would wait minutes for its first frame.
const partsDir = path.join(here, 'tools', '.cache', 'parts');
const partSecs = new Map();
function partSeconds(file) {
  if (!partSecs.has(file)) {
    const out = spawnSync('ffprobe', ['-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', file], { encoding: 'utf8' }).stdout;
    partSecs.set(file, parseFloat(out) || 0);
  }
  return partSecs.get(file);
}
function partsInput(p, t = 0) {
  const files = p.parts.map((lib) => mediaFile({ lib }));
  let i = 0;
  while (i < files.length - 1 && t >= partSeconds(files[i])) t -= partSeconds(files[i++]);
  const lines = files.slice(i).map((f, k) => `file '${f.replace(/'/g, "'\\''")}'${k === 0 && t > 0 ? `\ninpoint ${t.toFixed(2)}` : ''}`);
  fs.mkdirSync(partsDir, { recursive: true });
  const list = path.join(partsDir, `${crypto.createHash('md5').update(lines.join('\n')).digest('hex').slice(0, 12)}.txt`);
  fs.writeFileSync(list, lines.join('\n') + '\n');
  return ['-f', 'concat', '-safe', '0', '-i', list];
}

function source(p) {
  if (p.parts?.length > 1) return partsInput(p);
  // the live buffer: a growing HLS playlist of its pieces, read from its first piece's clock
  // (so -ss means seconds since tune-in) and followed as it grows; it ends ~30 s after the
  // recording stops adding pieces
  if (p.list) return ['-live_start_index', '0', '-m3u8_hold_counters', '8', '-i', p.list];
  if (!p.ia) return ['-i', p.abs || mediaFile(p)];
  return ['-reconnect', '1', '-reconnect_on_network_error', '1', '-reconnect_delay_max', '10', '-rw_timeout', '20000000', '-i', ia.url(p.ia)];
}

// ── processes: one playback stream at a time (it's one TV), latest frame wins ──
const active = { play: null, frame: null, subs: null };
function run(kind, args, res, type, tag = null) {
  if (active[kind]) active[kind].kill('SIGKILL');
  const proc = spawn('ffmpeg', ['-hide_banner', '-loglevel', 'error', '-nostdin', ...args]);
  proc.tag = tag; // the live buffer it's reading, if any
  active[kind] = proc;
  let started = false;
  let err = '';
  proc.stdout.once('data', () => { started = true; });
  proc.stderr.on('data', (d) => { err += d; });
  res.writeHead(200, { 'Content-Type': type, 'Cache-Control': 'no-store' });
  proc.stdout.pipe(res);
  const stop = () => proc.kill('SIGKILL');
  res.on('close', stop);
  proc.on('close', (code) => {
    if (active[kind] === proc) active[kind] = null;
    // name the input, so a failure says which file or stream it was
    if (code && !started && err) console.error(`[${kind}] ${String(args[args.indexOf('-i') + 1]).split('?')[0]}: ${err.trim().split('\n').pop()}`);
    res.end();
  });
}

// radio: audio only, in the same fragmented MP4 so the same <video> element plays it
const RADIO_OUT = ['-vn', '-c:a', 'aac', '-ac', '2', '-ar', '48000', '-b:a', '160k',
  '-f', 'mp4', '-movflags', 'empty_moov+default_base_moof', '-frag_duration', '1000000', 'pipe:1'];

// The weather channel's music loops all day like a station, so tuning in joins a
// song already under way. ffmpeg's concat list starts at the right second.
function musicArgs(p) {
  const total = p.music.reduce((n, m) => n + m.secs, 0);
  let at = (Date.now() / 1000) % total;
  let i = 0;
  while (at >= p.music[i].secs) { at -= p.music[i].secs; i++; }
  const lines = [];
  for (let n = 0; n < p.music.length * 30; n++) {
    lines.push(`file '${appFile(p.music[(i + n) % p.music.length].f).replace(/'/g, "'\\''")}'`);
    if (n === 0) lines.push(`inpoint ${at.toFixed(2)}`);
  }
  const list = path.join(cacheDir, 'music.txt');
  fs.writeFileSync(list, lines.join('\n') + '\n');
  return ['-readrate', '1', '-readrate_initial_burst', '3', '-f', 'concat', '-safe', '0', '-i', list, ...RADIO_OUT];
}

function playArgs(p, t) {
  if (p.k === 'weather') return musicArgs(p);
  if (p.k === 'rec') {
    // a DVR recording is already the box's 480p, so it streams as is; one still being
    // written is followed as it grows (the live buffer's playlist follows itself)
    return ['-readrate', '1.5', '-readrate_initial_burst', '10', '-readrate_catchup', '20',
      ...(p.live && p.abs ? ['-follow', '1', '-rw_timeout', '20000000'] : []), '-ss', String(t), ...source(p),
      '-map', '0:v:0', '-map', '0:a:0?', '-c', 'copy', '-bsf:a', 'aac_adtstoasc', '-f', 'mp4', '-movflags', 'frag_keyframe+empty_moov+default_base_moof',
      '-avoid_negative_ts', 'make_zero', 'pipe:1'];
  }
  if (p.k === 'radio') {
    return ['-reconnect', '1', '-reconnect_streamed', '1', '-reconnect_delay_max', '5', '-rw_timeout', '15000000',
      '-i', p.u, ...RADIO_OUT];
  }
  if (p.k === 'live') return [...liveInput(p.u), '-vf', FIT, ...VIDEO_ARGS, ...MP4_OUT];
  // a quick burst so the picture starts at once, then about real time, so a stream never
  // runs far ahead of the viewer (or transcodes a whole film nobody is watching).
  // A commercial is one spot inside a file (a reel of breaks): it starts at its
  // offset and stops at its end.
  const spot = p.k === 'ad';
  const input = [...HWDEC, '-readrate', '1.5', '-readrate_initial_burst', '10', '-readrate_catchup', '20',
    ...(p.parts?.length > 1 ? partsInput(p, t) : ['-ss', String(spot ? p.o + t : t), ...source(p)]),
    ...(spot ? ['-t', String(Math.max(0.5, p.len - t))] : [])];
  const audio = ['-map', p.ai != null ? `0:${p.ai}` : '0:a:0?'];
  const fit = p.k === 'tape' || spot ? fill43(p) : FIT;
  // picture-based subtitles (Blu-ray PGS, DVD VobSub) get burned in; text ones are drawn by the UI
  const video = p.sub?.k === 'image'
    ? ['-filter_complex', `[0:V:0][0:${p.sub.i}]overlay=(W-w)/2:H-h:format=auto,${fit}[v]`, '-map', '[v]']
    : ['-map', '0:V:0', '-vf', fit];
  return [...input, ...video, ...audio, ...LEVEL, ...VIDEO_ARGS, ...MP4_OUT];
}

// ── DVR and the live buffer ──────────────────────────────────────────────────
// Both record a live channel the same way: the box's 480p, as MPEG-TS, into a hidden
// folder of the media folder (Recordings/.inprogress), which media servers like Plex skip.
const work = process.env.DVR_WORK || path.join(mediaRoot, 'Recordings', '.inprogress');
const resolveLive = (id) => { const p = current().programs[id]; return p?.k === 'live' ? liveUrl(p) : Promise.reject(new Error('not a live channel')); };
// out: the output, one MPEG-TS file unless the caller says otherwise (the live buffer writes pieces)
const captureArgs = (u, secs, file, out = ['-f', 'mpegts', file]) => [...liveInput(u), '-sn', '-dn', '-vf', FIT, ...VIDEO_ARGS,
  '-g', '48', '-keyint_min', '48', '-c:a', 'aac', '-ac', '2', '-ar', '48000', '-b:a', '160k', '-t', String(secs), ...out];
const dvr = new DVR({ root: mediaRoot, work, resolve: resolveLive, captureArgs });
const liveBuffer = new LiveBuffer({ work, resolve: resolveLive, captureArgs, watching: (id) => active.play?.tag === id,
  ready: () => dvr.ready });

// ── the library share: put it back when it drops ─────────────────────────────
// A library on a network share drops now and then (a NAS restart, a network blip) and
// macOS doesn't reconnect it. With LIBRARY_SHARE set (smb://user@host/share; the login
// comes from the keychain), while the share is out of the mount table the box asks
// macOS's mounter for it again: every minute at first, every five after ten minutes.
// Without a saved login the mounter waits on a hidden password dialog, so each try gets
// 45 seconds, and the first that fails puts Finder's login window up on the Mac's screen
// instead (once an outage; ten quiet minutes for someone to type it).
// The mount table, not the folder, says whether it's there: a share that has gone away
// can hang anything that reads it.
const SHARE = process.env.LIBRARY_SHARE;
let mounting = false;
let shareDown = 0;
let nextMount = 0;
let asked = false;
function keepShare() {
  if (mounting || !SHARE || os.platform() !== 'darwin' || !libraryRoot.startsWith('/Volumes/')) return;
  const now = Date.now();
  const mounted = (spawnSync('/sbin/mount', { encoding: 'utf8' }).stdout || '').includes(` on ${libraryRoot} (`);
  if (mounted) {
    if (shareDown) console.log(`[share] ${libraryRoot} is back (${Math.round((now - shareDown) / 60e3)} min out)`);
    shareDown = 0;
    asked = false;
    return;
  }
  if (!shareDown) { shareDown = now; console.error(`[share] ${libraryRoot} isn't mounted; reconnecting ${SHARE}`); }
  if (now < nextMount) return;
  nextMount = now + (now - shareDown < 10 * 60e3 ? 60e3 : 5 * 60e3);
  mounting = true;
  const proc = spawn('osascript', ['-e', `mount volume "${SHARE}"`], { stdio: 'ignore' });
  const timer = setTimeout(() => proc.kill(), 45e3);
  proc.on('close', (code) => {
    clearTimeout(timer);
    mounting = false;
    if (code === 0 || asked) return;
    asked = true;
    nextMount = Date.now() + 10 * 60e3;
    console.error('[share] no saved login: asking on the Mac\'s screen');
    spawn('open', [SHARE], { stdio: 'ignore' });
  });
}
setInterval(keepShare, 30e3).unref();
keepShare();

// GET /api/live?id=<live program> starts (or keeps) the buffer: { buf, start };
// POST /api/live/stop clears it.
async function liveApi(req, url, res) {
  if (url.pathname === '/api/live/stop') { liveBuffer.stop(); return json(res, 200, {}); }
  try {
    return json(res, 200, await liveBuffer.start(url.searchParams.get('id') || ''));
  } catch (err) {
    return json(res, 502, { error: err.message });
  }
}

function readJson(req) {
  return new Promise((resolve, reject) => {
    let body = '';
    req.on('data', (c) => { body += c; if (body.length > 16384) req.destroy(); });
    req.on('end', () => { try { resolve(JSON.parse(body || '{}')); } catch (err) { reject(err); } });
    req.on('error', reject);
  });
}

const json = (res, code, obj) => { res.writeHead(code, { 'Content-Type': 'application/json', 'Cache-Control': 'no-store' }); res.end(JSON.stringify(obj)); };

// GET the list; POST { program, start, end, title, ep, desc } to record; POST /api/dvr/stop
// and DELETE with ?rid= to stop or delete.
async function dvrApi(req, url, res) {
  const rid = url.searchParams.get('rid');
  if (req.method === 'GET') return json(res, 200, { tuners: 2, ready: dvr.ready, items: dvr.list() });
  if (req.method === 'DELETE') return json(res, dvr.remove(rid) ? 200 : 404, {});
  if (req.method === 'POST' && url.pathname === '/api/dvr/stop') return json(res, dvr.stop(rid) ? 200 : 404, {});
  if (req.method !== 'POST') return json(res, 405, {});
  const b = await readJson(req);
  const p = current().programs[b.program];
  const channel = p?.k === 'live' && channelOf(b.program);
  if (!channel) return json(res, 400, { error: 'not a live channel' });
  const r = dvr.add({ program: b.program, channel, title: String(b.title || channel.name).slice(0, 120),
    ep: String(b.ep || '').slice(0, 120), desc: String(b.desc || '').slice(0, 600), start: Number(b.start), end: Number(b.end) });
  return json(res, r.error ? 409 : 200, r);
}

// What's on the Pluto channels, from Pluto's guide: { programId: [{ start, end, title, ep, desc }] }
let epg = { at: 0, data: {} };
async function epgApi(res) {
  if (Date.now() - epg.at > 20 * 60e3) {
    const live = Object.entries(current().programs).filter(([, p]) => p.k === 'live' && p.u.startsWith('pluto:'));
    try {
      const byChannel = await plutoGuide(live.map(([, p]) => p.u.slice(6)), 24);
      epg = { at: Date.now(), data: Object.fromEntries(live.map(([id, p]) => [id, byChannel[p.u.slice(6)] || []])) };
    } catch (err) {
      console.error(`[epg] ${err.message}`);
      epg.at = Date.now() - 15 * 60e3; // try again in five minutes
    }
  }
  json(res, 200, epg.data);
}

function api(url, res) {
  const id = url.searchParams.get('id');
  const t = Math.max(0, Number(url.searchParams.get('t')) || 0);
  const p = id && program(id);
  if (!p || (!['live', 'radio', 'weather'].includes(p.k) && !p.f && !p.lib && !p.abs && !p.ia && !p.list)) return res.writeHead(404).end('no such program');

  switch (url.pathname) {
    case '/api/play':
      if (p.k === 'live') {
        return liveUrl(p)
          .then((u) => run('play', playArgs({ ...p, u }, t), res, 'video/mp4'))
          .catch((err) => { console.error(`[live] ${err.message}`); if (!res.headersSent) res.writeHead(502).end(); });
      }
      return run('play', playArgs(p, t), res, 'video/mp4', p.buf);
    case '/api/nowplaying':
      if (p.k !== 'radio') return res.writeHead(404).end();
      return nowPlaying(id, p.u).then((title) => {
        res.writeHead(200, { 'Content-Type': 'application/json', 'Cache-Control': 'no-store' });
        res.end(JSON.stringify({ title }));
      });
    case '/api/weather':
      if (p.k !== 'weather') return res.writeHead(404).end();
      return (p.style === 'golf' ? golf.report(p) : weather.report(p)).then((report) => {
        res.writeHead(200, { 'Content-Type': 'application/json', 'Cache-Control': 'no-store' });
        res.end(JSON.stringify(report));
      });
    case '/api/radar':
      if (p.k !== 'weather') return res.writeHead(404).end();
      return weather.radar(p).then((r) => {
        if (!r) return res.writeHead(503).end();
        res.writeHead(200, { 'Content-Type': 'image/png', 'Cache-Control': 'no-store', 'X-Radar-Time': String(r.at) });
        res.end(r.png);
      });
    case '/api/frame':
      if (p.k === 'live' || p.k === 'radio' || p.k === 'weather') return res.writeHead(404).end();
      return run('frame', ['-ss', String(p.k === 'ad' ? p.o + t : t), ...source(p), '-map', '0:V:0', '-frames:v', '1',
        '-vf', p.k === 'tape' || p.k === 'ad' ? fill43(p) : FIT,
        '-q:v', '4', '-f', 'image2', '-c:v', 'mjpeg', 'pipe:1'], res, 'image/jpeg');
    case '/api/subs': {
      // a window of a text subtitle track as WebVTT, timed from t
      if (p.sub?.k !== 'text') return res.writeHead(404).end();
      const d = Math.min(1800, Number(url.searchParams.get('d')) || 600);
      // one at a time: each reads minutes of the file, and a pile of them starves the picture
      if (active.subs) active.subs.kill('SIGKILL');
      const proc = active.subs = spawn('ffmpeg', ['-hide_banner', '-loglevel', 'error', '-nostdin', '-ss', String(t), '-i', mediaFile(p),
        '-t', String(d), '-map', `0:${p.sub.i}`, '-c:s', 'webvtt', '-f', 'webvtt', 'pipe:1']);
      proc.on('close', () => { if (active.subs === proc) active.subs = null; });
      res.writeHead(200, { 'Content-Type': TYPES['.vtt'], 'Cache-Control': 'no-store' });
      proc.stdout.pipe(res);
      res.on('close', () => proc.kill('SIGKILL'));
      return;
    }
    default:
      return res.writeHead(404).end();
  }
}

// ── radio now-playing: read the first ICY metadata block (StreamTitle) ───────
const titles = new Map();
function nowPlaying(id, url) {
  const hit = titles.get(id);
  if (hit && Date.now() - hit.at < 15000) return Promise.resolve(hit.title);
  return icyTitle(url).then((title) => { titles.set(id, { title, at: Date.now() }); return title; });
}

function icyTitle(url, redirects = 4) {
  return new Promise((resolve) => {
    const get = url.startsWith('https:') ? https.get : http.get;
    const req = get(url, { headers: { 'Icy-MetaData': '1', 'User-Agent': 'TiVoBox/1.0' } }, (res) => {
      if (res.statusCode >= 300 && res.statusCode < 400 && res.headers.location && redirects) {
        res.resume();
        req.destroy();
        return resolve(icyTitle(new URL(res.headers.location, url).href, redirects - 1));
      }
      const every = Number(res.headers['icy-metaint']);
      if (!every) { req.destroy(); return resolve(''); }
      // the first blocks can be empty (some stations only fill one in every few seconds):
      // read on until one names the song, within the timeout
      let buf = Buffer.alloc(0);
      res.on('data', (chunk) => {
        buf = Buffer.concat([buf, chunk]);
        while (buf.length > every) {
          const len = buf[every] * 16;
          if (buf.length < every + 1 + len) return;
          const meta = buf.subarray(every + 1, every + 1 + len).toString('utf8');
          buf = buf.subarray(every + 1 + len);
          // some stations sign their titles ("Artist - Song | station.com"): the card wants the song
          // the value runs to the closing "';" (titles have apostrophes: I'll Be Home for Christmas)
          const title = ((/StreamTitle='(.*?)';/.exec(meta) || /StreamTitle='([^']*)'/.exec(meta) || [])[1] || '')
            .replace(/\s*\|\s*[\w.-]+\.[a-z]{2,}\s*$/i, '');
          if (title) { req.destroy(); return resolve(title); }
        }
      });
    });
    req.on('error', () => resolve(''));
    req.setTimeout(8000, () => { req.destroy(); resolve(''); });
  });
}

// ── static files (with byte ranges for the placeholder clips) ────────────────
function serveStatic(pathname, req, res) {
  let file = path.join(root, path.normalize(decodeURIComponent(pathname)));
  if (!file.startsWith(root)) return res.writeHead(403).end();
  if (fs.existsSync(file) && fs.statSync(file).isDirectory()) file = path.join(file, 'index.html');
  if (!fs.existsSync(file) || path.basename(file).startsWith('._')) return res.writeHead(404).end('not found');
  const { size, mtime } = fs.statSync(file);
  // Last-Modified lets the browser keep what hasn't changed (no-cache means ask, not refetch),
  // and the box notice a rebuilt lineup (app.js checks it)
  const stamp = new Date(Math.floor(mtime.getTime() / 1000) * 1000);
  if (req.headers['if-modified-since'] && new Date(req.headers['if-modified-since']) >= stamp) return res.writeHead(304).end();
  const headers = { 'Content-Type': TYPES[path.extname(file)] || 'application/octet-stream', 'Accept-Ranges': 'bytes', 'Cache-Control': 'no-cache',
    'Last-Modified': stamp.toUTCString() };
  const range = /bytes=(\d*)-(\d*)/.exec(req.headers.range || '');
  if (range) {
    const start = range[1] ? Number(range[1]) : 0;
    const end = range[2] ? Math.min(Number(range[2]), size - 1) : size - 1;
    res.writeHead(206, { ...headers, 'Content-Range': `bytes ${start}-${end}/${size}`, 'Content-Length': end - start + 1 });
    return fs.createReadStream(file, { start, end }).pipe(res);
  }
  res.writeHead(200, { ...headers, 'Content-Length': size });
  fs.createReadStream(file).pipe(res);
}

http.createServer((req, res) => {
  const url = new URL(req.url, 'http://localhost');
  try {
    if (url.pathname === '/api/dvr' || url.pathname === '/api/dvr/stop') {
      return dvrApi(req, url, res).catch((err) => { console.error(`[dvr] ${err.message}`); if (!res.headersSent) json(res, 400, {}); });
    }
    if (url.pathname === '/api/epg') return epgApi(res);
    if (url.pathname === '/api/live' || url.pathname === '/api/live/stop') return liveApi(req, url, res);
    if (url.pathname.startsWith('/api/')) return api(url, res);
    if (url.pathname.startsWith('/ia/')) return ia.serve(req, res, url.pathname.slice(4).split('/').map(decodeURIComponent).join('/'));
    serveStatic(url.pathname, req, res);
  } catch (err) {
    console.error(err.message);
    if (!res.headersSent) res.writeHead(500).end();
  }
}).listen(port, host, () => {
  console.log(`TiVo box → http://${host}:${port}  (listings: /listings.html, design board: /design.html)`);
  console.log(`media: ${mediaRoot}  encoder: ${ENCODER}`);
});
