"""Feeds in, the app's files out.

Reads every show's RSS feed and writes, under OUT (served at /files/podcasts/):

  podcasts.json      the shows (title, author, category, art, newest date) and each one's newest episodes
  shows/<id>.json    one show's newest 100 episodes
  art/<id>.jpg       300 px cover art (fetched once; delete one to refetch)
  adfree/index.json  ad-free copies (empty until the ad-free pass exists)
  youtube/<id>.json  the videos of shows listed with a YouTube channel (youtube.py)

Episode IDs are the first 12 hex digits of the SHA-1 of the episode's <guid> (or its audio URL when there
is no guid). The Android app computes the same IDs, so progress matches whichever side read the feed.
A feed that fails keeps its previous file. Standard library only.
"""
import concurrent.futures
import email.utils
import hashlib
import html
import json
import os
import re
import time
import urllib.request
import xml.etree.ElementTree as ET

from . import __version__
from . import youtube

UA = 'Brookstream-Server/%s (podcast reader; +https://github.com/brooksr/brookstream)' % __version__
ITUNES = '{http://www.itunes.com/dtds/podcast-1.0.dtd}'
PODCAST = '{https://podcastindex.org/namespace/1.0}'   # Podcasting 2.0
TRANSCRIPT_KINDS = {'text/vtt': 'vtt', 'application/srt': 'srt', 'application/x-subrip': 'srt', 'text/srt': 'srt',
                    'application/json': 'json', 'text/plain': 'txt', 'text/html': 'html'}
TRANSCRIPT_ORDER = ['vtt', 'srt', 'json', 'txt', 'html']   # timed first
KEEP = 100          # episodes per show file
LATEST = 8          # episodes per show in podcasts.json
DESC = 600          # characters of episode description kept
ROW_DESC = 200      # ...and in podcasts.json's rows (two lines on the phone)
MAX_FEED = 20 * 1024 * 1024


def fetch(url, timeout=30):
    req = urllib.request.Request(url, headers={'User-Agent': UA, 'Accept': '*/*'})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read(MAX_FEED)


def ep_id(key):
    return hashlib.sha1(key.encode('utf-8')).hexdigest()[:12]


def text(s, limit=None):
    """HTML/entities out, whitespace collapsed."""
    if not s:
        return ''
    s = re.sub(r'<(br|p|/p|li|div)[^>]*>', ' ', s, flags=re.I)
    s = re.sub(r'<[^>]+>', '', s)
    s = html.unescape(s)
    s = re.sub(r'\s+', ' ', s).strip()
    if limit and len(s) > limit:
        s = s[:limit].rsplit(' ', 1)[0] + '…'
    return s


def seconds(v):
    """itunes:duration: '1:02:03', '62:03', '3723' or '3723.5'."""
    if not v:
        return 0
    v = v.strip()
    try:
        parts = [float(p) for p in v.split(':')]
    except ValueError:
        return 0
    total = 0
    for p in parts:
        total = total * 60 + p
    return int(total)


def when(v):
    if not v:
        return 0
    try:
        return int(email.utils.parsedate_to_datetime(v.strip()).timestamp())
    except (TypeError, ValueError, IndexError):
        return 0


def parse(xml_bytes):
    root = ET.fromstring(xml_bytes)
    ch = root.find('channel')
    if ch is None:
        raise ValueError('no <channel>')
    eps = []
    for item in ch.findall('item'):
        enc = item.find('enclosure')
        url = enc.get('url') if enc is not None else None
        if not url:
            continue
        kind = (enc.get('type') or '').lower()
        if kind and not kind.startswith('audio') and 'mpeg' not in kind:
            continue    # video-only episodes
        guid = (item.findtext('guid') or '').strip()
        chapters = item.find(PODCAST + 'chapters')
        ep = {
            'id': ep_id(guid or url),
            't': text(item.findtext('title')),
            'd': when(item.findtext('pubDate')),
            's': seconds(item.findtext(ITUNES + 'duration')),
            'u': url,
            'x': text(item.findtext(ITUNES + 'summary') or item.findtext('description'), DESC),
        }
        # Chapters as JSON and transcripts (Podcasting 2.0), as published.
        if chapters is not None and chapters.get('url') and 'json' in (chapters.get('type') or 'json'):
            ep['c'] = chapters.get('url')
        best = None
        for tr in item.findall(PODCAST + 'transcript'):
            kind = TRANSCRIPT_KINDS.get((tr.get('type') or '').lower())
            if kind and tr.get('url') and (best is None or TRANSCRIPT_ORDER.index(kind) < TRANSCRIPT_ORDER.index(best[0])):
                best = (kind, tr.get('url'))
        if best:
            ep['tt'], ep['tr'] = best
        eps.append(ep)
    eps.sort(key=lambda e: e['d'], reverse=True)
    img = ch.find(ITUNES + 'image')
    return {
        'title': text(ch.findtext('title')),
        'author': text(ch.findtext(ITUNES + 'author')),
        'desc': text(ch.findtext('description') or ch.findtext(ITUNES + 'summary'), 500),
        'image': img.get('href') if img is not None else (ch.findtext('image/url') or ''),
        'eps': eps[:KEEP],
    }



def show_id(feed):
    """An id for a show known only by its feed URL (directory shows keep the directory's id)."""
    return 'f' + ep_id(feed.strip())


def write_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, separators=(',', ':'))
    os.replace(tmp, path)


def art(show, out, fetcher=fetch):
    path = os.path.join(out, 'art', show['id'] + '.jpg')
    if os.path.exists(path):
        return True
    url = show.get('art')
    if not url:
        return False
    # Apple's art server sizes on request; any other host is fetched as is.
    url = re.sub(r'/\d+x\d+bb\.(jpg|png|webp)$', '/300x300bb.jpg', url)
    try:
        data = fetcher(url)
    except Exception as e:     # noqa: BLE001 - keep going without art
        print('  art failed for', show.get('title') or show['id'], e)
        return False
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + '.tmp', 'wb') as f:
        f.write(data)
    os.replace(path + '.tmp', path)
    return True


def one(show, out, fetcher=fetch, addons=None):
    path = os.path.join(out, 'shows', show['id'] + '.json')
    try:
        feed = parse(fetcher(show['feed']))
    except Exception as e:     # noqa: BLE001 - one bad feed shouldn't stop the rest
        print('  FAILED', show.get('title') or show['feed'], '-', e)
        try:
            with open(path, encoding='utf-8') as f:
                return json.load(f)
        except (OSError, ValueError):
            return None
    if not show.get('art') and feed['image']:
        show['art'] = feed['image']
    feed['eps'] = youtube.videos(show, feed['eps'], out, fetcher, ep_id, text)
    if addons is not None:
        feed['eps'] = addons.episodes(show, feed['eps'], out)
    data = {
        'id': show['id'],
        'title': show.get('title') or feed['title'],
        'author': show.get('author') or feed['author'],
        'desc': feed['desc'],
        'image': feed['image'],
        'eps': feed['eps'],
    }
    write_json(path, data)
    return data


def normalize(shows):
    """De-duplicated shows with ids: [{id, feed, title?, author?, art?, category?}]."""
    seen, out = set(), []
    for s in shows:
        feed = (s.get('feed') or '').strip()
        if not feed.startswith(('http://', 'https://')):
            continue
        sid = str(s.get('id') or show_id(feed))
        if not re.fullmatch(r'[A-Za-z0-9_-]{1,64}', sid) or sid in seen:
            continue
        seen.add(sid)
        out.append(dict(s, id=sid, feed=feed))
    return out


def build(shows, out, fetcher=fetch, workers=8, addons=None):
    """Reads every feed and writes podcasts.json. Returns the number of shows listed."""
    shows = normalize(shows)
    os.makedirs(os.path.join(out, 'shows'), exist_ok=True)
    started = time.time()
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        results = list(pool.map(lambda s: one(s, out, fetcher, addons), shows))
        arts = list(pool.map(lambda s: art(s, out, fetcher), shows))
    index = []
    for show, data, has_art in zip(shows, results, arts):
        if not data:
            continue
        eps = data['eps']
        index.append({
            'id': show['id'],
            'title': data['title'],
            'author': data['author'],
            'feed': show['feed'],
            'category': show.get('category') or 'Other',
            'image': show.get('art') or data.get('image', ''),
            'art': 'art/' + show['id'] + '.jpg' if has_art else '',
            'newest': eps[0]['d'] if eps else 0,
            'count': len(eps),
            **({'id3chapters': True} if show.get('id3chapters') else {}),   # chapters only in the audio's ID3 tags
            # The newest episodes with audio, and the 2 newest YouTube-only videos.
            'eps': [dict({k: e[k] for k in ('id', 't', 'd', 's', 'u', 'c', 'tr', 'tt', 'e', 'v', 'yt') if k in e},
                         **({'x': e['x'][:ROW_DESC]} if e.get('x') else {}))
                    for e in [x for x in eps if not x.get('yt')][:LATEST] + [x for x in eps if x.get('yt')][:2]],
        })
    write_json(os.path.join(out, 'podcasts.json'), {'updated': int(time.time()), 'shows': index})
    adfree = os.path.join(out, 'adfree', 'index.json')
    if not os.path.exists(adfree):
        write_json(adfree, {'eps': {}})
    # Show files of shows no longer followed go.
    keep = {s['id'] + '.json' for s in shows}
    for name in os.listdir(os.path.join(out, 'shows')):
        if name.endswith('.json') and name not in keep:
            os.remove(os.path.join(out, 'shows', name))
    print('%d of %d shows in %.0f s' % (len(index), len(shows), time.time() - started), flush=True)
    return len(index)
