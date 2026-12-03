// Live TV's buffer, the way a TiVo always recorded the channel you were on. When a
// live channel is tuned, the server records it from that moment into the media folder (the
// same 480p the DVR records, in Recordings/.inprogress), and the box watches from the
// recording, so pause, rewind and replay reach back to when you tuned in, up to half an
// hour, like a TiVo's. One buffer at a time: changing channels, standby, or ten minutes
// with nobody watching clears it.
// A recording whose picture stops coming in (a stream that hangs, or one that goes on
// with sound alone) is dropped after a while, and the box's next ask starts it over.
//
// The recording is a growing HLS playlist of four-second pieces (an EVENT playlist: it
// only ever adds). The box's player reads the playlist, seeks in it and follows it as it
// grows: a seek is a matter of which piece, so rewinding is as quick as changing channels.
// (One growing MPEG-TS file was tried first: ffmpeg seeks it by reading timestamps near
// its end, and following a growing file turned each of those reads into a wait for the
// next piece to land, 4 to 15 seconds a rewind.) Pieces older than the half hour (plus a
// margin) are deleted as it goes, so the disk holds about 32 minutes; the first piece
// stays, because the playlist's clock counts from it.
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import { spawn } from 'node:child_process';

const IDLE_MS = 10 * 60e3;
const STALL_MS = 20e3; // no new picture for this long: the recording is stuck (a live stream arrives every few seconds)
export const KEEP_MS = 30 * 60e3; // how far back rewind reaches (the box's own limit, live.js, is the same)
const KEEP_SECS = KEEP_MS / 1000 + 120; // what stays on disk: the half hour, plus a margin
const PIECE_SECS = 1; // a piece is cut at the first keyframe after this: one 48-frame GOP (1.6 s at 30 fps), so the first lands fast

export class LiveBuffer {
  constructor({ work, captureArgs, resolve, watching, ready }) {
    this.work = work;
    this.captureArgs = captureArgs;
    this.resolve = resolve;
    this.watching = watching; // (bufferId) => true while a player is reading it
    this.ready = ready;       // () => true while the media folder is there
    this.cur = null;
    setInterval(() => {
      if (this.cur && !this.watching(this.cur.id) && Date.now() - this.cur.touched > IDLE_MS) this.stop();
      if (this.cur) this.prune(this.cur);
    }, 60e3).unref();
    setInterval(() => {
      const b = this.cur;
      if (!b?.proc || b.dead || !this.stuck(b)) return;
      console.error(`[live] ${b.program}: no picture for ${STALL_MS / 1000} s; dropping the buffer`);
      b.dead = true;
      b.proc.kill('SIGKILL');
    }, 5e3).unref();
  }

  // Start buffering a live program (or keep the one already going), and wait for the
  // first moments to land. Resolves to { buf, start } (start: wall time of the buffer's
  // first second).
  async start(program) {
    const cur = this.cur;
    if (cur && cur.program === program && !cur.dead && !this.stuck(cur)) {
      cur.touched = Date.now();
      await cur.ready;
      return { buf: cur.id, start: cur.start };
    }
    this.stop();
    // only ever in the media folder: without it, live TV just plays without a buffer
    if (!this.ready()) throw new Error('the media folder is not available');
    fs.mkdirSync(this.work, { recursive: true });
    for (const f of fs.readdirSync(this.work)) if (f.startsWith('live-')) fs.rm(path.join(this.work, f), { force: true }, () => {});
    const id = crypto.randomUUID().slice(0, 8);
    const list = path.join(this.work, `live-${id}.m3u8`);
    const b = { id, program, list, start: Date.now(), touched: Date.now(), moved: Date.now(), dead: false, proc: null, pruned: 1 };
    this.cur = b;
    b.ready = (async () => {
      const url = await this.resolve(program);
      if (this.cur !== b) throw new Error('changed channel');
      // pieces and playlist are written under a temporary name and renamed when whole, so the
      // player never reads half of one
      const out = ['-f', 'hls', '-hls_time', String(PIECE_SECS), '-hls_list_size', '0', '-hls_playlist_type', 'event',
        '-hls_flags', 'temp_file', '-hls_segment_filename', path.join(this.work, `live-${id}-%05d.ts`), list];
      // ffmpeg's progress report (stdout) says whether the picture is still coming in; its
      // errors (stderr) are read too, or a pile of them would fill the pipe and stop it cold
      b.proc = spawn('ffmpeg', ['-hide_banner', '-loglevel', 'error', '-nostdin', '-progress', 'pipe:1', '-stats_period', '2',
        ...this.captureArgs(url, 24 * 3600, list, out)], { stdio: ['ignore', 'pipe', 'pipe'] });
      let frames = 0;
      let sound = 0;
      b.proc.stdout.setEncoding('utf8').on('data', (d) => {
        for (const [, k, v] of d.matchAll(/^(frame|out_time_us)=(\d+)$/gm)) {
          // a channel with no picture at all is judged by its sound
          if (k === 'frame' && +v > frames) { frames = +v; b.moved = Date.now(); }
          if (k === 'out_time_us' && +v > sound) { sound = +v; if (!frames) b.moved = Date.now(); }
        }
      });
      let err = '';
      b.proc.stderr.setEncoding('utf8').on('data', (d) => { err = (err + d).slice(-400); });
      b.proc.on('close', () => {
        if (!b.dead) console.error(`[live] ${program}: ${err.trim().split('\n').pop() || 'the stream ended'}`);
        b.dead = true;
      });
      b.start = b.moved = Date.now();
      // ready once the first piece is in the playlist
      for (let i = 0; i < 150 && !b.dead; i++) {
        let text = '';
        try { text = fs.readFileSync(list, 'utf8'); } catch { /* not written yet */ }
        if (text.includes('#EXTINF')) return;
        await new Promise((r) => setTimeout(r, 100));
      }
      if (b.dead) throw new Error('stream ended');
    })().catch((err) => { b.dead = true; throw err; });
    await b.ready;
    return { buf: id, start: b.start };
  }

  // the picture hasn't moved in a while
  stuck(b) { return Date.now() - b.moved > STALL_MS; }

  // Delete the pieces that have fallen out of the half hour (all but the first).
  prune(b) {
    let text;
    try { text = fs.readFileSync(b.list, 'utf8'); } catch { return; }
    const pieces = [];
    let secs = 0;
    for (const line of text.split('\n').map((l) => l.trim())) {
      if (line.startsWith('#EXTINF:')) secs += parseFloat(line.slice(8)) || 0;
      else if (line && !line.startsWith('#')) pieces.push({ file: line, end: secs });
    }
    while (b.pruned < pieces.length && pieces[b.pruned].end < secs - KEEP_SECS) {
      fs.rm(path.join(this.work, path.basename(pieces[b.pruned].file)), { force: true }, () => {});
      b.pruned++;
    }
  }

  stop() {
    const b = this.cur;
    if (!b) return;
    this.cur = null;
    b.dead = true;
    b.proc?.kill('SIGKILL');
    setTimeout(() => {
      fs.readdir(this.work, (err, files) => {
        for (const f of files || []) if (f.startsWith(`live-${b.id}`)) fs.rm(path.join(this.work, f), { force: true }, () => {});
      });
    }, 2000);
  }

  // what the player streams for a buffer: its playlist, followed while it's still recording
  playable(id) {
    const b = this.cur;
    if (!b || b.id !== id) return null;
    b.touched = Date.now();
    return { k: 'rec', list: b.list, d: (Date.now() - b.start) / 60e3, live: !b.dead, buf: id };
  }
}
