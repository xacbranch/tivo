#!/usr/bin/env python3
"""Build the channel lineup from tools/channels.py.

Looks up every archive.org series, tape and video the channels use (their files and
runtimes, cached in tools/.archive.json so a rebuild only asks about new ones), the golf
courses for the golf weather (tools/golf_data.py), any folders of your own videos, and,
when its share is mounted, the Plex library (tools/plex.py: the films and shows the
LIBRARY_CHANNELS name, their audio tracks and subtitles, and the commercials between
programs), then writes:

  ui/data/lineup.json   channels + program metadata for the box's scheduler
  LINEUP.md             the human-readable channel guide

Re-run it whenever you change channels.py:
  python3 tools/build_lineup.py
  python3 tools/build_lineup.py --check-iptv     probe the live streams and exit
"""
import argparse
import datetime
import html
import json
import os
import re
import subprocess
import sys
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from channels import (AD_SOURCES, CHANNELS, ENGLISH_LANGUAGE, GOLF_WEATHER, IPTV, LIBRARY_CHANNELS, MADE_UP,  # noqa: E402
                      MADE_UP_ADS, NETWORKS, PENDING, RADIO, TAPES, WEATHER)
from golf_data import courses as golf_courses  # noqa: E402
import plex  # noqa: E402

MEDIA_ROOT = os.environ.get('MEDIA_ROOT') or os.path.join(ROOT, 'media')
ARCHIVE_CACHE = os.path.join(HERE, '.archive.json')  # archive.org items: files, runtimes, descriptions
FOLDER_CACHE = os.path.join(HERE, '.folders.json')   # runtimes of your own videos
LOGOS = os.path.join(ROOT, 'ui', 'assets', 'logos')
VIDEO_EXT = ('.mp4', '.m4v', '.mkv', '.mpg', '.mpeg', '.vob', '.wmv', '.avi', '.mov', '.ts', '.webm', '.flv')
CHUNK = 30  # tapes are listed in half-hour parts
LIBRARY_KINDS = ('movies', 'rule', 'show')


def natural(s):
    return [int(x) if x.isdigit() else x.casefold() for x in re.split(r'(\d+)', s)]


def probe_seconds(path):
    out = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', path],
                         capture_output=True, text=True, timeout=60).stdout.strip()
    try:
        return round(float(out), 2)
    except ValueError:
        return 0


# ── archive.org ───────────────────────────────────────────────────────────────

class Archive:
    """Videos streamed from archive.org. Each item's files, runtimes and description come from
    archive.org's metadata, cached by identifier, so a rebuild only asks about new items.
    Nothing is downloaded: the box server streams the files as they play."""
    SKIP = ('Metadata', 'Archive BitTorrent', 'JPEG Thumb', 'Thumbnail', 'Animated GIF', 'Ogg Video')
    TAGS = r'(?i)\b(hdtv|pdtv|dsr|dvdrip|webrip|web-?dl|ws|fs|sd|xvid|divx|x264|h264|aac|ac3|480p|720p|1080p|proper|repack|internal)\b'

    def __init__(self):
        self.cache = json.load(open(ARCHIVE_CACHE)) if os.path.exists(ARCHIVE_CACHE) else {}

    def save(self):
        json.dump(self.cache, open(ARCHIVE_CACHE, 'w'), indent=0)

    @staticmethod
    def _get(url):
        req = urllib.request.Request(url, headers={'User-Agent': 'tivo-cable-box lineup builder'})
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.load(r)

    @staticmethod
    def _secs(v):
        try:
            return float(v)
        except (TypeError, ValueError):
            parts = [float(x) for x in str(v or '').split(':') if x.replace('.', '', 1).isdigit()]
            return sum(x * 60 ** i for i, x in enumerate(reversed(parts))) if parts else 0

    def _item(self, ident):
        d = self._get(f'https://archive.org/metadata/{urllib.parse.quote(ident)}')
        # archive.org answers {} for an item it can't serve right now (its storage server is
        # down, or it was taken down): ask again next build rather than remember it as empty
        if not d.get('files'):
            raise RuntimeError('unavailable right now')
        files = [f for f in d['files'] if f.get('format') not in self.SKIP and f['name'].lower().endswith(VIDEO_EXT)]
        if not files:
            return None  # no video in it
        # every original recording, in name order, each by its most playable copy: archive.org's
        # own H.264 version when it made one, otherwise the original
        parts = []
        for orig in sorted((f for f in files if f.get('source') == 'original'), key=lambda f: natural(f['name'])):
            copies = [f for f in files if f.get('original') == orig['name'] and f['name'].lower().endswith(('.mp4', '.m4v'))]
            pick = copies[0] if copies else orig
            secs = self._secs(pick.get('length')) or self._secs(orig.get('length'))
            if secs >= 60:
                parts.append(dict(file=pick['name'], secs=round(secs, 2)))
        if not parts:
            return None
        m = d.get('metadata', {})
        desc = m.get('description') or ''
        desc = desc if isinstance(desc, str) else ' '.join(desc)
        desc = re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', desc))).strip()
        main = max(parts, key=lambda p: p['secs'])
        return dict(file=main['file'], secs=main['secs'], parts=parts, title=m.get('title') or ident,
                    date=str(m.get('date') or '')[:10], desc=desc)

    def _fetch(self, idents):
        new = [i for i in idents if i not in self.cache]

        def fetch(ident):
            try:
                return self._item(ident)
            except Exception as err:  # archive.org hiccup: skip it this time, ask again next build
                print(f'  archive.org {ident}: {err}', file=sys.stderr)
                return 'retry'
        with ThreadPoolExecutor(6) as pool:
            for ident, item in zip(new, pool.map(fetch, new)):
                if item != 'retry':
                    self.cache[ident] = item
        if new:
            self.save()

    def items(self, idents):
        """{identifier: dict(file, secs, parts, title, date, desc) or None if it's gone}"""
        self._fetch(idents)
        return {i: self.cache.get(i) for i in idents}

    def episodes(self, collection):
        """A collection's episodes, oldest first: dicts with id, ia (identifier/file), secs, date, name, desc."""
        q = urllib.parse.urlencode({'q': f'collection:{collection}', 'fl[]': 'identifier', 'rows': 5000, 'output': 'json'})
        idents = [x['identifier'] for x in self._get(f'https://archive.org/advancedsearch.php?{q}')['response']['docs']]
        self._fetch(idents)
        out = []
        for ident in idents:
            e = self.cache.get(ident)
            if e and e['secs'] >= 600:
                out.append(dict(id=f'ia_{ident}', ia=f"{ident}/{e['file']}", name=self.episode_name(e, ident), aired=self.aired(e), **e))
        return sorted(out, key=lambda e: (e['date'], e['id']))

    @classmethod
    def episode_name(cls, e, ident):
        """A special's own title ("Best of 2011 Awards"), if it has one."""
        def leftover(s):
            s = re.sub(r'\.(mp4|m4v|avi|mkv)$', '', s, flags=re.I).replace('.', ' ').replace('_', ' ')
            tag = re.search(cls.TAGS, s)  # a rip's name: the title, then source, codec and group
            s = s[:tag.start()] if tag else s
            s = re.sub(r'\b\d{2,4}[- ]\d{2}[- ]\d{2,4}\b', ' ', s)  # 2008 08 11, 01-06-10, 10 01 04
            s = re.sub(r'(?i)\b(attack of the show|x-play|aots|g4)\b!?', ' ', s)
            s = re.sub(r'\s+', ' ', s).strip(' -')
            s = s.title() if s == s.lower() else s
            return 'Final Episode' if s.lower() == 'final' else s
        # archive.org's title first (someone typed it), then the item's name, then the file's
        return next((n for n in (leftover(e['title']), leftover(ident), leftover(e['file'])) if n), '')

    @staticmethod
    def aired(e):
        try:
            d = datetime.date.fromisoformat(e['date'])
            return f'{d:%B} {d.day}, {d.year}'
        except ValueError:
            return ''


EP_TAGS = r'(?i)\b(hdtv|sdtv|pdtv|webrip|web-?dl|amzn|amazon|dvdrip|bluray|480p|576p|720p|1080p|x264|h\.?264|xvid|aac2?|ddp?2?(\.0)?|ia)\b'


def episode_fields(path, show):
    """An episode's title, season, number and air date from a video file's name, as uploaders
    write them: "Dragon Tales - S01E02 - The Forest of Darkness", "Reading.Rainbow.S01E01.Tight.
    Times.480p.AMZN.WEB-DL", "Sesame Street - Episode 3851 (January 3, 2000)", "001NedsBicycle",
    "Mister Rogers' Neighborhood Season 1979 Episode 1461 Goes to School Part 1"."""
    norm = lambda s: re.sub(r'[^a-z0-9]', '', s.lower())
    s = re.sub(r'\.(mp4|m4v|mkv|avi|mpe?g|mov|webm)$', '', os.path.basename(path), flags=re.I)
    s = re.sub(r'\[[^\]]*\]', ' ', s).replace('_', ' ').replace('\u2122', '').replace('\u2013', '-')  # "[High Quality]" tags
    if ' ' not in s:
        s = s.replace('.', ' ')  # a scene-style name: dots for spaces
    tag = re.search(EP_TAGS, s)   # the title, then source, codec and group: keep the title
    if tag and tag.start() > 0:
        s = s[:tag.start()]
    out = dict(t='', se=None, ep=None, aired='')
    m = re.search(r'\(([A-Z][a-z]+ \d{1,2}, \d{4})\)', s)   # (January 3, 2000)
    if m:
        out['aired'] = m.group(1)
        s = s.replace(m.group(0), ' ')
    s = re.sub(r'^\d{4}-\d{2}-\d{2}\s*-?\s*', '', s)         # a leading 1988-08-29
    m = re.search(r'(?i)\bS(\d{1,2})\s?E(\d{1,3})[a-z]?(?:\s?-?\s?E?\d{1,3})?\b', s) or re.search(r'\b(\d{1,2})x(\d{2,3})\b', s) \
        or re.search(r'(?i)\bSeason (\d+),? Episode (\d+)\b', s)
    if m:
        out['se'], out['ep'] = int(m.group(1)), int(m.group(2))
        s = s.replace(m.group(0), ' - ')
    else:
        m = re.search(r'(?i)\bEpisode (\d+)\b', s) or re.search(r'(?i)\bE(\d{1,3})\b', s) or re.match(r'^(\d{1,4})(?=[A-Za-z])', s)
        if m:
            out['ep'] = int(m.group(1))
            s = s.replace(m.group(0), ' - ', 1)
    if out['se'] and out['se'] > 100:  # "Season 1979": a year, not a season
        out['se'] = None
    s = re.sub(r'\(\s*[-/]*\s*\)', '', s)   # "(S04E12)" leaves "( - )" behind
    segs = [x.strip(' .-') for x in re.split(r'\s+-\s+|\s*-\s*(?=\s)|(?<=\s)-\s*', s)]
    segs = [x for x in segs if x and not re.fullmatch(r'(?i)(season \d+|\d{4}|\d+|disc \d+)', x)]
    segs = [x for x in segs if norm(x) != norm(show)]               # the show's own name
    word = next((w for w in re.findall(r'[a-z0-9]+', show.lower()) if len(w) >= 3), show.lower())
    while len(segs) > 1 and norm(segs[0]).startswith(word) and len(segs[0].split()) <= 6:
        segs.pop(0)                                                  # "Barney & The Backyard Gang", "Jay Jay Mysteries"
    segs = [re.sub(r'(?<=[a-z])(?=[A-Z])', ' ', x) if ' ' not in x and re.search(r'[a-z][A-Z]', x) else x for x in segs]
    t = re.sub(r'(?i)\s*\b(vhs( tape| rip)?|dvd rip)$', '', re.sub(r'\s+', ' ', ' / '.join(segs)).strip())  # "... VHS Tape"
    out['t'] = t.title() if t and t == t.upper() else t
    return out


# ── your own videos ───────────────────────────────────────────────────────────

def folder_videos(rel):
    """Every video under MEDIA_ROOT/rel, in name order, with its runtime (cached by size)."""
    base = os.path.join(MEDIA_ROOT, rel)
    if not os.path.isdir(base):
        return []
    cache = json.load(open(FOLDER_CACHE)) if os.path.exists(FOLDER_CACHE) else {}
    found = []
    for dirpath, _, names in os.walk(base):
        for n in names:
            if n.lower().endswith(VIDEO_EXT) and not n.startswith('._'):
                found.append(os.path.relpath(os.path.join(dirpath, n), MEDIA_ROOT))
    found.sort(key=natural)
    out = []
    for f in found:
        size = os.path.getsize(os.path.join(MEDIA_ROOT, f))
        hit = cache.get(f)
        if not hit or hit['size'] != size:
            hit = cache[f] = dict(size=size, secs=probe_seconds(os.path.join(MEDIA_ROOT, f)))
        if hit['secs'] > 30:
            out.append((f, hit['secs']))
    json.dump(cache, open(FOLDER_CACHE, 'w'), indent=0)
    return out


# ── real networks ─────────────────────────────────────────────────────────────

def networked(channels):
    """The library channels under their real-network names and DirecTV numbers (NETWORKS),
    the made-up ones renumbered after them (MADE_UP); 'DROP' leaves a channel out."""
    out = []
    for ch in channels:
        m = NETWORKS.get(ch['num'])
        if m == 'DROP':
            continue
        ch = dict(ch)
        if m:
            ch['num'], ch['call'], ch['name'], ch['logo'], ch['ads'] = m
        elif ch['num'] in MADE_UP:
            ch['num'], ch['ads'] = MADE_UP[ch['num']], MADE_UP_ADS
        out.append(ch)
    return out


# ── the lineup ────────────────────────────────────────────────────────────────

def resolve(channels, archive, lib=None):
    """Channels and programs for the scheduler. lib: the Plex library (plex.Library), or None
    when its share isn't there: its pools are then empty, and the rest of a channel stands in.
    Returns (channels, programs, sources, errors, waiting); sources: program id -> (Plex media
    item, movie) for the library's programs; waiting: channels left out for want of programs."""
    errors, programs, sources, waiting = [], {}, {}, []
    listed = {}

    def archive_eps(collection):
        if collection not in listed:
            listed[collection] = archive.episodes(collection)
        return listed[collection]

    def tape_programs(key, ident, title, desc, only=None):
        """an archive.org recording as programs: one per file, each in half-hour guide parts"""
        e = archive.items([ident]).get(ident)
        if not e:
            print(f'  {key}: archive.org/details/{ident} is unavailable right now or has no video; skipping', file=sys.stderr)
            return []
        items = []
        for i, part in enumerate(p for p in e['parts'] if not only or only in p['file']):
            src, mins = f't_{key}_{i}', part['secs'] / 60
            programs[src] = dict(k='tape', t=title, d=round(mins, 2), ia=f"{ident}/{part['file']}")
            n = int(mins // CHUNK) + (1 if mins % CHUNK >= 2 else 0)
            for j in range(n):
                pid = f'{src}_{j}'
                programs[pid] = dict(k='tc', t=title, s=desc, src=src, o=j * CHUNK,
                                     d=round(min(CHUNK, mins - j * CHUNK), 2), part=j + 1, parts=n)
                items.append(pid)
        return items

    def add_movie(m):
        programs[m['id']] = dict(k='m', t=m['title'], y=m['year'], g=m['genres'][:3], r=m['rating'], d=m['mins'],
                                 s=m['summary'][:420], dir=m['directors'][:2], cast=m['cast'], lib=plex.relpath(m['file']))
        sources[m['id']] = (m['mi'], m)
        return m['id']

    out_channels = []
    for ch in channels:
        pools, emptied = {}, set()
        for key, pool in ch['pools'].items():
            kind = pool['kind']
            if kind in LIBRARY_KINDS and not lib:
                emptied.add(key)  # no library: what else the channel has stands in
                continue
            if kind in ('movies', 'rule'):
                if kind == 'movies':
                    found = []
                    for t in pool['titles']:
                        m = lib.movies.get(plex.norm(t))
                        if not m:
                            errors.append(f"{ch['call']}/{key}: no movie '{t}' in the library")
                        elif m['missing']:
                            continue  # moved since Plex's last scan (reported at the end)
                        elif not m['mins']:
                            errors.append(f"{ch['call']}/{key}: '{t}' has no runtime")
                        else:
                            found.append(m)
                else:
                    found = sorted((m for m in lib.movies.values() if m['mins'] and not m['missing'] and pool['fn'](m)),
                                   key=lambda m: (m['year'] or 0, m['title']))
                if not found:
                    if kind == 'movies' and any(lib.movies.get(plex.norm(t), {}).get('missing') for t in pool['titles']):
                        emptied.add(key)  # its films have moved since Plex's last scan: something else stands in
                        continue
                    errors.append(f"{ch['call']}/{key}: empty pool")
                pools[key] = dict(order=pool['order'], items=list(dict.fromkeys(add_movie(m) for m in found)))
            elif kind == 'show':
                s = lib.shows.get(plex.norm(pool['show']))
                if pool.get('folder'):
                    s = plex.show_in_folder(lib.shows, pool['folder'], pool['show']) or s
                if not s:
                    if plex.unscanned(pool['show']):
                        emptied.add(key)  # filed on the share, but Plex hasn't scanned it yet: something else stands in
                        lib.unscanned.add(pool['show'])
                        continue
                    errors.append(f"{ch['call']}/{key}: no show '{pool['show']}' in the library")
                    continue
                seasons, only = pool['seasons'], pool.get('episodes')
                eps = [e for e in s['episodes'] if e['mins'] and not e['missing']
                       and ((e['season'], e['episode']) in only if only
                            else e['season'] in seasons if seasons else e['season'] >= 1)]
                if only and len(eps) < len(only):
                    errors.append(f"{ch['call']}/{key}: only {len(eps)} of {len(only)} episodes of '{pool['show']}' found")
                for e in eps:
                    programs[e['id']] = dict(k='e', sh=s['title'], shy=s['year'], se=e['season'], ep=e['episode'],
                                             t=e['title'], g=s['genres'][:3], r=s['rating'], d=e['mins'],
                                             s=e['summary'][:420], lib=plex.relpath(e['file']))
                    if len(e.get('parts') or []) > 1:
                        programs[e['id']]['parts'] = e['parts']
                    sources[e['id']] = (e['mi'], None)
                pools[key] = dict(order='sequential', items=[e['id'] for e in eps])
            elif kind == 'rotate':
                pools[key] = dict(rotate=pool['pools'])
            elif kind == 'daily':
                pools[key] = dict(daily=pool['pools'])
            elif kind == 'again':
                pools[key] = dict(again=pool['pool'])
            elif kind == 'tapes':
                for t in pool['tapes']:
                    if t not in TAPES:
                        print(f"  {ch['call']}/{key}: no tape '{t}' in TAPES; skipping", file=sys.stderr)
                items = [pid for t in pool['tapes'] if t in TAPES for pid in tape_programs(t, *TAPES[t])]
                if items:
                    pools[key] = dict(order='sequential', items=items)
            elif kind == 'archive_tapes':
                items = [pid for it in pool['items'] for pid in tape_programs(f"ia_{it['id']}", it['id'], it['t'], it['s'])]
                if items:
                    pools[key] = dict(order='sequential', items=items)
            elif kind == 'archive':
                eps = [e for e in archive_eps(pool['collection']) if not pool['longest'] or e['secs'] <= pool['longest'] * 60]
                if not eps:
                    errors.append(f"{ch['call']}/{key}: nothing playable in archive.org/details/{pool['collection']}")
                    continue
                for e in eps:
                    # a daily show's episode goes by its air date; a special by its name
                    desc = e['desc'] or pool['blurb']
                    if e['name'] and e['aired']:
                        desc = f"{desc} Originally aired {e['aired']}."
                    programs[e['id']] = dict(k='e', sh=pool['show'], shy=pool['year'], t=e['name'] or e['aired'], g=pool['genres'],
                                             r='', d=round(e['secs'] / 60, 1), s=desc[:420], ia=e['ia'])
                pools[key] = dict(order=pool['order'], items=[e['id'] for e in eps])
            elif kind == 'archive_item':
                # every episode of a series from one archive.org item (or one per season)
                found = archive.items(pool['items'])
                items = []
                for ident in pool['items']:
                    e = found.get(ident)
                    if not e:
                        print(f"  {ch['call']}/{key}: archive.org/details/{ident} is unavailable right now or has no video; skipping", file=sys.stderr)
                        continue
                    for i, part in enumerate(e['parts']):
                        mins = part['secs'] / 60
                        if mins < pool['shortest'] or (pool['longest'] and mins > pool['longest']):
                            continue
                        f = episode_fields(part['file'], pool['show'])
                        desc = pool['blurb'] + (f" Originally aired {f['aired']}." if f['aired'] else '')
                        pid = f'ia_{ident}_{i}'
                        programs[pid] = dict(k='e', sh=pool['show'], shy=pool['year'], t=f['t'] or f['aired'] or (f"Episode {f['ep']}" if f['ep'] else ''),
                                             g=pool['genres'], r=pool['rating'], d=round(mins, 1), s=desc[:420], ia=f"{ident}/{part['file']}",
                                             **{k: f[k] for k in ('se', 'ep') if f[k]})
                        items.append(pid)
                if items:
                    pools[key] = dict(order=pool['order'], items=items)
                else:
                    print(f"  {ch['call']}/{key}: nothing playable in {', '.join('archive.org/details/' + i for i in pool['items'])}", file=sys.stderr)
            elif kind == 'archive_list':
                found = archive.items([it['id'] for it in pool['items']])
                items = []
                for it in pool['items']:
                    e = found.get(it['id'])
                    if not e:
                        print(f"  {ch['call']}/{key}: archive.org/details/{it['id']} is unavailable right now or has no video; skipping", file=sys.stderr)
                        continue
                    pid = f"ia_{it['id']}"
                    programs[pid] = dict(k='e', sh=it['t'], shy=it['y'], t='', g=pool['genres'], r='',
                                         d=round(e['secs'] / 60, 1), s=(it['s'] or e['desc'])[:420], ia=f"{it['id']}/{e['file']}")
                    items.append(pid)
                if items:
                    pools[key] = dict(order=pool['order'], items=items)
            elif kind == 'folder':
                vids = folder_videos(pool['path'])
                if not vids:
                    print(f"  {ch['call']}/{key}: no videos in {os.path.join(MEDIA_ROOT, pool['path'])}", file=sys.stderr)
                    continue
                show = pool['show'] or os.path.basename(pool['path'].rstrip('/'))
                items = []
                for i, (f, secs) in enumerate(vids):
                    pid = f"f_{ch['call']}_{key}_{i}"
                    title = re.sub(r'[._]+', ' ', os.path.splitext(os.path.basename(f))[0]).strip()
                    programs[pid] = dict(k='e', sh=show, shy=None, t=title, g=pool['genres'], r='', d=round(secs / 60, 1), s='', f=f)
                    items.append(pid)
                pools[key] = dict(order=pool['order'], items=items)
            if pool.get('ads') and key in pools:
                pools[key]['ads'] = pool['ads']
        # a pool with nothing to air (its recordings all gone): its fallback stands in
        for key, pool in ch['pools'].items():
            fb, seen = pool.get('fallback'), {key}
            while key not in pools and fb and fb not in seen:
                if fb in pools:
                    pools[key] = dict(rotate=[fb], **({'ads': pool['ads']} if pool.get('ads') else {}))
                seen.add(fb)
                fb = ch['pools'][fb].get('fallback')
        # A block whose films have all moved (until Plex rescans), or that needs the library
        # when it's away: rotations and daily cycles skip it, and where the schedule names it
        # outright, plain programs from the channel stand in. Never a rotation, which could
        # cycle back to the empty block.
        stand_in = None
        if emptied:
            named = {d['pool'] for d in ch['dayparts']} | {d['pool'] for se in ch.get('seasons', []) for d in se['dayparts']}
            leaves = [k for k, p in pools.items() if 'items' in p]
            stand_in = ch['dayparts'][0]['pool'] if ch['dayparts'][0]['pool'] in leaves else (leaves or [None])[0]
            for key in emptied & named:
                if stand_in:
                    pools[key] = dict(rotate=[stand_in])
        for key, p in pools.items():
            for k in ('rotate', 'daily'):
                if k in p:
                    p[k] = [x for x in p[k] if x in pools and x not in emptied]
                    # a rotation of nothing but waiting blocks gets the stand-in too
                    if not p[k] and emptied and stand_in:
                        p[k] = [stand_in]
        missing = sorted({d['pool'] for d in ch['dayparts']} - set(pools))
        if missing:
            if emptied:
                waiting.append(f"{ch['num']} {ch['name']}")
            else:
                errors.append(f"{ch['num']} {ch['name']}: nothing to air for {', '.join(missing)}")
            continue
        logo = ch.get('logo') or (f"{ch['call']}.png" if os.path.exists(os.path.join(LOGOS, f"{ch['call']}.png")) else None)
        out_channels.append(dict(num=ch['num'], call=ch['call'], name=ch['name'], tagline=ch['tagline'],
                                 logo=logo, ads=ch.get('ads'),
                                 pools=pools, dayparts=ch['dayparts'], seasons=ch.get('seasons', [])))
    # live channels: one hour-long block that repeats, so the guide shows the hours
    for ch in IPTV:
        pid = f"l{ch['num']}"
        programs[pid] = dict(k='live', t=ch['name'], d=60, s=ch['tagline'], u=ch['url'],
                             **({'guide': ch['guide']} if ch.get('guide') else {}))
        logo = ch.get('logo') or (f"{ch['call']}.png" if os.path.exists(os.path.join(LOGOS, f"{ch['call']}.png")) else None)
        out_channels.append(dict(num=ch['num'], call=ch['call'], name=ch['name'], tagline=ch['tagline'], live=True, logo=logo,
                                 pools={'live': dict(order='sequential', items=[pid])},
                                 dayparts=[dict(at='06:00', pool='live')], seasons=[]))
    # radio: audio streams with a station card
    for ch in RADIO:
        pid = f"r{ch['num']}"
        # place: the card's third line (a station's city, or where a web stream comes from)
        place = ch.get('place') or f"{ch['city']}, New Mexico"
        programs[pid] = dict(k='radio', t=ch['name'], d=60, s=ch['tagline'], u=ch['url'], place=place, call=ch['call'])
        out_channels.append(dict(num=ch['num'], call=ch['call'], name=ch['name'], tagline=ch['tagline'], live=True, radio=True,
                                 pools={'live': dict(order='sequential', items=[pid])},
                                 dayparts=[dict(at='06:00', pool='live')], seasons=[]))
    # the weather channel: live NWS data on screen, music underneath
    w = WEATHER
    folder = os.path.join(ROOT, w['music'])
    tracks = sorted(f for f in os.listdir(folder) if f.lower().endswith('.mp3') and not f.startswith('._')) if os.path.isdir(folder) else []
    music = [dict(f=f"{w['music']}/{t}", secs=probe_seconds(os.path.join(folder, t))) for t in tracks]
    music = [m for m in music if m['secs']]
    pid = f"w{w['num']}"
    programs[pid] = dict(k='weather', t='Local Forecast', d=60, s=w['desc'], home=w['home'], tz=w['tz'], cities=w['cities'],
                         maps=w['maps'], radar=dict(bbox=w['maps']['radar'], w=160, h=80), horoscopes=w['horoscopes'], music=music)
    out_channels.append(dict(num=w['num'], call=w['call'], name=w['name'], tagline=w['tagline'], live=True, weather=True,
                             logo=w['logo'], pools={'live': dict(order='sequential', items=[pid])},
                             dayparts=[dict(at='06:00', pool='live')], seasons=[]))
    # the golf weather: the same music under a golf-weather loop for a city's courses
    g = GOLF_WEATHER
    pid = f"w{g['num']}"
    programs[pid] = dict(k='weather', style='golf', t='Golf Weather', d=60, s=g['desc'], tz=g['tz'], home=g['home'],
                         name=g['name'], logo=g['logo'], area=g.get('area', ''),
                         courses=golf_courses(g['courses']), music=music)
    out_channels.append(dict(num=g['num'], call=g['call'], name=g['name'], tagline=g['tagline'], live=True, weather=True,
                             logo=g['logo'], pools={'live': dict(order='sequential', items=[pid])},
                             dayparts=[dict(at='06:00', pool='live')], seasons=[]))
    out_channels.sort(key=lambda c: float(c['num']))
    return out_channels, programs, sources, errors, waiting


def check_iptv():
    for ch in IPTV + RADIO:
        if ch['url'].startswith('pluto:'):
            print(f"{ch['num']} {ch['call']:8} Pluto (needs a session; check it on the box)")
            continue
        try:
            out = subprocess.run(['ffprobe', '-v', 'error', '-rw_timeout', '10000000', '-select_streams', 'v:0',
                                  '-show_entries', 'stream=width,height', '-of', 'csv=p=0', ch['url']],
                                 capture_output=True, text=True, timeout=25).stdout.strip().splitlines()
            if not out and ch in RADIO:
                out = subprocess.run(['ffprobe', '-v', 'error', '-rw_timeout', '10000000', '-select_streams', 'a:0',
                                      '-show_entries', 'stream=codec_name', '-of', 'csv=p=0', ch['url']],
                                     capture_output=True, text=True, timeout=25).stdout.strip().splitlines()
                status = 'OK audio' if out else 'DEAD'
            else:
                status = f'OK {out[0]}' if out else 'DEAD'
        except subprocess.TimeoutExpired:
            status = 'TIMEOUT'
        print(f"{ch['num']} {ch['call']:8} {status}")


# ── LINEUP.md ─────────────────────────────────────────────────────────────────

def pool_items(ch, key, seen=None):
    seen = seen or set()
    if key in seen:
        return []
    seen.add(key)
    p = ch['pools'][key]
    if 'items' in p:
        return p['items']
    return [i for k in p.get('rotate', p.get('daily', [])) for i in pool_items(ch, k, seen)]


def clock(hhmm):
    h, m = map(int, hhmm.split(':'))
    return f"{h % 12 or 12}:{m:02d} {'am' if h < 12 else 'pm'}"


DAYS = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat']


def describe_pool(ch, key, programs):
    p = ch['pools'][key]
    if 'rotate' in p:
        if len(p['rotate']) == 1:
            return describe_pool(ch, p['rotate'][0], programs) + (' (standing in)' if p['rotate'][0] != key else '')
        return ' / '.join(describe_pool(ch, k, programs) for k in p['rotate']) + ' (alternating)'
    if 'daily' in p:
        return f"a different pool every day ({len(p['daily'])}-day cycle)"
    if 'again' in p:
        src = ch['pools'][p['again']]
        return f"{programs[src['items'][0]]['sh']}: the latest episode again"
    first = programs[p['items'][0]]
    if first['k'] == 'tc':
        tapes = list(dict.fromkeys(programs[i]['src'] for i in p['items']))
        hours = sum(programs[i]['d'] for i in p['items']) / 60
        return f"off-air recordings: {', '.join(dict.fromkeys(programs[t]['t'] for t in tapes))} ({len(tapes)} files, {hours:.0f} h)"
    if first['k'] == 'm':
        if p['order'] == 'sequential':
            return 'the ' + ' → '.join(programs[i]['t'] for i in p['items'][:2]) + (' …' if len(p['items']) > 2 else '') + ' run, in order'
        label = 'Movies' if key == 'films' else key.replace('_', ' ').title()
        return f"{label}: {len(p['items'])} films, shuffled"
    shows = list(dict.fromkeys(programs[i]['sh'] for i in p['items']))
    if len(shows) > 1:
        return f"{len(p['items'])} videos ({p['order']})"
    return f"{shows[0]} ({'in order' if p['order'] == 'sequential' else 'repeats, shuffled'})"


def schedule_lines(ch, dayparts, programs):
    lines = []
    for d in dayparts:
        days = f" ({', '.join(DAYS[i] for i in d['days'])} only)" if d.get('days') is not None else ''
        lines.append(f"| {clock(d['at'])}{days} | {describe_pool(ch, d['pool'], programs)} |")
    return lines


ADS_LABEL = {'general': 'commercials', 'kids': "kids' commercials", 'nickatnite': 'Nick at Nite commercials',
             'adultswim': '[adult swim] bumps', 'cn': "kids' commercials and Cartoon Network bumpers",
             'christmas': 'holiday commercials', None: 'no commercials (an up-next card)'}


def write_markdown(channels, programs, path, missing=(), ads=None, waiting=()):
    now = datetime.datetime.now().strftime('%B %-d, %Y')
    total_m = sum(1 for p in programs.values() if p['k'] == 'm')
    total_e = sum(1 for p in programs.values() if p['k'] == 'e')
    scheduled = sum(1 for c in channels if not c.get('live'))
    out = ['# Channel Lineup', '',
           f"{len(channels)} channels: {scheduled} on a schedule ({total_m} films and {total_e} episodes on the air, from the Plex "
           f"library and archive.org), {sum(1 for c in channels if c.get('live') and not c.get('radio') and not c.get('weather'))} live, "
           f"{sum(1 for c in channels if c.get('radio'))} radio and {sum(1 for c in channels if c.get('weather'))} weather. "
           f"Generated {now} by `tools/build_lineup.py` from `tools/channels.py`.", '',
           'Every scheduled channel runs 24 hours on a fixed schedule. Tune in and the program is already under way, and because '
           'everything is recorded you can rewind to the start of whatever is on. Programs start on the hour or half hour; '
           'channels with commercials fill the gap after a program with whole spots, the rest show an "up next" card.', '',
           '| Ch | Call | Channel | Description | Programs | Hours |', '|---|---|---|---|---|---|']
    for ch in channels:
        if ch.get('live'):
            out.append(f"| {ch['num']} | {ch['call']} | **{ch['name']}** | {ch['tagline']} | live | 24/7 |")
            continue
        ids = list(dict.fromkeys(i for k in ch['pools'] for i in pool_items(ch, k)))
        hours = sum(programs[i]['d'] for i in ids) / 60
        out.append(f"| {ch['num']} | {ch['call']} | **{ch['name']}** | {ch['tagline']} | {len(ids)} | {hours:.0f} |")
    for ch in channels:
        if ch.get('live'):
            continue
        out += ['', f"## {ch['num']} {ch['call']}: {ch['name']}", '', f"*{ch['tagline']}*", '',
                f"Between programs: {ADS_LABEL.get(ch.get('ads'), ch.get('ads'))}.", '', '| Starts | Programming |', '|---|---|']
        out += schedule_lines(ch, ch['dayparts'], programs)
        for s in ch['seasons']:
            out += ['', f"**{s['name']}** ({s['from']} to {s['to']}):", '', '| Starts | Programming |', '|---|---|']
            out += schedule_lines(ch, s['dayparts'], programs)
        series = {}
        for key, p in ch['pools'].items():
            if 'items' not in p:
                continue
            first = programs[p['items'][0]]
            if first['k'] in ('live', 'tc'):
                continue
            if first['k'] == 'e':
                series.setdefault(first['sh'], set()).update(p['items'])
            else:
                titles = ', '.join(f"{programs[i]['t']} ({programs[i]['y']})" for i in p['items'])
                out += ['', f"- **{key}** ({len(p['items'])}): {titles}"]
        out += [f"\n- **{sh}**: {len(ids)} episodes" for sh, ids in series.items()]
    if ads:
        out += ['', '## Commercials', '', '| Pool | Spots | Minutes |', '|---|---|---|']
        out += [f"| {ADS_LABEL.get(k, k)} | {len(v)} | {sum(programs[i]['d'] for i in v):.0f} |" for k, v in ads.items()]
    if waiting:
        out += ['', '## Off the air', '', 'These channels have nothing to air until the library share is mounted (or their files are back) and the lineup is rebuilt:', '']
        out += [f'- {w}' for w in waiting]
    if missing:
        out += ['', '## Foreign films without English subtitles', '',
                'These play with no subtitles. In Plex, open the film, choose Subtitles → Search, then re-run the build '
                'and the subtitles Plex downloads are picked up automatically.', '']
        out += [f"- {programs[i]['t']} ({programs[i]['y']})" for i in sorted(missing, key=lambda i: programs[i]['t'])]
    if PENDING:
        out += ['', '## Waiting on Plex', '',
                'These are in `Downloads` but not in the Plex library yet. Move them into `Movies` and re-run the build to add them:', '']
        out += [f"- {t} → {', '.join(chs)}" for t, chs in PENDING.items()]
    open(path, 'w', encoding='utf-8').write('\n'.join(out) + '\n')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--check-iptv', action='store_true', help='probe the live streams and exit')
    ap.add_argument('--no-library', action='store_true', help='build without the Plex library even if its share is mounted')
    args = ap.parse_args()
    if args.check_iptv:
        return check_iptv()
    lib = None
    if not args.no_library and plex.available():
        print(f'Reading the Plex library at {plex.PLEX_DB}', file=sys.stderr)
        lib = plex.Library()
    elif not args.no_library:
        print(f'No Plex library at {plex.PLEX_DB}: building without the library channels', file=sys.stderr)
    try:
        channels, programs, sources, errors, waiting = resolve(CHANNELS + networked(LIBRARY_CHANNELS), Archive(), lib)
        if errors:
            print('\n'.join(errors), file=sys.stderr)
            sys.exit(1)
        missing, ads = [], {}
        if lib:
            missing = lib.attach(programs, sources, ENGLISH_LANGUAGE)
            ad_programs, ads = plex.build_ads(AD_SOURCES)
            programs.update(ad_programs)
            report = lib.report()
    finally:
        if lib:
            lib.close()
    os.makedirs(os.path.join(ROOT, 'ui', 'data'), exist_ok=True)
    lineup = dict(generated=datetime.datetime.now().isoformat(timespec='seconds'), channels=channels, programs=programs, ads=ads)
    with open(os.path.join(ROOT, 'ui', 'data', 'lineup.json'), 'w', encoding='utf-8') as f:
        json.dump(lineup, f, ensure_ascii=False, separators=(',', ':'))
    write_markdown(channels, programs, os.path.join(ROOT, 'LINEUP.md'), missing, ads, waiting)
    print(f"{len(channels)} channels, {len(programs)} programs.")
    if waiting:
        print(f"Off the air (nothing to air without the library): {', '.join(waiting)}")
    if lib:
        for line in report:
            print(line)


if __name__ == '__main__':
    main()
