"""A show's YouTube channel: a Watch button on episodes that have a video, and videos-only shows.

For a show listed with "youtube": {"channel": "UC...", "only": false} (in shows.json), the channel's own
feed (its newest 15 videos) is read on each refresh and kept in youtube/<show id>.json (the last 60).
A video whose title matches an episode published within 10 days of it gives that episode 'v' (its video
id). With "only", the other videos (not Shorts) are listed too, as episodes with 'yt': 1 and no audio.
Scheduled live streams and premieres that haven't started are left out until they air.
"""
import json
import os
import re
import time
import urllib.request
import xml.etree.ElementTree as ET

YT = '{http://www.youtube.com/xml/schemas/2015}'
ATOM = '{http://www.w3.org/2005/Atom}'
MEDIA = '{http://search.yahoo.com/mrss/}'
STOP = {'the', 'and', 'with', 'podcast', 'full', 'episode', 'for', 'you', 'are', 'from', 'this', 'that'}
KEEP = 60
MATCH_DAYS = 10


def words(t):
    t = re.sub(r'#\d+|\bep\.?\s*\d+|\bepisode \d+|[^a-z0-9 ]', ' ', t.lower())
    return set(w for w in t.split() if len(w) > 2 and w not in STOP)


def same(a, b):
    """Two titles name the same episode."""
    wa, wb = words(a), words(b)
    if not wa or not wb:
        return False
    return len(wa & wb) >= max(2, 0.6 * min(len(wa), len(wb)))


def iso(v):
    try:
        return int(time.mktime(time.strptime(v[:19], '%Y-%m-%dT%H:%M:%S')) - time.timezone)
    except (TypeError, ValueError):
        return 0


def watch_page(vid):
    # YouTube leaves the player data out for unfamiliar user agents.
    req = urllib.request.Request('https://www.youtube.com/watch?v=' + vid,
                                 headers={'User-Agent': 'Mozilla/5.0', 'Accept-Language': 'en'})
    with urllib.request.urlopen(req, timeout=15) as r:
        return r.read()


def upcoming(vid, page=watch_page):
    """True for a live stream or premiere that hasn't started. The feed lists those like any video, with
    0 views, so only 0-view videos are checked, on their watch page."""
    try:
        return b'"isUpcoming":true' in page(vid)
    except Exception:     # noqa: BLE001 - can't tell; list it
        return False


def videos(show, eps, out, fetcher, ep_id, text, page=watch_page):
    """[eps] with 'v' on the matched ones (and the channel's other videos, with "only"), newest first."""
    yt = show.get('youtube')
    if not isinstance(yt, dict) or not re.fullmatch(r'[A-Za-z0-9_-]{6,64}', str(yt.get('channel', ''))):
        return eps
    path = os.path.join(out, 'youtube', show['id'] + '.json')
    try:
        with open(path, encoding='utf-8') as f:
            known = {v['v']: v for v in json.load(f)}
    except (OSError, ValueError):
        known = {}
    try:
        root = ET.fromstring(fetcher('https://www.youtube.com/feeds/videos.xml?channel_id=' + yt['channel']))
        for e in root.findall(ATOM + 'entry'):
            vid = e.findtext(YT + 'videoId')
            link = e.find(ATOM + 'link')
            if not vid or (link is not None and '/shorts/' in (link.get('href') or '')):
                continue
            group = e.find(MEDIA + 'group')
            stats = group.find(MEDIA + 'community/' + MEDIA + 'statistics') if group is not None else None
            if stats is not None and stats.get('views') == '0' and upcoming(vid, page):
                known.pop(vid, None)
                continue
            known[vid] = {'v': vid, 't': text(e.findtext(ATOM + 'title')), 'd': iso(e.findtext(ATOM + 'published')),
                          'x': text(group.findtext(MEDIA + 'description') if group is not None else '', 600)}
    except Exception as e:     # noqa: BLE001 - keep what we had
        print('  youtube failed for', show.get('title') or show['id'], '-', e)
    vids = sorted(known.values(), key=lambda v: v['d'], reverse=True)[:KEEP]
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(vids, f, ensure_ascii=False)
    os.replace(tmp, path)
    extra = []
    for v in vids:
        match = next((ep for ep in eps if 'v' not in ep and abs(ep['d'] - v['d']) < MATCH_DAYS * 86400 and same(ep['t'], v['t'])), None)
        if match:
            match['v'] = v['v']
        elif yt.get('only'):
            extra.append({'id': ep_id('yt:' + v['v']), 't': v['t'], 'd': v['d'], 's': 0, 'u': '', 'x': v['x'], 'v': v['v'], 'yt': 1})
    return sorted(eps + extra, key=lambda e: e['d'], reverse=True)
