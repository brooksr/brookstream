#!/usr/bin/env python3
"""Makes the demo's static "server" (demo/server/): fictional shows with an ad-free copy, its chapters,
summary and transcript, a Watch list, an audiobook, a movie and a show. Everything in it is made up here.

    python3 demo/make.py            needs ffmpeg and espeak-ng (brew/apt install espeak-ng)

The page (index.html?demo) reads these files through demo.js instead of a server. Voices are eSpeak NG's
(its output carries no licence terms); set DEMO_HOST_VOICE / DEMO_AD_VOICE to other espeak-ng voices.
DEMO_VOICES=folder: recordings to use instead for everything but the inserted ad, one per line of text, named
<sha1 of the text>.wav (`python3 demo/make.py lines` prints them). The published demo's host is the author's
voice, cloned with Qwen3-TTS (Apache-2.0) from the author's own recording.
"""
import hashlib
import html
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'server')
REL = 'demo/server/'                      # links in the JSON, relative to the page; demo.js makes them absolute
HOST = os.environ.get('DEMO_HOST_VOICE', 'en-us+f3')
GUEST = os.environ.get('DEMO_GUEST_VOICE', 'en-gb+m3')
AD = os.environ.get('DEMO_AD_VOICE', 'en-us+m7')
NOW = 1797724800                          # a fixed date (2026-12-18), so the files don't change on every run
GAP = 0.45

# (voice, text, kind): kind 'ad' is an inserted ad, 'sponsor' a host read, 'promo' self-promotion, '' the show.
FOG = [
    (HOST, "Welcome to The Lighthouse Hour. I'm your host, and today we're talking about fog, and why it gathers "
           "along the coast at the end of summer.", ''),
    (AD, "Tired of cold toast? The Toastmaster Nine Thousand keeps every slice warm for a full hour. "
         "Visit toastmaster dot example today. Toast responsibly.", 'ad'),
    (GUEST, "Fog forms when warm, wet air drifts over cold water. The air cools, and the water it carries "
            "condenses into tiny droplets, like your breath on a winter morning.", ''),
    (HOST, "And the keepers learned to read it. A low bank at dawn usually burned off by noon. But a grey wall "
           "at dusk could sit on the harbor for days.", ''),
    (HOST, "This episode is brought to you by Driftwood Mattresses. I sleep on one every night, and they're made "
           "from recycled sails. Go to driftwood dot example and use code LIGHTHOUSE for twenty percent off.", 'sponsor'),
    (GUEST, "Before radar, keepers sounded fog signals. First bells, then sirens, then the great diaphones "
            "you could hear ten miles out to sea.", ''),
    (HOST, "If you like this show, you'll love our sister show, Small Engines, wherever you get podcasts.", 'promo'),
    (HOST, "That's all for this week. Keep a light on.", ''),
]
LOG = [
    (HOST, "This is The Lighthouse Hour. This week, a page from an old keeper's log.", ''),
    (GUEST, "March the ninth. Wind from the north east. Lamp lit at five fifty. Two ships passed in the night, "
            "both well clear of the rocks. Oil running low; the supply boat is three days late.", ''),
    (HOST, "Three days late, and he still lit the lamp every night. Next week: how the lenses were made.", ''),
]
ENGINES = [
    (GUEST, "Welcome to Small Engines. Today, three myths about two stroke motors, and the one that's true.", ''),
    (HOST, "Myth one: more oil means more protection. It doesn't. Too much oil fouls the plug and the motor "
           "runs worse, not better.", ''),
    (GUEST, "That's it for this week. Go fix something.", ''),
]
BOOK = [
    (GUEST, "Chapter one. The tide came in twice a day, and twice a day the keeper's daughter walked out to meet "
            "it, carrying a lantern she did not need.", ''),
]

WATCH = [  # fictional titles; the services are real names, to show how the list reads
    ('m1', 'movie', 'Night Train', 1999, ['Thriller'], 7.4, ['netflix'], 101, 'A sleeper car, a missing passenger, '
     'and six hours until the border.', ['Oscar nominee: Best Sound'], 'tt99990001'),
    ('t1', 'tv', 'Harbor Lights', 2021, ['Drama'], 8.1, ['hulu'], 2, 'A fishing town, a new harbor master, '
     'and a storm season nobody forgets.', ['Emmy: Outstanding Drama Series'], 'tt99990002'),
    ('m2', 'movie', 'Paper Moonrise', 2010, ['Comedy', 'Romance'], 6.9, [], 94, 'Two rival origami teachers share '
     'one classroom for a summer.', [], ''),
    ('m3', 'movie', 'The Long Quiet', 2017, ['Drama'], 7.8, ['prime'], 128, 'A lighthouse keeper and the last '
     'winter before the light goes automatic.', ['Golden Globe nominee: Best Motion Picture - Drama'], ''),
    ('t2', 'tv', 'Small Engines', 2023, ['Reality', 'Documentary'], 7.2, ['tubi'], 3, 'A repair shop that '
     'fixes anything with a pull cord.', [], ''),
    ('m4', 'movie', 'Saltwater Kings', 2005, ['Adventure'], 6.4, ['netflix', 'prime'], 112, 'Three brothers, one '
     'boat, and a treasure map drawn on a napkin.', [], ''),
    ('t3', 'tv', 'Fog Signal', 2019, ['Mystery', 'Crime'], 8.4, ['prime'], 4, 'A coastal detective who only '
     'works the night shift.', ['BAFTA: Best Drama Series'], ''),
    ('m5', 'movie', 'Lantern Walk', 2022, ['Family', 'Animation'], 7.0, ['hulu', 'tubi'], 88, 'A girl, a lantern '
     'and a tide that comes in early.', [], ''),
]
SERVICES = [('netflix', 'Netflix'), ('prime', 'Prime Video'), ('hulu', 'Hulu'), ('tubi', 'Tubi')]
COLORS = ['#1f4e5f', '#5f3b1f', '#3b1f5f', '#1f5f3b', '#5f1f3b', '#4b5f1f', '#1f2f5f', '#5f4b1f']


def run(*cmd):
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def duration(path):
    out = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', path],
                         check=True, capture_output=True, text=True).stdout
    return float(out.strip())


def speak(parts, tmp, name):
    """Each part to a WAV, with a short gap after it; returns [(start, end, text, kind)] and the WAV list."""
    wavs, times, t = [], [], 0.0
    for i, (voice, text, kind) in enumerate(parts):
        wav = os.path.join(tmp, '%s-%d.wav' % (name, i))
        recorded = os.path.join(os.environ.get('DEMO_VOICES', ''), line_id(text) + '.wav')
        if kind != 'ad' and os.environ.get('DEMO_VOICES') and os.path.exists(recorded):
            shutil.copyfile(recorded, wav)
        else:
            run('espeak-ng', '-v', voice, '-s', '190' if kind == 'ad' else '165', '-w', wav, text)
        padded = wav[:-4] + '-p.wav'
        run('ffmpeg', '-y', '-i', wav, '-af', 'apad=pad_dur=%s,aresample=24000' % GAP, '-ac', '1', padded)
        d = duration(padded)
        times.append((round(t, 2), round(t + d, 2), text, kind))
        wavs.append(padded)
        t += d
    return times, wavs


def line_id(text):
    return hashlib.sha1(text.encode('utf-8')).hexdigest()[:16]


def mp3(wavs, path):
    lst = path + '.txt'
    with open(lst, 'w') as f:
        f.writelines("file '%s'\n" % w for w in wavs)
    run('ffmpeg', '-y', '-f', 'concat', '-safe', '0', '-i', lst, '-c:a', 'libmp3lame', '-b:a', '48k', '-ac', '1', path)
    os.remove(lst)


def lines(times):
    """A timed transcript: each part split into sentences, timed by length."""
    out = []
    for s, e, text, _ in times:
        sentences = re.findall(r'[^.!?]+[.!?]', text) or [text]
        total, t = sum(len(x) for x in sentences), s
        for x in sentences:
            out.append({'t': int(t), 'x': x.strip()})
            t += (e - s - GAP) * len(x) / total
    return out


def to_clean(cuts, t):
    gone = 0.0
    for s, e in cuts:
        if t >= e:
            gone += e - s
        elif t > s:
            return s - gone
    return t - gone


def write(rel, data):
    path = os.path.join(OUT, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=1)


def art(rel, title, color, w=300, h=300, sub=''):
    """A plain SVG cover: a colour, the title, and an optional line under it."""
    words, rows, row = title.split(), [], ''
    for word in words:
        if len(row + ' ' + word) > 12 and row:
            rows.append(row)
            row = word
        else:
            row = (row + ' ' + word).strip()
    rows.append(row)
    size = w // 9
    y0 = h // 2 - (len(rows) - 1) * size * 0.6
    text = ''.join('<text x="50%%" y="%d" font-size="%d">%s</text>' % (y0 + i * size * 1.2, size, html.escape(r))
                   for i, r in enumerate(rows))
    if sub:
        text += '<text x="50%%" y="%d" font-size="%d" opacity=".75">%s</text>' % (h - size, size // 2, html.escape(sub))
    svg = ('<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" viewBox="0 0 %d %d">'
           '<rect width="100%%" height="100%%" fill="%s"/><circle cx="%d" cy="%d" r="%d" fill="#fff" opacity=".08"/>'
           '<g fill="#f4efe4" font-family="Georgia, serif" text-anchor="middle" dominant-baseline="middle">%s</g></svg>'
           % (w, h, w, h, color, w * 0.8, h * 0.2, w * 0.45, text))
    path = os.path.join(OUT, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as f:
        f.write(svg)


def video(path, secs, pattern, tone):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    run('ffmpeg', '-y', '-f', 'lavfi', '-i', '%s=size=480x270:rate=12' % pattern, '-f', 'lavfi', '-i',
        'sine=frequency=%d:sample_rate=24000' % tone, '-t', str(secs), '-c:v', 'libx264', '-crf', '34', '-preset', 'slow',
        '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-b:a', '32k', '-ac', '1', '-shortest', '-movflags', '+faststart', path)


def main():
    shutil.rmtree(OUT, ignore_errors=True)
    tmp = tempfile.mkdtemp()
    try:
        build(tmp)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# News: two made-up outlets, served to the page as a server's /api/fetch would (demo.js).
NEWS = {
    'harbor-gazette': ('The Harbor Gazette', [
        ('Fog horn returns to the north jetty after a 40-year silence', 'Volunteers rebuilt the diaphone from salvaged parts. It sounds twice a minute when visibility drops under a mile.', 2),
        ('Ferry timetable shifts half an hour for the winter', 'The first crossing now leaves at 6:30. Bikes still ride free before 8.', 5),
        ('Lighthouse open house draws record crowd', 'More than 900 visitors climbed the 114 steps on Saturday, and the gift shop ran out of postcards by noon.', 9),
        ('Harbor council approves new kelp nursery', 'The nursery will sit off the breakwater and should be planted by spring.', 26),
    ]),
    'tidewater-science': ('Tidewater Science Notes', [
        ('Why sound carries farther over water on cold nights', 'A layer of warm air above cold water bends sound back toward the surface, so a fog horn can be heard for miles.', 3),
        ('Counting seabirds with a microphone', 'A cheap recorder and a classifier now tally night-flying petrels by their calls.', 14),
        ('The slow science of shipwreck timber', 'Tree rings in a hull plank can date a wreck to within a year, and say where the oak grew.', 40),
    ]),
}


def news():
    for key, (name, items) in NEWS.items():
        rows = ''.join(
            '<item><title>%s</title><link>https://example.com/%s/%d</link><description>%s</description><pubDate>%s</pubDate></item>'
            % (html.escape(t), key, i, html.escape(d), time.strftime('%a, %d %b %Y %H:%M:%S +0000', time.gmtime(NOW - hours * 3600)))
            for i, (t, d, hours) in enumerate(items))
        os.makedirs(os.path.join(OUT, 'news'), exist_ok=True)
        with open(os.path.join(OUT, 'news', key + '.xml'), 'w', encoding='utf-8') as f:
            f.write('<?xml version="1.0" encoding="UTF-8"?><rss version="2.0"><channel><title>%s</title><link>https://example.com/%s</link>%s</channel></rss>\n'
                    % (html.escape(name), key, rows))


def build(tmp):
    news()
    pod = 'files/podcasts/'
    eps = {}
    for eid, parts in (('fog-season', FOG), ('keepers-log', LOG), ('two-stroke', ENGINES), ('tidekeeper-1', BOOK)):
        times, wavs = speak(parts, tmp, eid)
        target = 'media/files/%s.mp3' % eid if eid.startswith('tidekeeper') else pod + 'audio/%s.mp3' % eid
        os.makedirs(os.path.dirname(os.path.join(OUT, target)), exist_ok=True)
        mp3(wavs, os.path.join(OUT, target))
        eps[eid] = dict(times=times, wavs=wavs, url=REL + target, secs=round(duration(os.path.join(OUT, target)), 1))

    # The ad-free copy of "Fog Season": the inserted ad and the host's sponsor read cut, the promo offered.
    fog = eps['fog-season']
    cuts = [(s, e) for s, e, _, kind in fog['times'] if kind in ('ad', 'sponsor')]
    os.makedirs(os.path.join(OUT, pod + 'adfree'), exist_ok=True)
    mp3([w for w, (_, _, _, kind) in zip(fog['wavs'], fog['times']) if kind not in ('ad', 'sponsor')],
        os.path.join(OUT, pod + 'adfree/fog-season.mp3'))
    clean_secs = round(duration(os.path.join(OUT, pod + 'adfree/fog-season.mp3')), 1)
    promo = [(round(to_clean(cuts, s), 1), round(to_clean(cuts, e - GAP), 1)) for s, e, _, kind in fog['times'] if kind == 'promo']
    kept = [x for x in fog['times'] if x[3] not in ('ad', 'sponsor')]
    clean_lines = [{'t': int(to_clean(cuts, s)), 'x': x} for s, x in
                   ((t['t'] + 0.0, t['x']) for t in lines(fog['times']))
                   if not any(a <= s < b for a, b in cuts)]
    write(pod + 'adfree/index.json', {'v': 1, 'eps': {'fog-season': {
        'at': NOW, 'f': 1, 'd': clean_secs, 'o': fog['secs'], 'by': 'model', 'x': 1,
        'cuts': [[s, e, 'ad' if kind == 'ad' else 'sponsor'] for s, e, _, kind in fog['times'] if kind in ('ad', 'sponsor')],
        'maybe': [[a, b, 'promo'] for a, b in promo], 'skip': []}}})
    chapter_at = [kept[0][0], kept[1][0], kept[3][0]]
    write(pod + 'adfree/fog-season.extras.json', {
        'transcript': {'timed': True, 'lines': clean_lines},
        'chapters': [{'t': int(to_clean(cuts, chapter_at[0])), 'n': 'Why fog gathers', 'p': ['Late-summer fog on the coast']},
                     {'t': int(to_clean(cuts, chapter_at[1])), 'n': 'How fog forms', 'p': ['Warm, wet air over cold water', 'Droplets, like breath in winter']},
                     {'t': int(to_clean(cuts, chapter_at[2])), 'n': 'Fog signals', 'p': ['Bells, sirens, then diaphones', 'Heard ten miles out']}],
        'summary': 'Why coastal fog forms at the end of summer, how keepers read it, and the signals they sounded before radar.',
        'description': 'Fog, keepers and the sound of a diaphone.'})

    shows = [
        ('demo-lighthouse', 'The Lighthouse Hour', 'Fictional Keepers', 'Science', COLORS[0],
         [('fog-season', 'Fog Season', NOW, 'Fog, keepers and the sound of a diaphone. Sponsored by Driftwood Mattresses.'),
          ('keepers-log', "The Keeper's Log", NOW - 7 * 86400, 'A page from an old keeper’s log.')]),
        ('demo-engines', 'Small Engines', 'Pull Cord Media', 'Leisure', COLORS[1],
         [('two-stroke', 'Two-Stroke Myths', NOW - 2 * 86400, 'Three myths and one truth about two-stroke motors.')]),
    ]
    index = []
    for sid, title, author, category, color, items in shows:
        art(pod + 'art/%s.svg' % sid, title, color, sub=author)
        rows = [{'id': eid, 't': t, 'd': d, 's': eps[eid]['secs'], 'u': eps[eid]['url'], 'x': x} for eid, t, d, x in items]
        write(pod + 'shows/%s.json' % sid, {'id': sid, 'title': title, 'author': author, 'desc': 'A fictional show for the demo.',
                                            'image': REL + pod + 'art/%s.svg' % sid, 'eps': rows})
        index.append({'id': sid, 'title': title, 'author': author, 'feed': 'https://example.com/%s.xml' % sid,
                      'category': category, 'image': REL + pod + 'art/%s.svg' % sid, 'art': '',
                      'newest': rows[0]['d'], 'count': len(rows), 'eps': rows})
    write(pod + 'podcasts.json', {'updated': NOW, 'shows': index})

    # Your own media: an audiobook, a movie and a show (test patterns: the point is the player, not the film).
    art('media/art/tidekeeper.svg', 'The Tidekeeper', COLORS[2], sub='A. Example')
    write('media/books.json', {'books': [{'id': 'b1', 'title': 'The Tidekeeper', 'author': 'A. Example', 'secs': eps['tidekeeper-1']['secs'],
                                          'art': REL + 'media/art/tidekeeper.svg',
                                          'parts': [{'title': 'Chapter 1', 'url': eps['tidekeeper-1']['url'], 'secs': eps['tidekeeper-1']['secs']}]}]})
    write('media/albums.json', {'albums': []})
    video(os.path.join(OUT, 'media/files/night-train.mp4'), 12, 'testsrc', 330)
    for n in (1, 2):
        video(os.path.join(OUT, 'media/files/harbor-lights-s1e%d.mp4' % n), 8, 'testsrc2', 280 + 40 * n)
    for w in WATCH:
        art('files/watch/img/w342/%s.svg' % w[0], w[2], COLORS[WATCH.index(w) % len(COLORS)], 342, 513, str(w[3]))
        shutil.copyfile(os.path.join(OUT, 'files/watch/img/w342/%s.svg' % w[0]),
                        os.path.join(os.makedirs(os.path.join(OUT, 'files/watch/img/w92'), exist_ok=True) or OUT,
                                     'files/watch/img/w92/%s.svg' % w[0]))
    write('media/video-library.json', {'items': [
        {'id': 'night-train', 'type': 'movie', 'name': 'Night Train', 'year': 1999, 'imdb': 'tt99990001', 'secs': 12,
         'overview': WATCH[0][8], 'art': REL + 'files/watch/img/w342/m1.svg', 'url': REL + 'media/files/night-train.mp4', 'added': NOW},
        {'id': 'harbor-lights', 'type': 'show', 'name': 'Harbor Lights', 'year': 2021, 'imdb': 'tt99990002', 'secs': 0,
         'overview': WATCH[1][8], 'art': REL + 'files/watch/img/w342/t1.svg', 'url': '', 'added': NOW}]})
    write('media/video-harbor-lights.json', {'episodes': [
        {'id': 'hl%d' % n, 'season': 1, 'episode': n, 'name': name, 'secs': 8, 'url': REL + 'media/files/harbor-lights-s1e%d.mp4' % n}
        for n, name in ((1, 'The New Harbor Master'), (2, 'Storm Season'))]})

    titles = []
    for tid, kind, title, year, genres, rating, services, length, overview, awards, imdb in WATCH:
        t = {'id': tid, 'kind': kind, 'title': title, 'year': year, 'genres': genres, 'imdbRating': rating,
             'imdbVotes': 1000 + 137 * len(title), 'services': services, 'overview': overview, 'poster': '/%s.svg' % tid,
             'imdb': imdb, 'popularity': 100 - len(titles)}
        t['runtime' if kind == 'movie' else 'seasons'] = length
        if awards:
            t['awards'] = awards
        if not services:
            t['elsewhere'] = ['Max', 'Rent or buy']
        titles.append(t)
    write('files/watch/watch.json', {'updated': NOW, 'images': REL + 'files/watch/img/',
                                     'services': [{'key': k, 'label': v} for k, v in SERVICES], 'titles': titles})
    total = sum(os.path.getsize(os.path.join(d, f)) for d, _, fs in os.walk(OUT) for f in fs)
    print('demo/server: %d files, %d KB' % (sum(len(fs) for _, _, fs in os.walk(OUT)), total // 1024))


if __name__ == '__main__':
    if sys.argv[1:] == ['lines']:          # what a recorded voice needs to say: {id: text}
        print(json.dumps({line_id(t): t for part in (FOG, LOG, ENGINES, BOOK) for _, t, kind in part if kind != 'ad'}, indent=1))
    else:
        main()
