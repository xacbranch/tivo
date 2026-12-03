// archive.org, by way of the box. Every archive.org program streams from
// https://archive.org/download/<item>/<file>. Each request there is answered with a
// redirect to the storage server that holds the file (two TLS handshakes, about a
// second), and before the first frame ffmpeg has to read the MP4's index (its moov atom,
// 1-5 MB in this lineup) at archive.org's 1-3 MB/s. That came to 5-7 seconds on every
// channel change, Replay press and still frame while scanning, and every one of them
// fetched the same bytes again.
//
// So ffmpeg asks this proxy instead (http://127.0.0.1:<port>/ia/<item>/<file>). It
//  - resolves the redirect once an hour per file, and keeps its connections to the
//    storage servers open between requests;
//  - keeps a copy of each file's header (ftyp + moov: everything before the mdat atom)
//    on disk, taken from the bytes of the first play rather than fetched on their own,
//    and serves later opens from it. The header is the file's index, not its picture:
//    the video is never stored (the house rule), and the copies are capped (IA_CACHE_MB,
//    500 by default) with the least recently played dropped first.
// Only files the lineup names are served, so this isn't an open proxy.
import fs from 'node:fs';
import path from 'node:path';
import https from 'node:https';
import crypto from 'node:crypto';

const RESOLVED_MS = 60 * 60e3;
const MAX_HEADER = 32 << 20; // a header longer than this (an MP4 with its index at the end) isn't kept...
const MIN_HEADER = 64 << 10; // ...nor one shorter: nothing to save
const UA = 'tivo-cable-box';
const agent = new https.Agent({ keepAlive: true, maxSockets: 8, timeout: 30000 });

export class IAProxy {
  // allowed(item/file): true for files in the lineup
  constructor({ dir, port, allowed, capMB = Number(process.env.IA_CACHE_MB) || 500 }) {
    this.dir = dir;
    this.port = port;
    this.allowed = allowed;
    this.cap = capMB << 20;
    this.resolved = new Map(); // item/file -> { url, at }
    this.resolving = new Map(); // item/file -> the lookup under way
    this.index = {};           // item/file -> { size, head, type, at }: the header kept, how many bytes, when last played
    this.noHeader = new Set(); // files whose header can't be kept (not an MP4 with its index up front)
    this.catching = new Set(); // files whose header is being taken from a play right now
    fs.mkdirSync(dir, { recursive: true });
    try { this.index = JSON.parse(fs.readFileSync(path.join(dir, 'index.json'), 'utf8')); } catch { /* starts empty */ }
    for (const [ia, m] of Object.entries(this.index)) if (!fs.existsSync(this.file(ia))) delete this.index[ia];
  }

  url(ia) { return `http://127.0.0.1:${this.port}/ia/${ia.split('/').map(encodeURIComponent).join('/')}`; }

  file(ia) { return path.join(this.dir, crypto.createHash('sha1').update(ia).digest('hex').slice(0, 20) + '.head'); }

  save() {
    clearTimeout(this.saveTimer);
    this.saveTimer = setTimeout(() => fs.writeFile(path.join(this.dir, 'index.json'), JSON.stringify(this.index), () => {}), 500).unref();
  }

  // the least recently played headers go when the copies pass the cap
  evict() {
    const entries = Object.entries(this.index).sort((a, b) => a[1].at - b[1].at);
    let total = entries.reduce((n, [, m]) => n + m.head, 0);
    for (const [ia, m] of entries) {
      if (total <= this.cap) break;
      total -= m.head;
      delete this.index[ia];
      fs.rm(this.file(ia), { force: true }, () => {});
    }
  }

  // where archive.org keeps the file right now (one lookup at a time per file: a play's
  // first two requests arrive together)
  resolve(ia, fresh = false) {
    const hit = this.resolved.get(ia);
    if (hit && !fresh && Date.now() - hit.at < RESOLVED_MS) return Promise.resolve(hit.url);
    if (!this.resolving.has(ia)) {
      this.resolving.set(ia, (async () => {
        let url = `https://archive.org/download/${ia.split('/').map(encodeURIComponent).join('/')}`;
        for (let hops = 0; hops < 6; hops++) {
          const res = await request(url, { Range: 'bytes=0-0' });
          res.destroy();
          if (res.statusCode >= 300 && res.statusCode < 400 && res.headers.location) {
            url = new URL(res.headers.location, url).href;
            continue;
          }
          if (res.statusCode >= 400) throw Object.assign(new Error(`archive.org answered ${res.statusCode}`), { status: res.statusCode });
          this.resolved.set(ia, { url, at: Date.now() });
          return url;
        }
        throw new Error('too many redirects');
      })().finally(() => this.resolving.delete(ia)));
    }
    return this.resolving.get(ia);
  }

  // GET /ia/<item>/<file>, with ffmpeg's Range header
  async serve(req, res, ia) {
    if (req.method !== 'GET' || !this.allowed(ia)) return res.writeHead(404).end();
    const range = /bytes=(\d*)-(\d*)/.exec(req.headers.range || '');
    const start = range?.[1] ? Number(range[1]) : 0;
    const end = range?.[2] ? Number(range[2]) : null;
    const kept = this.index[ia];
    if (kept && start < kept.head) {
      // the index, from the copy; then the rest from archive.org if the request runs on into it
      kept.at = Date.now();
      this.save();
      const stop = end == null ? kept.size - 1 : Math.min(end, kept.size - 1);
      res.writeHead(206, { 'Content-Type': kept.type, 'Accept-Ranges': 'bytes', 'Cache-Control': 'no-store',
        'Content-Range': `bytes ${start}-${stop}/${kept.size}`, 'Content-Length': stop - start + 1 });
      const copy = fs.createReadStream(this.file(ia), { start, end: Math.min(stop, kept.head - 1) });
      copy.on('error', () => res.destroy());
      copy.pipe(res, { end: stop < kept.head });
      if (stop >= kept.head) copy.on('end', () => this.relay(ia, kept.head, stop, res, false));
      return;
    }
    return this.relay(ia, start, end, res, start === 0 && !kept && !this.noHeader.has(ia) && !this.catching.has(ia));
  }

  // Pass archive.org's answer through. When it's the start of a file whose header we
  // don't have, keep the header as it goes by (and finish reading it if the player
  // leaves early: ffmpeg stops after the index to seek to its starting point).
  async relay(ia, start, end, res, catchHeader, retry = true) {
    let up;
    try {
      const url = await this.resolve(ia);
      up = await request(url, { Range: `bytes=${start}-${end == null ? '' : end}` });
    } catch (err) {
      if (!res.headersSent) res.writeHead(err.status === 404 ? 404 : 502).end();
      else res.destroy();
      return;
    }
    if (up.statusCode >= 400 && retry) {
      // the storage server moved on since we last asked: find the file again, once
      up.destroy();
      this.resolved.delete(ia);
      return this.relay(ia, start, end, res, catchHeader, false);
    }
    if (!res.headersSent) {
      const h = { 'Cache-Control': 'no-store' };
      for (const k of ['content-type', 'content-length', 'content-range', 'accept-ranges', 'last-modified', 'etag']) if (up.headers[k]) h[k] = up.headers[k];
      res.writeHead(up.statusCode, h);
    } else if (up.statusCode !== 206) {
      up.destroy();
      return res.destroy();
    }
    const total = Number(/\/(\d+)$/.exec(up.headers['content-range'] || '')?.[1]) || Number(up.headers['content-length']) || 0;
    const catcher = catchHeader && up.statusCode < 300 && total ? this.catcher(ia, total, up.headers['content-type'] || 'video/mp4') : null;
    if (catcher) this.catching.add(ia);
    const finish = () => { if (catcher) this.catching.delete(ia); };
    up.on('data', (chunk) => {
      const more = catcher?.feed(chunk);
      if (res.destroyed || res.writableEnded) {
        if (!more) up.destroy(); // the player left and the header is in hand (or can't be): stop reading
        return;
      }
      if (!res.write(chunk) && !more) { up.pause(); res.once('drain', () => up.resume()); }
    });
    up.on('end', () => { catcher?.end(); finish(); res.end(); });
    up.on('error', () => { catcher?.end(); finish(); res.destroy(); });
    up.on('close', finish);
    res.on('close', () => { if (!catcher?.busy) up.destroy(); });
  }

  // Watches the first bytes of a file go by: the MP4 boxes before mdat are its header.
  // feed() answers true while it still wants more.
  catcher(ia, total, type) {
    const chunks = [];
    let seen = 0;
    let nextBox = 0;
    let head = null;
    let done = false;
    const give = (reason) => { done = true; if (reason) this.noHeader.add(ia); };
    const keep = () => {
      done = true;
      const file = this.file(ia);
      fs.writeFile(`${file}.part`, Buffer.concat(chunks).subarray(0, head), (err) => {
        if (err) return;
        fs.rename(`${file}.part`, file, (err2) => {
          if (err2) return;
          this.index[ia] = { size: total, head, type, at: Date.now() };
          this.evict();
          this.save();
        });
      });
    };
    return {
      get busy() { return !done; },
      feed(chunk) {
        if (done) return false;
        chunks.push(chunk);
        seen += chunk.length;
        if (head == null && seen >= nextBox + 16) {
          // walk the boxes we have whole headers for (moov's end is where the next one starts)
          const buf = Buffer.concat(chunks);
          chunks.length = 0;
          chunks.push(buf);
          while (nextBox + 16 <= buf.length) {
            let size = buf.readUInt32BE(nextBox);
            const kind = buf.toString('latin1', nextBox + 4, nextBox + 8);
            if (size === 1) size = Number(buf.readBigUInt64BE(nextBox + 8));
            if (nextBox === 0 && !['ftyp', 'moov', 'free', 'skip', 'wide'].includes(kind)) { give('not an mp4'); return false; }
            if (kind === 'mdat') { head = nextBox + 16; break; } // through mdat's own header: ffmpeg reads it before it seeks
            if (size < 8 || nextBox + size > MAX_HEADER) { give('index not up front'); return false; }
            nextBox += size;
          }
          if (head == null && seen > MAX_HEADER) { give('index not up front'); return false; }
          if (head != null && head < MIN_HEADER) { give('nothing to keep'); return false; }
        }
        if (head != null && seen >= head) { keep(); return false; }
        return true;
      },
      end() { if (!done) give(null); },
    };
  }
}

function request(url, headers) {
  return new Promise((resolve, reject) => {
    const req = https.get(url, { agent, headers: { ...headers, 'User-Agent': UA } }, resolve);
    req.on('error', reject);
    req.setTimeout(20000, () => { req.destroy(new Error('timeout')); });
  });
}
