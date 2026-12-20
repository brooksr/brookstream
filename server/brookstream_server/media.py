"""Your own audiobooks, music, movies and shows, from folders on the server: the media server API the app reads.

    BROOKSTREAM_BOOKS    one folder per book (or one .m4b/.mp3 file per book); "Author - Title" names help
    BROOKSTREAM_MUSIC    any layout; albums come from the files' tags, else from the folders (Artist/Album/…)
    BROOKSTREAM_MOVIES   one file per movie, or a folder per movie: "Name (2010)"
    BROOKSTREAM_SHOWS    a folder per show, episodes named S01E02 (or 1x02), optionally in "Season 1" folders

An IMDb id anywhere in a name ("[tt0111161]", "{imdb-tt0111161}") matches the item to the Watch list; with a
TMDB key, movies and shows without one are looked up by name and year. Cover art: cover/folder/poster images
beside the files, else art embedded in the audio.

Routes (under /media): books.json, music/albums?q=, music/album/<id>, music/shuffle?n=, video/library,
video/library/<id>, watch/search?q=, file/<id>, art/<id>.
"""
import hashlib
import json
import os
import random
import re
import shutil
import subprocess
import threading
import time

AUDIO = {'.mp3', '.m4a', '.m4b', '.aac', '.ogg', '.opus', '.flac', '.wav'}
VIDEO = {'.mp4', '.mkv', '.webm', '.mov', '.m4v', '.avi', '.ts'}
IMAGES = ('cover', 'folder', 'poster', 'front', 'album', 'art')
IMDB = re.compile(r'\b(tt\d{7,9})\b')
YEAR = re.compile(r'[\(\[]((?:19|20)\d\d)[\)\]]')
EPISODE = re.compile(r'[Ss](\d{1,2})[ ._-]?[Ee](\d{1,3})|\b(\d{1,2})x(\d{2,3})\b')


def ident(prefix, path):
    return prefix + hashlib.sha1(path.encode()).hexdigest()[:12]


def natural(s):
    return [int(p) if p.isdigit() else p.lower() for p in re.split(r'(\d+)', s)]


def clean_name(name):
    name = IMDB.sub('', name)
    name = re.sub(r'\{[^}]*\}|\[[^\]]*\]', '', name)
    name = YEAR.sub('', name)
    name = re.sub(r'[._]+', ' ', name)
    return re.sub(r'\s+', ' ', name).strip(' -')


def image_in(folder, stem=None):
    try:
        names = sorted(os.listdir(folder))
    except OSError:
        return None
    pics = [n for n in names if os.path.splitext(n)[1].lower() in ('.jpg', '.jpeg', '.png', '.webp')]
    if stem:
        for n in pics:
            if os.path.splitext(n)[0].lower() == stem.lower():
                return os.path.join(folder, n)
    for want in IMAGES:
        for n in pics:
            if os.path.splitext(n)[0].lower() == want:
                return os.path.join(folder, n)
    return os.path.join(folder, pics[0]) if len(pics) == 1 else None


class Probe:
    """Duration and tags by ffprobe, kept by path, size and time, so a rescan only reads what changed."""

    def __init__(self, path):
        self.path = path
        self.ok = bool(shutil.which('ffprobe'))
        try:
            with open(path, encoding='utf-8') as f:
                self.cache = json.load(f)
        except (OSError, ValueError):
            self.cache = {}
        self.used = set()
        self.dirty = False

    def __call__(self, full):
        st = os.stat(full)
        stamp = '%d:%d' % (st.st_size, int(st.st_mtime))
        self.used.add(full)
        hit = self.cache.get(full)
        if hit and hit[0] == stamp:
            return hit[1], hit[2]
        secs, tags = 0, {}
        if self.ok:
            try:
                out = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration:format_tags', '-of', 'json', full],
                                     capture_output=True, text=True, timeout=60).stdout
                fmt = json.loads(out or '{}').get('format', {})
                secs = int(float(fmt.get('duration') or 0))
                tags = {k.lower(): str(v)[:200] for k, v in (fmt.get('tags') or {}).items()
                        if k.lower() in ('title', 'artist', 'album', 'album_artist', 'date', 'track', 'disc')}
            except (subprocess.SubprocessError, ValueError, OSError):
                pass
        self.cache[full] = [stamp, secs, tags]
        self.dirty = True
        return secs, tags

    def save(self):
        if self.dirty or set(self.cache) - self.used:
            self.cache = {k: v for k, v in self.cache.items() if k in self.used}
            tmp = self.path + '.part'
            with open(tmp, 'w', encoding='utf-8') as f:
                json.dump(self.cache, f)
            os.replace(tmp, self.path)
            self.dirty = False
        self.used = set()


def walk(root, exts):
    out = []
    for dirpath, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if not d.startswith('.')]
        out += [os.path.join(dirpath, f) for f in files if not f.startswith('.') and os.path.splitext(f)[1].lower() in exts]
    return sorted(out, key=natural)


def num(v):
    m = re.match(r'\d+', v or '')
    return int(m.group()) if m else 0


class Library:
    def __init__(self, data, env=os.environ, tmdb=None):
        self.dirs = {k: env.get('BROOKSTREAM_' + k.upper(), '') for k in ('books', 'music', 'movies', 'shows')}
        # Folders that exist and hold something (compose mounts empty ones when none are given).
        self.dirs = {k: os.path.abspath(v) for k, v in self.dirs.items() if v and os.path.isdir(v) and any(not n.startswith('.') for n in os.listdir(v))}
        self.art_dir = os.path.join(data, 'media-art')
        self.probe = Probe(os.path.join(data, 'media-cache.json'))
        self.tmdb = tmdb
        self.lock = threading.Lock()
        self.files, self.arts = {}, {}
        self.books, self.albums, self.tracks, self.video, self.episodes = [], [], {}, [], {}
        self.scanned = 0

    @property
    def enabled(self):
        return bool(self.dirs)

    # ---------- scanning ----------

    def scan(self):
        files, arts = {}, {}
        books = self._books(files, arts) if 'books' in self.dirs else []
        albums, tracks = self._music(files, arts) if 'music' in self.dirs else ([], {})
        video, episodes = self._video(files, arts)
        self.probe.save()
        with self.lock:
            self.files, self.arts = files, arts
            self.books, self.albums, self.tracks, self.video, self.episodes = books, albums, tracks, video, episodes
            self.scanned = int(time.time())
        return {'books': len(books), 'albums': len(albums), 'video': len(video)}

    def _art(self, arts, key, folder, audio=None, stem=None):
        pic = image_in(folder, stem)
        if not pic and audio and shutil.which('ffmpeg'):
            os.makedirs(self.art_dir, exist_ok=True)
            out = os.path.join(self.art_dir, key + '.jpg')
            if not os.path.exists(out) and not os.path.exists(out + '.none'):
                r = subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', audio, '-an', '-frames:v', '1', out],
                                   capture_output=True, timeout=60)
                if r.returncode != 0 or not os.path.exists(out):
                    open(out + '.none', 'w').close()
            pic = out if os.path.exists(out) else None
        if pic:
            arts[key] = pic
            return True
        return False

    def _books(self, files, arts):
        root = self.dirs['books']
        out = []
        for name in sorted(os.listdir(root), key=natural):
            full = os.path.join(root, name)
            if name.startswith('.'):
                continue
            parts = walk(full, AUDIO) if os.path.isdir(full) else ([full] if os.path.splitext(name)[1].lower() in AUDIO else [])
            if not parts:
                continue
            bid = ident('b', name)
            probed = [(p,) + self.probe(p) for p in parts]
            tags = probed[0][2]
            base = clean_name(os.path.splitext(name)[0] if not os.path.isdir(full) else name)
            author, title = (base.split(' - ', 1) + [''])[:2] if ' - ' in base else ('', base)
            title = tags.get('album') or title or base
            author = tags.get('album_artist') or tags.get('artist') or author
            book = {'id': bid, 'title': title, 'author': author, 'folder': name, 'secs': sum(p[1] for p in probed), 'parts': []}
            if self._art(arts, bid, full if os.path.isdir(full) else root, parts[0], None if os.path.isdir(full) else os.path.splitext(name)[0]):
                book['art'] = 'art/' + bid
            for i, (p, secs, t) in enumerate(probed):
                pid = ident('p', os.path.relpath(p, root))
                files[pid] = p
                book['parts'].append({'title': t.get('title') or clean_name(os.path.splitext(os.path.basename(p))[0]) or 'Part %d' % (i + 1),
                                      'secs': secs, 'url': 'file/' + pid})
            out.append(book)
        return out

    def _music(self, files, arts):
        root = self.dirs['music']
        albums, tracks = {}, {}
        for p in walk(root, AUDIO):
            secs, tags = self.probe(p)
            rel = os.path.relpath(p, root)
            folder = os.path.dirname(p)
            album = tags.get('album') or (os.path.basename(folder) if folder != root else 'Singles')
            artist = tags.get('album_artist') or tags.get('artist') or (
                os.path.basename(os.path.dirname(folder)) if os.path.dirname(folder).startswith(root) and os.path.dirname(folder) != root else '')
            aid = ident('a', (artist + '/' + album).lower())
            if aid not in albums:
                albums[aid] = {'id': aid, 'name': album, 'artist': artist, 'year': num(tags.get('date')), 'art': ''}
                if self._art(arts, aid, folder, p):
                    albums[aid]['art'] = 'art/' + aid
                tracks[aid] = []
            tid = ident('t', rel)
            files[tid] = p
            tracks[aid].append({'id': tid, 'name': tags.get('title') or clean_name(os.path.splitext(os.path.basename(p))[0]),
                                'artist': tags.get('artist') or artist, 'album': album, 'albumId': aid,
                                'art': albums[aid]['art'], 'secs': secs, 'url': 'file/' + tid,
                                '_order': (num(tags.get('disc')), num(tags.get('track')), natural(os.path.basename(p)))})
        for lst in tracks.values():
            lst.sort(key=lambda t: t['_order'])
        out = sorted(albums.values(), key=lambda a: (a['artist'].lower(), a['year'], a['name'].lower()))
        return out, tracks

    def _video(self, files, arts):
        items, episodes = [], {}
        if 'movies' in self.dirs:
            root = self.dirs['movies']
            for p in walk(root, VIDEO):
                rel = os.path.relpath(p, root)
                if re.search(r'(^|/)(extras|featurettes|trailers|samples?)/', rel, re.I) or re.search(r'[-.]sample\.', p, re.I):
                    continue
                folder = os.path.dirname(p)
                named = os.path.basename(folder) if folder != root else os.path.splitext(os.path.basename(p))[0]
                mid = ident('m', rel)
                files[mid] = p
                secs, _ = self.probe(p)
                year = YEAR.search(named) or YEAR.search(os.path.basename(p))
                imdb = IMDB.search(rel)
                item = {'id': mid, 'type': 'movie', 'name': clean_name(named), 'year': int(year.group(1)) if year else 0,
                        'imdb': imdb.group(1) if imdb else '', 'overview': '', 'art': '', 'added': int(os.path.getmtime(p)),
                        'secs': secs, 'url': 'file/' + mid}
                if self._art(arts, mid, folder, stem=os.path.splitext(os.path.basename(p))[0] if folder == root else None):
                    item['art'] = 'art/' + mid
                items.append(item)
        if 'shows' in self.dirs:
            root = self.dirs['shows']
            for name in sorted(os.listdir(root), key=natural):
                full = os.path.join(root, name)
                if name.startswith('.') or not os.path.isdir(full):
                    continue
                sid = ident('s', name)
                eps = []
                for p in walk(full, VIDEO):
                    base = os.path.basename(p)
                    m = EPISODE.search(base)
                    season_dir = re.search(r'season\s*(\d+)', os.path.relpath(p, full), re.I)
                    season = int(m.group(1) or m.group(3)) if m else (int(season_dir.group(1)) if season_dir else 1)
                    number = int(m.group(2) or m.group(4)) if m else len(eps) + 1
                    eid = ident('e', os.path.relpath(p, root))
                    files[eid] = p
                    title = clean_name(EPISODE.split(os.path.splitext(base)[0])[-1]) if m else clean_name(os.path.splitext(base)[0])
                    eps.append({'id': eid, 'season': season, 'episode': number, 'name': title or 'Episode %d' % number,
                                'secs': self.probe(p)[0], 'url': 'file/' + eid})
                if not eps:
                    continue
                eps.sort(key=lambda e: (e['season'], e['episode']))
                year = YEAR.search(name)
                imdb = IMDB.search(name)
                item = {'id': sid, 'type': 'show', 'name': clean_name(name), 'year': int(year.group(1)) if year else 0,
                        'imdb': imdb.group(1) if imdb else '', 'overview': '', 'art': '',
                        'added': max(int(os.path.getmtime(files[e['id']])) for e in eps), 'secs': 0, 'url': ''}
                if self._art(arts, sid, full):
                    item['art'] = 'art/' + sid
                items.append(item)
                episodes[sid] = eps
        if self.tmdb:
            for item in items:
                if not item['imdb'] or not item['art'] or not item['overview']:
                    try:
                        found = self.tmdb.lookup('movie' if item['type'] == 'movie' else 'tv', item['name'], item['year'])
                    except Exception as e:     # noqa: BLE001 - TMDB down or the key refused: the library still lists it
                        print('  TMDB lookup failed for', item['name'], '-', e, flush=True)
                        found = None
                    if found:
                        item['imdb'] = item['imdb'] or found.get('imdb', '')
                        item['overview'] = item['overview'] or found.get('overview', '')
                        item['year'] = item['year'] or found.get('year', 0)
                        if not item['art'] and found.get('poster'):
                            item['art'] = found['poster']
        items.sort(key=lambda i: -i['added'])
        return items, episodes

    # ---------- answering ----------

    @staticmethod
    def _abs(base, obj):
        """Relative 'file/…' and 'art/…' links -> full URLs at the address the app used."""
        out = dict(obj)
        for k in ('url', 'art'):
            v = out.get(k)
            if v and not v.startswith('http'):
                out[k] = base + '/' + v
        out.pop('_order', None)
        return out

    def books_json(self, base):
        with self.lock:
            return {'books': [dict(self._abs(base, b), parts=[self._abs(base, p) for p in b['parts']]) for b in self.books]}

    def albums_json(self, base, q=''):
        q = q.strip().lower()
        with self.lock:
            hits = [a for a in self.albums if not q or q in (a['name'] + ' ' + a['artist']).lower()
                    or any(q in t['name'].lower() for t in self.tracks.get(a['id'], []))]
            return {'albums': [self._abs(base, a) for a in hits]}

    def album_json(self, base, aid):
        with self.lock:
            if aid not in self.tracks:
                return None
            return {'tracks': [self._abs(base, t) for t in self.tracks[aid]]}

    def shuffle_json(self, base, n):
        with self.lock:
            every = [t for lst in self.tracks.values() for t in lst]
        return {'tracks': [self._abs(base, t) for t in random.sample(every, min(max(1, n), len(every), 500))]}

    def video_json(self, base):
        with self.lock:
            return {'items': [self._abs(base, i) for i in self.video]}

    def episodes_json(self, base, sid):
        with self.lock:
            if sid not in self.episodes:
                return None
            return {'episodes': [self._abs(base, e) for e in self.episodes[sid]]}

    def file(self, fid):
        with self.lock:
            return self.files.get(fid)

    def art(self, aid):
        with self.lock:
            return self.arts.get(aid)
