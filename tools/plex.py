"""A Plex library as a source of programs, for build_lineup.py.

Plex keeps its catalog in an SQLite database: titles, years, genres, directors, episode
numbers, summaries, and where every file is. The build reads a *copy* of it (never the
live file) and turns the channels' movies(), rule() and show() pools into programs whose
files the box server plays from the library share (programs carry lib: a path under
LIBRARY_ROOT). Plex's audio-track and subtitle lists pick the soundtrack and, for
foreign-language films, English subtitles. The share's Commercials folder supplies the
spots between programs (AD_SOURCES in channels.py).

Settings (environment variables):
  LIBRARY_ROOT       where the share is mounted           (default /Volumes/PlexMediaServer)
  PLEX_DB            Plex's library database              (default: Plex's folder on the share)
  PLEX_PATH_PREFIX   how Plex itself spells the share's root in file paths (a NAS's own
                     path, e.g. /volume1/PlexMediaServer/), so they can be found under
                     LIBRARY_ROOT; leave it unset when Plex runs on this machine
Without the database the build goes on without the library channels.
"""
import gzip
import hashlib
import json
import os
import re
import shutil
import sqlite3
import subprocess
import tempfile
import unicodedata
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
LOCAL_ROOT = (os.environ.get('LIBRARY_ROOT') or '/Volumes/PlexMediaServer').rstrip('/') + '/'
PLEX_DB = os.environ.get('PLEX_DB') or os.path.join(
    LOCAL_ROOT, 'AppData', 'Plex Media Server', 'Plug-in Support', 'Databases', 'com.plexapp.plugins.library.db')
NAS_ROOT = os.environ.get('PLEX_PATH_PREFIX', '/volume1/PlexMediaServer/')
DURATION_CACHE = os.path.join(HERE, '.durations.json')   # runtimes Plex hasn't worked out yet
INTEGRITY_CACHE = os.path.join(HERE, '.integrity.json')  # files checked for unfinished-download holes
MEDIA_CACHE = os.path.join(HERE, '.media.json')          # runtimes and break cuts of the commercial reels
SUBS_DIR = os.path.join(ROOT, 'ui', 'data', 'subs')
VIDEO_EXT = ('.mp4', '.m4v', '.mkv', '.mpg', '.mpeg', '.vob', '.wmv', '.avi', '.mov', '.ts', '.webm', '.flv')


def available():
    """True when the share is mounted and Plex's database is on it."""
    return os.path.exists(PLEX_DB)


def norm(s):
    s = unicodedata.normalize('NFKD', s).casefold()
    return re.sub(r'[^0-9a-z]+', '', s)


def split(v):
    return [x for x in (v or '').split('|') if x]


def natural(s):
    return [int(x) if x.isdigit() else x.casefold() for x in re.split(r'(\d+)', s)]


def relpath(file):
    """A path as Plex records it, made relative to the share's root."""
    return file[len(NAS_ROOT):] if file and file.startswith(NAS_ROOT) else (file or '').lstrip('/')


def on_share(file):
    return bool(file) and os.path.exists(LOCAL_ROOT + relpath(file))


def open_copy(db_path):
    # copy next to the project, not into the system temp dir (the boot disk may be tight)
    cache = os.path.join(HERE, '.cache')
    os.makedirs(cache, exist_ok=True)
    tmp = tempfile.mkdtemp(prefix='plexdb-', dir=cache)
    for suffix in ('', '-wal', '-shm'):
        if os.path.exists(db_path + suffix):
            shutil.copy2(db_path + suffix, os.path.join(tmp, os.path.basename(db_path) + suffix))
    db = sqlite3.connect(os.path.join(tmp, os.path.basename(db_path)))
    db.row_factory = sqlite3.Row
    return db, tmp


def probe_minutes(file, cache):
    if file in cache:
        return cache[file]
    local = LOCAL_ROOT + relpath(file)
    try:
        out = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', local],
                             capture_output=True, text=True, timeout=30).stdout.strip()
        mins = round(float(out) / 60, 1)
    except Exception:
        mins = 0
    cache[file] = mins
    return mins


# ── the catalog ───────────────────────────────────────────────────────────────

def load_library(db):
    # Every file of every item. Plex can still list a file where it was at its last scan after
    # it's been moved, sometimes beside its new place: use the one that's there. An item with
    # none there is marked missing and stays off the air until Plex rescans.
    parts = {}
    for r in db.execute('select mi.metadata_item_id as item, mi.id as mi, p.file from media_items mi '
                        'join media_parts p on p.media_item_id = mi.id order by mi.id, p.id'):
        parts.setdefault(r['item'], []).append((r['mi'], r['file']))

    def media(item):
        files = parts.get(item) or [(None, None)]
        found = next(((mi, f) for mi, f in files if on_share(f)), None)
        mi, file = found or files[0]
        out = dict(mi=mi, file=file, missing=found is None and file is not None)
        # an episode stacked in parts (Plex's "- pt1", "- pt2"): all of them, in order
        stack = [relpath(f) for m, f in files if m == mi and f]
        if found and len(stack) > 1 and all(on_share(f) for m, f in files if m == mi and f):
            out['parts'] = stack
        return out

    movies = {}
    for r in db.execute("""
        select m.id, m.title, m.year, m.tags_genre, m.content_rating, m.duration, m.tags_country, m.tags_director,
               m.tags_star, m.summary, m.original_title
        from metadata_items m where m.metadata_type = 1"""):
        m = dict(id=f"m{r['id']}", title=r['title'], year=r['year'], genres=split(r['tags_genre']),
                 rating=r['content_rating'] or '', mins=round((r['duration'] or 0) / 60000, 1),
                 countries=split(r['tags_country']), directors=split(r['tags_director']),
                 cast=split(r['tags_star'])[:3], summary=(r['summary'] or '').strip(),
                 original=r['original_title'] or '', **media(r['id']))
        key = norm(f"{m['title']}{m['year']}")
        best = movies.get(key)
        # Plex sometimes keeps an empty duplicate; keep the one that's on the share and analyzed
        if not best or (not m['missing'], m['mins'], len(m['genres'])) > (not best['missing'], best['mins'], len(best['genres'])):
            movies[key] = m

    shows = {}
    for s in db.execute("select id, title, year, tags_genre, content_rating from metadata_items where metadata_type = 2"):
        eps = []
        for e in db.execute("""
            select e.id, e.title, e.summary, e.duration, se."index" as season, e."index" as episode
            from metadata_items se join metadata_items e on e.parent_id = se.id
            where se.parent_id = ? and e.metadata_type = 4
            order by se."index", e."index" """, (s['id'],)):
            eps.append(dict(id=f"e{e['id']}", title=e['title'] or '', summary=(e['summary'] or '').strip(),
                            mins=round((e['duration'] or 0) / 60000, 1), season=e['season'], episode=e['episode'],
                            **media(e['id'])))
        title = re.sub(r'\s*\(\d{4}\)$', '', s['title'])
        shows[norm(s['title'])] = dict(title=title, year=s['year'], genres=split(s['tags_genre']),
                                       rating=s['content_rating'] or '', episodes=eps)
    return movies, shows


def drop_incomplete(movies, shows):
    """Take files with zero-filled holes (downloads that never finished) off the air: they play
    until the hole, then stall. Checked once per file (size and date), at 16 points.
    Returns the names of the broken ones."""
    cache = json.load(open(INTEGRITY_CACHE)) if os.path.exists(INTEGRITY_CACHE) else {}
    broken = []

    def ok(rel):
        local = LOCAL_ROOT + rel
        try:
            st = os.stat(local)
        except OSError:
            return True  # not on the share: the missing-file logic handles it
        key = f'{st.st_size}:{int(st.st_mtime)}'
        if cache.get(rel, {}).get('key') == key:
            return cache[rel]['ok']
        good = True
        with open(local, 'rb') as fh:
            for k in range(16):
                fh.seek(int(st.st_size * k / 16))
                b = fh.read(65536)
                if b and not b.strip(b'\0'):
                    good = False
                    break
        cache[rel] = dict(key=key, ok=good)
        return good
    items = [(m, f"{m['title']} ({m['year']})") for m in movies.values()]
    items += [(e, f"{sh['title']} S{e['season']}E{e['episode']}") for sh in shows.values() for e in sh['episodes']]
    for x, name in items:
        if x.get('missing') or not x.get('file'):
            continue
        if not all(ok(r) for r in (x.get('parts') or [relpath(x['file'])])):
            x['missing'] = True
            broken.append(name)
    json.dump(cache, open(INTEGRITY_CACHE, 'w'))
    return broken


# ── shows filed on the share that Plex hasn't scanned yet ─────────────────────

def unscanned(title):
    """True if a show's folder is in TV Shows on the share but not yet in Plex's database."""
    try:
        names = os.listdir(os.path.join(LOCAL_ROOT, 'TV Shows'))
    except OSError:
        return False
    return any(norm(re.sub(r'\s*\(\d{4}\)|\s*\{[^}]*\}', '', n)) == norm(title) for n in names)


def disk_episodes(folder, known):
    """Episodes in a show folder on the share that Plex's database doesn't have (known: the
    relative paths it does), from their SxxEyy names. A split episode (... - pt1, - pt2,
    Plex's stacking) is one episode in parts."""
    eps = {}
    for root, _, files in os.walk(folder):
        if os.path.basename(root).startswith(('.', '@', '#')):
            continue
        for f in files:
            if not f.lower().endswith(VIDEO_EXT) or f.startswith('.'):
                continue
            p = os.path.join(root, f)
            m = re.search(r'[Ss](\d{1,2})[Ee](\d{1,3})', f)
            if not m or os.path.relpath(p, LOCAL_ROOT) in known:
                continue
            pt = re.search(r'\s*-\s*pt(\d+)\s*$', os.path.splitext(f)[0], re.I)
            title = os.path.splitext(f)[0][m.end():]
            title = re.sub(r'\s*-\s*pt\d+\s*$', '', title, flags=re.I).strip(' -._')
            e = eps.setdefault((int(m[1]), int(m[2])), dict(season=int(m[1]), episode=int(m[2]), title=title, parts=[]))
            e['parts'].append((int(pt[1]) if pt else 0, os.path.relpath(p, LOCAL_ROOT)))
    out = []
    for (se, ep), e in sorted(eps.items()):
        rels = [r for _, r in sorted(e['parts'])]
        out.append(dict(id='d' + hashlib.md5(rels[0].encode()).hexdigest()[:10], title=e['title'], summary='', mins=0,
                        season=se, episode=ep, mi=None, file=NAS_ROOT + rels[0], missing=False, parts=rels))
    return out


def add_unscanned(shows, db):
    """Put shows filed on the share since Plex's last TV scan on the air from their folders,
    and add new episodes of shows Plex has. Plex's own data takes over once it scans them.
    Returns {show title: episodes read from the folder}."""
    on_disk = {}
    known = {relpath(r[0]) for r in db.execute('select file from media_parts') if r[0]}
    root = LOCAL_ROOT + 'TV Shows'
    plex_folder = {}
    for key, sh in shows.items():
        for e in sh['episodes']:
            parts = relpath(e['file'] or '').split('/')
            if len(parts) > 2 and parts[0] == 'TV Shows':
                plex_folder.setdefault(parts[1], key)
    try:
        folders = sorted(os.listdir(root))
    except OSError:
        return on_disk
    for folder in folders:
        path = os.path.join(root, folder)
        if folder.startswith(('_', '.', '@', '#')) or not os.path.isdir(path):
            continue
        eps = disk_episodes(path, known)
        if not eps:
            continue
        key = plex_folder.get(folder)
        if key:
            have = {(e['season'], e['episode']) for e in shows[key]['episodes'] if not e['missing']}
            new = [e for e in eps if (e['season'], e['episode']) not in have]
            if not new:
                continue
            shows[key]['episodes'] = sorted(shows[key]['episodes'] + new, key=lambda e: (e['season'] or 0, e['episode'] or 0))
            on_disk[shows[key]['title']] = len(new)
        else:
            title = re.sub(r'\s*\(\d{4}\)|\s*\{[^}]*\}', '', folder).strip()
            year = re.search(r'\((\d{4})\)', folder)
            shows.setdefault(norm(title), dict(title=title, year=int(year[1]) if year else None, genres=[], rating='', episodes=eps))
            on_disk[title] = len(eps)
    return on_disk


def show_in_folder(shows, folder, title):
    """Every episode filed under TV Shows/<folder>, from whichever show Plex (or the share) put
    it in: a fan edit Plex mis-matches still airs as itself."""
    eps, meta = [], None
    for sh in shows.values():
        mine = [e for e in sh['episodes'] if relpath(e['file'] or '').startswith(f'TV Shows/{folder}/') and not e['missing']]
        if mine:
            eps += mine
            meta = meta or sh
    if not eps:
        return None
    eps = list({(e['season'], e['episode']): e for e in sorted(eps, key=lambda e: e['id'])}.values())
    return dict(title=title, year=meta['year'], genres=meta['genres'], rating=meta['rating'],
                episodes=sorted(eps, key=lambda e: (e['season'] or 0, e['episode'] or 0)))


def fill_episode_gaps(shows):
    cache = json.load(open(DURATION_CACHE)) if os.path.exists(DURATION_CACHE) else {}
    for show in shows.values():
        for e in show['episodes']:
            if not e['mins'] and e.get('parts'):
                e['mins'] = round(sum(probe_minutes(NAS_ROOT + r, cache) for r in e['parts']), 1)
            elif not e['mins'] and e['file']:
                e['mins'] = probe_minutes(e['file'], cache)
            if not e['title'] and e['file']:
                # "Show - S01E02 - Episode Title.mp4"
                m = re.search(r'S\d+E\d+\s*-\s*(.+)\.\w+$', e['file'])
                e['title'] = m.group(1) if m else ''
    json.dump(cache, open(DURATION_CACHE, 'w'), indent=0)


# ── audio + subtitles ─────────────────────────────────────────────────────────

ANGLO = {'United States of America', 'United Kingdom', 'Canada', 'Australia', 'New Zealand', 'Ireland'}
TEXT_SUBS = {'srt', 'subrip', 'ass', 'ssa', 'mov_text', 'webvtt'}
IMAGE_SUBS = {'pgs', 'hdmv_pgs_subtitle', 'vobsub', 'dvd_subtitle'}


def load_streams(db):
    streams = {}
    for r in db.execute("""
        select id, media_item_id, stream_type_id, "index", codec, language, forced, "default", url
        from media_streams where stream_type_id in (2, 3)"""):
        d = streams.setdefault(r['media_item_id'], {'audio': [], 'subs': []})
        item = dict(id=r['id'], index=r['index'], codec=(r['codec'] or '').lower(), lang=(r['language'] or '').lower(),
                    forced=bool(r['forced']), default=bool(r['default']), url=r['url'] or '')
        d['audio' if r['stream_type_id'] == 2 else 'subs'].append(item)
    return streams


def srt_to_vtt(raw):
    text = raw.decode('latin-1')
    for enc in ('utf-8-sig', 'cp1252'):
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    text = text.replace('\r\n', '\n').replace('\r', '\n')
    text = re.sub(r'(\d{1,2}:\d{2}:\d{2}),(\d{3})', r'\1.\2', text)
    return 'WEBVTT\n\n' + text.strip() + '\n'


def is_foreign(movie, english_language):
    """Best guess at a non-English soundtrack when the file doesn't say."""
    if not movie or f"{movie['title']} ({movie['year']})" in english_language:
        return False
    english_made = bool(ANGLO.intersection(movie['countries']))
    original = movie['original']
    if original and norm(original) != norm(movie['title']) and (re.search(r'[^\x00-\x7f]', original) or not english_made):
        return True
    return bool(movie['countries']) and not english_made


def sub_kind(sub):
    if sub['url'].startswith(('blob://', 'file://')):
        return 'vtt' if sub['codec'] in ('srt', 'subrip') else None
    if sub['codec'] in TEXT_SUBS:
        return 'text'
    if sub['codec'] in IMAGE_SUBS:
        return 'image'
    return None  # eia_608 and friends live inside the video stream


def attach_media(programs, sources, streams, blobs_db, english_language=frozenset()):
    """Pick the audio track and, for foreign-language programs, English subtitles (text ones
    Plex downloaded are written to ui/data/subs). Returns the foreign films left without."""
    os.makedirs(SUBS_DIR, exist_ok=True)
    missing = []
    for pid, (mi, movie) in sources.items():
        info = streams.get(mi)
        if not info:
            continue
        p = programs[pid]
        meta_foreign = is_foreign(movie, english_language)
        audio = sorted(info['audio'], key=lambda a: (not a['default'], a['index']))
        # English-language films sometimes default to a dub (Legend opens in Polish); anime gets
        # the English dub when there is one, the way it aired on US TV
        english = [a for a in audio if a['lang'].startswith('en')]
        if english and not meta_foreign:
            audio = english
        lang = audio[0]['lang'] if audio else ''
        if audio:
            p['ai'] = audio[0]['index']
        foreign = (not lang.startswith('en')) if lang else meta_foreign
        english = [x for x in info['subs'] if x['lang'].startswith('en') and sub_kind(x)]
        # English films get none: "forced" flags in rips are too often wrong to trust
        wanted = ([x for x in english if not x['forced']] or english) if foreign else []
        if not wanted:
            if foreign and p['k'] == 'm':
                missing.append(pid)
            continue
        rank = {'text': 0, 'vtt': 1, 'image': 2}
        best = min(wanted, key=lambda x: (rank[sub_kind(x)], x['index'] if x['index'] is not None else 99))
        kind = sub_kind(best)
        if kind == 'vtt':
            raw = None
            if best['url'].startswith('blob://') and blobs_db:
                row = blobs_db.execute("select blob from blobs where linked_type = 'media_stream' and linked_id = ?",
                                       (best['id'],)).fetchone()
                raw = gzip.decompress(row[0]) if row else None
            elif best['url'].startswith('file://'):
                local = LOCAL_ROOT + relpath(best['url'][len('file://'):])
                raw = open(local, 'rb').read() if os.path.exists(local) else None
            if not raw:
                continue
            name = f"{best['id']}.vtt"
            with open(os.path.join(SUBS_DIR, name), 'w', encoding='utf-8') as f:
                f.write(srt_to_vtt(raw))
            p['sub'] = dict(k='vtt', u=f'data/subs/{name}')
        else:
            p['sub'] = dict(k=kind, i=best['index'])
    return missing


def attach_video(programs, sources, db):
    """Codec, size and display aspect, for a server that decodes on hardware."""
    video = {r['id']: r for r in db.execute('select id, video_codec, width, height, display_aspect_ratio from media_items')}
    for pid, (mi, _) in sources.items():
        v = video.get(mi)
        if v and v['video_codec']:
            p = programs[pid]
            p['vc'], p['w'], p['h'] = v['video_codec'], v['width'], v['height']
            if v['display_aspect_ratio']:
                p['dar'] = round(v['display_aspect_ratio'], 3)


# ── the library, opened for a build ───────────────────────────────────────────

class Library:
    """Plex's catalog, read from a copy of its database for the length of a build."""

    def __init__(self, db_path=PLEX_DB):
        self.db, self.tmp = open_copy(db_path)
        blobs = db_path.replace('library.db', 'library.blobs.db')
        self.blobs, self.btmp = open_copy(blobs) if os.path.exists(blobs) else (None, None)
        self.movies, self.shows = load_library(self.db)
        self.on_disk = add_unscanned(self.shows, self.db)
        self.broken = drop_incomplete(self.movies, self.shows)
        self.streams = load_streams(self.db)
        fill_episode_gaps(self.shows)
        self.unscanned = set()  # shows a channel asked for that are on the share but not in Plex yet

    def attach(self, programs, sources, english_language=frozenset()):
        """Audio tracks, subtitles and video details for the library's programs; returns the
        foreign films without English subtitles."""
        missing = attach_media(programs, sources, self.streams, self.blobs, english_language)
        attach_video(programs, sources, self.db)
        return missing

    def report(self):
        """What's off the air and why, for the end of the build."""
        lines = []
        gone = sorted(({f"{m['title']} ({m['year']})" for m in self.movies.values() if m['missing']}
                       | {f"{s['title']}: {e['title'] or e['id']}" for s in self.shows.values() for e in s['episodes'] if e['missing']})
                      - set(self.broken))
        if gone:
            lines.append(f"Off the air until Plex rescans: {len(gone)} file(s) Plex lists aren't on the share (moved since its "
                         f"last scan). In Plex: the library's ⋯ menu → Scan Library Files, then rebuild.")
            lines += [f'  missing: {g}' for g in gone]
        if self.broken:
            lines.append(f"Off the air, unfinished downloads (zero-filled holes; re-download them): {', '.join(sorted(self.broken))}")
        if self.on_disk:
            lines.append(f"Read from the share until Plex scans them: {', '.join(f'{t} ({n} episodes)' for t, n in sorted(self.on_disk.items()))}.")
        if self.unscanned:
            lines.append(f"Waiting on Plex to scan {len(self.unscanned)} new show(s), standing in until then: {', '.join(sorted(self.unscanned))}. "
                         f"In Plex: TV Shows' ⋯ menu → Scan Library Files, then rebuild.")
        return lines

    def close(self):
        self.db.close()
        if self.blobs:
            self.blobs.close()
        shutil.rmtree(self.tmp, ignore_errors=True)
        if self.btmp:
            shutil.rmtree(self.btmp, ignore_errors=True)


# ── commercials from the share ────────────────────────────────────────────────

def videos(rel):
    """Finished video files in a folder on the share (downloads in progress end in .part)."""
    folder = LOCAL_ROOT + rel
    if not os.path.isdir(folder):
        return []
    return sorted((os.path.join(rel, f) for f in os.listdir(folder)
                   if not f.startswith('._') and f.lower().endswith(VIDEO_EXT)), key=natural)


class Media:
    """Runtimes (and break cuts) of files on the share, cached by path and size."""

    def __init__(self):
        self.cache = json.load(open(MEDIA_CACHE)) if os.path.exists(MEDIA_CACHE) else {}

    def save(self):
        json.dump(self.cache, open(MEDIA_CACHE, 'w'), indent=0)

    def _entry(self, rel):
        size = os.path.getsize(LOCAL_ROOT + rel)
        hit = self.cache.get(rel)
        if hit and hit['size'] == size and 'vc' in hit:
            return hit
        out = subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries',
                              'format=duration:stream=width,height,codec_name', '-of', 'json', LOCAL_ROOT + rel],
                             capture_output=True, text=True, timeout=60).stdout
        try:
            info = json.loads(out)
            secs = round(float(info['format']['duration']), 2)
            w, h, vc = info['streams'][0]['width'], info['streams'][0]['height'], info['streams'][0]['codec_name']
        except (ValueError, KeyError, IndexError):
            secs, w, h, vc = 0, 0, 0, ''
        self.cache[rel] = hit = dict(size=size, secs=secs, w=w, h=h, vc=vc)
        hit['box'] = self._box(rel, secs, w, h)
        return hit

    @staticmethod
    def _box(rel, secs, w, h):
        """Off-air recordings are 4:3. One saved as widescreen either has the old picture
        stretched across it, or sits between black bars; find the bars to crop off."""
        if not (w and h and w / h > 1.6 and secs > 2):
            return None
        widest = 0, 0
        for at in (0.15, 0.4, 0.65, 0.9) if secs > 60 else (secs / 2,):
            out = subprocess.run(['ffmpeg', '-hide_banner', '-nostdin', '-ss', str(secs * at if secs > 60 else at),
                                  '-i', LOCAL_ROOT + rel, '-map', '0:V:0', '-vf', 'cropdetect=24:2:0', '-frames:v', '24',
                                  '-an', '-f', 'null', '-'], capture_output=True, text=True, timeout=60).stderr
            for cw, cx in re.findall(r'crop=(\d+):\d+:(\d+):\d+', out):
                widest = max(widest, (int(cw), int(cx)))
        cw, cx = widest
        return [cw, cx] if 0 < cw < w * 0.9 else None

    def seconds(self, rels):
        with ThreadPoolExecutor(12) as pool:
            return dict(zip(rels, (e['secs'] for e in pool.map(self._entry, rels))))

    def box(self, rel):
        """How the server should shape the picture: pillarbox crop, and the codec."""
        e = self._entry(rel)
        return {'vc': e['vc'], **({'box': e['box']} if e.get('box') else {})}

    def cuts(self, rel):
        """Spots in a reel of commercial breaks: the stretches between black frames."""
        e = self._entry(rel)
        if 'spots' not in e:
            out = subprocess.run(['ffmpeg', '-hide_banner', '-nostdin', '-i', LOCAL_ROOT + rel, '-map', '0:V:0', '-an',
                                  '-vf', 'scale=160:-2,blackdetect=d=0.06:pix_th=0.12', '-f', 'null', '-'],
                                 capture_output=True, text=True).stderr
            blacks = [(float(a), float(b)) for a, b in re.findall(r'black_start:([\d.]+) black_end:([\d.]+)', out)]
            marks = [0.0] + [(a + b) / 2 for a, b in blacks] + [e['secs']]
            e['spots'] = [[round(a, 2), round(b - a, 2)] for a, b in zip(marks, marks[1:]) if 5 <= b - a <= 125]
            self.save()
        return e['spots']


def spot_title(rel):
    name = os.path.splitext(os.path.basename(rel))[0]
    name = re.sub(r'^\d{4}\s+', '', name)
    return re.sub(r'\s+(Full\s+)?Commercial(\s+Commercial)?$', '', name).strip() or name


def build_ads(sources_by_pool):
    """The commercial pools (AD_SOURCES): one program per spot, with its place in the file.
    Returns (programs, {pool: [program ids]})."""
    media = Media()
    programs, pools = {}, {}
    for pool, sources in sources_by_pool.items():
        ids = []
        for src in sources:
            if src.get('split'):
                for rel in videos(src['path']):
                    for k, (o, secs) in enumerate(media.cuts(rel)):
                        ids.append((rel, o, secs, f"{spot_title(rel)} ({k + 1})"))
            else:
                rels = [r for r in videos(src['path'])
                        if not (src.get('skip') and re.search(src['skip'], os.path.basename(r)))
                        and not (src.get('only') and not re.search(src['only'], os.path.basename(r)))]
                for rel, secs in media.seconds(rels).items():
                    if 3 <= secs <= 180:
                        ids.append((rel, 0, secs, spot_title(rel)))
        pools[pool] = []
        for rel, o, secs, title in ids:
            pid = 'ad_' + hashlib.sha1(f'{rel}@{o}'.encode()).hexdigest()[:10]
            programs[pid] = dict(k='ad', t=title, lib=rel, o=o, len=secs, d=round(secs / 60, 4), **media.box(rel))
            pools[pool].append(pid)
    media.save()
    return programs, {k: v for k, v in pools.items() if v}
