"""Ad-free copies, with chapters, a summary and a transcript from the same pass.

For each episode worth doing (one the app asked for, one someone is playing, and the newest of each show):

1. Download the audio.
2. Transcribe the downloaded audio: a speech-to-text server you run that speaks OpenAI's
   /audio/transcriptions (whisper.cpp's server, faster-whisper-server/speaches, or a hosted one), or the
   built-in faster-whisper (stt.py). The audio itself is transcribed because ads inserted into the
   download aren't in a publisher's transcript, whose times then run minutes behind the audio. A
   publisher's transcript (Podcasting 2.0) is used only with no speech-to-text, when it lines up.
3. Find the ads: a language model through any OpenAI-compatible /chat/completions endpoint (llama.cpp's
   llama-server, MLX, LM Studio, vLLM, or a hosted one) reads the numbered transcript and returns the ads,
   chapters and a summary. With no model configured, the conservative rules in rules.py are used.
4. Safety: losing the show is worse than hearing an ad. An ad must be 8 s to 5 min (a break of several, up
   to 15 min), unsure ones are only offered as "maybe" (the app shows a Skip button; a break is as sure as its
   ads on average), and if the cuts would remove over a third of the episode nothing is cut.
5. Cut with ffmpeg into podcasts/adfree/<id>.mp3, and write podcasts/adfree/<id>.extras.json (chapters,
   transcript, summary in the copy's time) and the index the app reads:

   {"v": 1, "eps": {"<id>": {"at", "f": 1 if the mp3 exists, "d": its duration, "o": the original's,
                             "cuts": [[start, end, kind]] in the original, "maybe": [[s, e, kind]] in the copy,
                             "skip": [], "x": 1 if extras exist}}}

Copies stay on your server; nothing is redistributed.
"""
import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
import urllib.request

from . import addons as addons_mod, catalog, rules, stt, transcripts

MIN_AD, MAX_AD = 8.0, 300.0    # one ad
MAX_BREAK = 900.0         # several ads back to back (one 9-minute run ended a real episode)
MAX_SHARE = 0.34          # cutting more than this of an episode means something's wrong: cut nothing
SURE = 0.75               # model confidence needed to cut; below, it's only offered as "maybe"
JOIN = 3.0
OVERLAP = 6 * 60.0        # between transcript windows: longer than the longest ad (MAX_AD)
WHISPER_PIECE = 30 * 60   # seconds of audio per speech-to-text request
SENTENCE = 8.0            # speech-to-text phrases are joined into sentences up to this long
LINES_UP = 45.0           # a publisher transcript ending further than this from the audio's end doesn't line up
KEEP_COPIES = 150
MAX_TRIES = 3
RETRY = 30 * 60           # after a failure or a Later, before trying again (5 min if it's playing)
PLAYING = 20 * 60
AHEAD_DAYS = 3
LISTENED_DAYS = 60        # 'listened' shows: 2+ episodes heard (finished, or 5+ min in) this recently
DROP_DAYS = 3             # a copy goes this long after its episode was finished
MAX_AUDIO = 600 * 1024 * 1024


def log(*a):
    print('[adfree]', *a, flush=True)


class Config:
    def __init__(self, env=os.environ):
        self.llm_url = env.get('BROOKSTREAM_LLM_URL', '').rstrip('/')
        self.llm_model = env.get('BROOKSTREAM_LLM_MODEL', '')
        self.llm_key = env.get('BROOKSTREAM_LLM_KEY', '')
        # Room for models that think before answering.
        self.llm_max_tokens = int(env.get('BROOKSTREAM_LLM_MAX_TOKENS', '12000'))
        # Minutes of transcript per model request; long episodes are read in overlapping windows.
        self.llm_chunk_minutes = max(8, int(env.get('BROOKSTREAM_LLM_CHUNK_MINUTES', '20')))
        # An OpenAI-compatible speech-to-text server, or "local": the built-in faster-whisper (stt.py).
        self.whisper_url = env.get('BROOKSTREAM_WHISPER_URL', '').rstrip('/')
        self.whisper_local = self.whisper_url == 'local'
        self.whisper_model = env.get('BROOKSTREAM_WHISPER_MODEL') or 'whisper-1'
        if self.whisper_local and self.whisper_model == 'whisper-1':      # the API's name for it, not a local model
            self.whisper_model = stt.DEFAULT_MODEL
        self.whisper_key = env.get('BROOKSTREAM_WHISPER_KEY', '')
        self.ahead = int(env.get('BROOKSTREAM_ADFREE_AHEAD', '1'))      # newest episodes per show, done before they're played
        # Which shows get that: all, or only the ones you listen to (2+ episodes heard in 60 days).
        self.ahead_shows = env.get('BROOKSTREAM_ADFREE_AHEAD_SHOWS', 'all')
        # Local hours for the ahead-of-time work, e.g. "3-6" (while the model's machine is otherwise idle);
        # what's played or asked for is always done at once.
        h = re.fullmatch(r'\s*(\d{1,2})\s*-\s*(\d{1,2})\s*', env.get('BROOKSTREAM_ADFREE_HOURS', ''))
        self.hours = (int(h.group(1)), int(h.group(2))) if h else None
        self.keep = int(env.get('BROOKSTREAM_ADFREE_KEEP', str(KEEP_COPIES)))
        self.enabled = env.get('BROOKSTREAM_ADFREE', 'on') != 'off' and bool(shutil.which('ffmpeg') and shutil.which('ffprobe'))


# ---------- audio ----------

def download(url, path):
    req = urllib.request.Request(url, headers={'User-Agent': catalog.UA})
    with urllib.request.urlopen(req, timeout=60) as r, open(path, 'wb') as f:
        got = 0
        while True:
            chunk = r.read(1 << 20)
            if not chunk:
                break
            got += len(chunk)
            if got > MAX_AUDIO:
                raise IOError('episode too large')
            f.write(chunk)


def duration(path):
    out = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', path],
                         capture_output=True, text=True, timeout=120).stdout.strip()
    return float(out or 0)


def keep_ranges(cuts, total):
    keep, at = [], 0.0
    for s, e, _ in sorted(cuts):
        if s > at:
            keep.append((at, s))
        at = max(at, e)
    if at < total:
        keep.append((at, total))
    return keep


def cut(src, cuts, total, dest):
    """The audio without [cuts], as MP3."""
    keep = keep_ranges(cuts, total)
    parts = ''.join('[0:a]atrim=%.3f:%.3f,asetpts=PTS-STARTPTS[a%d];' % (s, e, i) for i, (s, e) in enumerate(keep))
    graph = parts + ''.join('[a%d]' % i for i in range(len(keep))) + 'concat=n=%d:v=0:a=1[out]' % len(keep)
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', src, '-filter_complex', graph, '-map', '[out]',
                    '-c:a', 'libmp3lame', '-b:a', '96k', dest], check=True, timeout=1800)


def to_clean(cuts, t):
    """A time in the original -> the same moment in the copy."""
    gone = 0.0
    for s, e, _ in sorted(cuts):
        if t >= e:
            gone += e - s
        elif t > s:
            return s - gone
    return t - gone


# ---------- transcripts ----------

def segment_lines(segments):
    """Speech-to-text phrases [(start, end, text)] -> transcript lines [(start, text)]: phrases joined into
    sentences of up to SENTENCE seconds, times as given (an ad then ends exactly where the next sentence starts)."""
    out = []
    for seg in segments:
        start, text = float(seg[0]), re.sub(r'^Speaker \d+:?\s+', '', str(seg[-1]).strip())     # a turbo-model habit
        if not text:
            continue
        if out and start - out[-1][0] < SENTENCE and not re.search(r'[.!?]["”]?$', out[-1][1]):
            out[-1][1] += ' ' + text
        else:
            out.append([round(start, 2), text])
    return [tuple(x) for x in out]


def publisher_lines(ep, total, fetch=catalog.fetch):
    """The publisher's timed transcript, if it keeps time with this download: one made before ads were
    inserted is minutes behind the audio by the end (and has none of those ads)."""
    if not ep.get('tr') or ep.get('tt') not in ('vtt', 'srt', 'json'):
        return None
    tr = transcripts.transcript(ep['tt'], ep['tr'], fetch)
    lines = [(ln['t'], ln['x']) for ln in tr['lines'] if ln.get('x')]
    if not lines or not total - LINES_UP <= lines[-1][0] <= total:
        return None
    return lines


def whisper_segments(cfg, path, total=None):
    """[(start, end, text)] from an OpenAI-compatible transcription server, sent in 30-minute pieces so a
    three-hour episode never has to fit in the server's memory at once."""
    total = total if total is not None else duration(path)
    if total <= WHISPER_PIECE * 1.1:
        return whisper_piece(cfg, path)
    out, folder = [], tempfile.mkdtemp(prefix='bs-whisper-')
    try:
        start = 0.0
        while start < total:
            piece = os.path.join(folder, 'piece.mp3')
            subprocess.run(['ffmpeg', '-v', 'error', '-y', '-ss', '%.3f' % start, '-t', str(WHISPER_PIECE), '-i', path,
                            '-vn', '-ac', '1', '-c:a', 'libmp3lame', '-b:a', '64k', piece], check=True, timeout=900)
            out += [(round(start + s, 2), round(start + e, 2), x) for s, e, x in whisper_piece(cfg, piece) or []]
            start += WHISPER_PIECE
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    return out or None


def transcribe(cfg, path, total, addons=None, urgent=False, ep=None):
    """[(start, end, text)] of the audio, or None with no speech-to-text: the add-ons' own way, else the
    built-in engine, else the configured server."""
    segs = addons.transcribe(ep or {}, path, total, urgent) if addons else None
    if segs is None and cfg.whisper_local:
        segs = stt.segments(path, cfg.whisper_model)
    elif segs is None and cfg.whisper_url:
        segs = whisper_segments(cfg, path, total)
    return segs


def whisper_piece(cfg, path):
    """[(start, end, text)] for one audio file (verbose_json segments)."""
    boundary = '----brookstream%d' % time.time_ns()
    with open(path, 'rb') as f:
        audio = f.read()
    def field(name, value):
        return ('--%s\r\nContent-Disposition: form-data; name="%s"\r\n\r\n%s\r\n' % (boundary, name, value)).encode()
    body = (field('model', cfg.whisper_model) + field('response_format', 'verbose_json') +
            ('--%s\r\nContent-Disposition: form-data; name="file"; filename="episode.mp3"\r\nContent-Type: audio/mpeg\r\n\r\n'
             % boundary).encode() + audio + ('\r\n--%s--\r\n' % boundary).encode())
    headers = {'Content-Type': 'multipart/form-data; boundary=' + boundary}
    if cfg.whisper_key:
        headers['Authorization'] = 'Bearer ' + cfg.whisper_key
    req = urllib.request.Request(cfg.whisper_url + '/audio/transcriptions', data=body, headers=headers)
    with urllib.request.urlopen(req, timeout=3600) as r:
        data = json.loads(r.read())
    return [(round(float(s['start']), 2), round(float(s.get('end', s['start'])), 2), s['text'].strip())
            for s in data.get('segments', []) if s.get('text', '').strip()] or None


# ---------- finding the ads ----------

PROMPT = '''You are marking a podcast transcript for an ad-free copy. Each line is "[number] mm:ss text".

Find:
- "ads": paid advertising: sponsor reads by the host, inserted commercials, and network promos for other shows.
  Give the first and last line of each one, its kind ("sponsor", "promo" or "ad"), the advertiser's name, and how
  sure you are (0 to 1). Losing part of the show is worse than leaving an ad in: when unsure, give a lower number.
  Never mark the show's own content, interviews, or the host talking about a company as part of the story.
- "chapters": 3 to 12 topic changes in the show itself (not the ads), each the line it starts on, a short title
  (under 8 words) and 2 to 4 points: short phrases (under 15 words) on what is said or claimed there.
- "summary": two or three sentences on what the episode is about.
- "description": only when the episode's feed description is given: it again with the advertising taken out
  (sponsor lists and offers, promo codes, ad-choices and privacy notices, links to anything but the show),
  the rest word for word. Empty if nothing is left.

Reply with JSON only, in exactly this shape:
{"ads": [{"first": 12, "last": 19, "kind": "sponsor", "name": "Acme", "sure": 0.9}],
 "chapters": [{"line": 0, "title": "...", "points": ["...", "..."]}], "summary": "...", "description": "..."}'''


PART = ('Part %d of %d of a %s episode (lines %d to %d). An ad can start before this part or run past it: mark the '
        'lines you can see. Chapters: only where the main topic changes in this part (usually 2 to 5), not every\n'
        'new question or aside.\n\n')
DESCRIPTION = 'The episode\'s feed description:\n%s\n\nTranscript:\n'


SUMMARY_PROMPT = '''These are summaries of consecutive parts of one podcast episode. Write two or three sentences on
what the whole episode is about. Reply with the sentences only.'''


def chat(cfg, system, user, timeout=1800):
    body = {'messages': [{'role': 'system', 'content': system}, {'role': 'user', 'content': user}],
            'temperature': 0.1, 'max_tokens': cfg.llm_max_tokens}
    if cfg.llm_model:
        body['model'] = cfg.llm_model
    headers = {'Content-Type': 'application/json'}
    if cfg.llm_key:
        headers['Authorization'] = 'Bearer ' + cfg.llm_key
    req = urllib.request.Request(cfg.llm_url + '/chat/completions', data=json.dumps(body).encode(), headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())['choices'][0]['message']['content']


def parse_reply(text):
    """The JSON object in a model's reply (thinking, code fences and chatter around it are ignored)."""
    text = re.sub(r'<think>.*?</think>', '', text or '', flags=re.S)
    start = text.find('{')
    while start >= 0:
        depth, quoted, escaped = 0, False, False
        for i in range(start, len(text)):
            c = text[i]
            if quoted:
                escaped = c == '\\' and not escaped
                if c == '"' and not escaped:
                    quoted = False
                continue
            if c == '"':
                quoted = True
            elif c == '{':
                depth += 1
            elif c == '}':
                depth -= 1
                if depth == 0:
                    try:
                        return json.loads(text[start:i + 1])
                    except ValueError:
                        break
        start = text.find('{', start + 1)
    raise ValueError('no JSON in the model reply')


def mmss(t):
    return '%d:%02d' % (t // 60, t % 60)


def windows(lines, minutes):
    """Line ranges [lo, hi) of about `minutes` each. Neighbours overlap by more than the longest ad,
    so every ad sits whole in at least one window."""
    size, step = minutes * 60.0, max(60.0, minutes * 60.0 - OVERLAP)
    if not lines or lines[-1][0] - lines[0][0] <= size:
        return [(0, len(lines))]
    out, lo = [], 0
    while True:
        t0 = lines[lo][0]
        hi = lo
        while hi < len(lines) and lines[hi][0] < t0 + size:
            hi += 1
        out.append((lo, hi))
        if hi >= len(lines):
            return out
        nxt = lo
        while nxt < len(lines) and lines[nxt][0] < t0 + step:
            nxt += 1
        lo = max(nxt, lo + 1)


def read_episode(cfg, lines, total, ask=None, description=None):
    """Reads a timed transcript [(start, text)] for its ads, chapters and summary.

    -> {"ads": [(start, end, kind, sure, name)], "chapters": [(t, title, points)], "summary", "description",
        "how", "parts", "unread"}

    [ask](system, user) -> the model's reply text; by default chat() with [cfg]. Other setups (a machine
    woken over SSH, a fallback service) pass their own, so they all read episodes the same way, and the
    benchmark in sponsor_eval measures what they run. Long episodes go to the model in overlapping windows
    (cfg.llm_chunk_minutes), so a three-hour show needs no more memory or context than a twenty-minute one.
    Each window owns the chapters from halfway into its overlap with the last to halfway into the next.
    An ad ends where the line after its last one starts. [description]: the feed's, to clean of ads
    (sent with the first window only)."""
    if ask is None:
        if not cfg.llm_url:
            ads = [(s, e, 'sponsor', 1.0, '') for s, e in rules.suggest([list(x) for x in lines], total)]
            return {'ads': ads, 'chapters': [], 'summary': '', 'description': None, 'how': 'rules', 'parts': 1, 'unread': 0}
        ask = lambda system, user: chat(cfg, system, user)    # noqa: E731
    parts = windows(lines, cfg.llm_chunk_minutes)
    ads, chapters, summaries, cleaned, failed = [], [], [], None, 0
    for n, (lo, hi) in enumerate(parts):
        numbered = '\n'.join('[%d] %s %s' % (i, mmss(lines[i][0]), lines[i][1]) for i in range(lo, hi))
        if n == 0 and description:
            numbered = DESCRIPTION % description + numbered
        if len(parts) > 1:
            numbered = PART % (n + 1, len(parts), mmss(total), lo, hi - 1) + numbered
        reply = None
        for attempt in (1, 2):
            try:
                reply = parse_reply(ask(PROMPT, numbered))
                break
            except ValueError:
                if len(parts) == 1 and attempt == 2:
                    raise
        if reply is None:
            # One unreadable window leaves that stretch's ads in, which is the safe direction.
            failed += 1
            log('no usable reply for part %d of %d' % (n + 1, len(parts)))
            continue

        def at(i, end=False):
            i = max(lo, min(int(i), hi - 1))
            if end:
                return lines[i + 1][0] if i + 1 < len(lines) else total
            return lines[i][0]
        for a in reply.get('ads', []) or []:
            try:
                first, last = int(a['first']), int(a['last'])
                if last < first:
                    continue
                ads.append((at(first), at(last, end=True), str(a.get('kind') or 'ad')[:20], float(a.get('sure', 0.5)),
                            str(a.get('name') or '')[:60]))
            except (KeyError, TypeError, ValueError):
                continue
        own_lo = -1 if n == 0 else lines[lo][0] + OVERLAP / 2
        own_hi = float('inf') if n == len(parts) - 1 else lines[parts[n + 1][0]][0] + OVERLAP / 2
        for c in reply.get('chapters', []) or []:
            try:
                t = at(c['line'])
                title = str(c.get('title') or '').strip()[:120]
                points = [str(x).strip()[:160] for x in (c.get('points') or []) if str(x).strip()][:4]
            except (KeyError, TypeError, ValueError, AttributeError):
                continue
            # A later window's first line is only where the transcript was cut, not a topic change.
            if title and own_lo <= t < own_hi and not (n and t == lines[lo][0]):
                chapters.append((t, title, points))
        if reply.get('summary'):
            summaries.append(str(reply['summary']))
        if n == 0 and description and isinstance(reply.get('description'), str):
            cleaned = reply['description'].strip()
    if failed == len(parts):
        raise ValueError('no usable reply for any part of the episode')
    kept = []
    for t, title, points in sorted(chapters, key=lambda c: c[0]):
        # Neighbouring windows can still name the same topic twice, a few lines apart.
        if not (len(parts) > 1 and kept and t - kept[-1][0] < 60):
            kept.append((t, title, points))
    summary = summaries[0] if summaries else ''
    if len(summaries) > 1:
        try:
            summary = re.sub(r'<think>.*?</think>', '', ask(SUMMARY_PROMPT, '\n\n'.join(summaries)) or '', flags=re.S).strip() or summary
        except Exception as e:  # noqa: BLE001 - the first part's summary will do
            log('summary failed', e)
    return {'ads': ads, 'chapters': kept, 'summary': summary[:1200], 'description': cleaned,
            'how': 'model' if not failed else 'model, %d of %d parts unread' % (failed, len(parts)),
            'parts': len(parts), 'unread': failed}


def find_ads(cfg, lines, total, ask=None):
    """-> (ads [(start, end, kind, sure)], chapters [(t, title)], summary, how): read_episode, shorter."""
    r = read_episode(cfg, lines, total, ask)
    return [a[:4] for a in r['ads']], [c[:2] for c in r['chapters']], r['summary'], r['how']


def plan(ads, total):
    """Model or rule ranges -> (cuts in the original, maybes in the original), after the safety rules.

    Ads back to back are one break, as sure as its ads are on average (by length): one unsure spot in a
    sure break (a charity appeal between sponsors) doesn't leave the whole break in, and one sure line
    doesn't carry a long unsure stretch. A single ad over MAX_AD isn't believed; a break may be longer."""
    ranges = sorted((max(0.0, a[0]), min(total, a[1]), a[2], a[3]) for a in ads if 0 < a[1] - a[0] <= MAX_AD)
    merged = []                       # [start, end, kind, sure * seconds, seconds]
    for s, e, k, p in ranges:
        if merged and s - merged[-1][1] <= JOIN:
            m = merged[-1]
            new = max(0.0, e - max(s, m[1]))          # overlapping ads count once
            m[1], m[3], m[4] = max(m[1], e), m[3] + p * new, m[4] + new
        else:
            merged.append([s, e, k, p * (e - s), e - s])
    merged = [(s, e, k, ps / n if n else 0.0) for s, e, k, ps, n in merged]
    ok = [r for r in merged if MIN_AD <= r[1] - r[0] <= MAX_BREAK]
    cuts = [(s, e, k) for s, e, k, p in ok if p >= SURE]
    maybe = [(s, e, k) for s, e, k, p in ok if p < SURE]
    if sum(e - s for s, e, _ in cuts) > MAX_SHARE * total:
        return [], cuts + maybe
    return cuts, maybe


# ---------- the worker ----------

class AdFree:
    def __init__(self, server, cfg=None, fetch=catalog.fetch, addons=None):
        self.server = server
        self.cfg = cfg or Config()
        self.fetch = fetch
        self.addons = addons or addons_mod.Addons()
        self.folder = os.path.join(server.public, 'podcasts', 'adfree')
        self.state_path = os.path.join(server.data, 'adfree-state.json')
        self.log_path = os.path.join(server.data, 'adfree-log.jsonl')        # one line per episode: what it took
        self.words = os.path.join(server.data, 'cache', 'adfree-words')      # transcripts kept until the episode is done
        self.lock = threading.Lock()
        os.makedirs(self.folder, exist_ok=True)

    def _read(self, path, default):
        try:
            with open(path, encoding='utf-8') as f:
                return json.load(f)
        except (OSError, ValueError):
            return default

    def index(self):
        return self._read(os.path.join(self.folder, 'index.json'), {'v': 1, 'eps': {}})

    def _episodes(self):
        """Episode id -> (show id, episode), from the published show files."""
        out = {}
        folder = os.path.join(self.server.public, 'podcasts', 'shows')
        for name in os.listdir(folder) if os.path.isdir(folder) else []:
            show = self._read(os.path.join(folder, name), {})
            for ep in show.get('eps', []):
                if ep.get('u') and not ep.get('yt'):
                    out[ep['id']] = (show.get('id', name[:-5]), ep)
        return out

    def record(self, key):
        """A record the apps write: the add-ons' copy if they keep it elsewhere, else the server's."""
        rec = self.addons.record(key)
        return rec if rec is not None else (self.server.store.read(key) or {})

    def playing(self, now=None):
        """Episode ids being played now, most recent first."""
        now = now or time.time()
        prog = self.record('progress').get('data', {}).get('progress', {})
        return [k for k, p in sorted(prog.items(), key=lambda kv: -kv[1][3]) if len(p) > 3 and now - p[3] < PLAYING and not p[2]]

    def listened(self, prog, now):
        """Show ids with 2+ episodes heard (finished, or 5+ minutes in) in the last LISTENED_DAYS."""
        heard = {}
        for eid, p in prog.items():
            if len(p) > 4 and now - p[3] < LISTENED_DAYS * 86400 and (p[2] or p[0] > 300):
                heard.setdefault(p[4], set()).add(eid)
        return {sid for sid, eps in heard.items() if len(eps) >= 2}

    def ahead_now(self, now):
        if not self.cfg.hours:
            return True
        start, end = self.cfg.hours
        h = time.localtime(now).tm_hour
        return start <= h < end if start <= end else (h >= start or h < end)

    def queue(self, now=None):
        """Episode ids to do, most wanted first: being played, asked for, then the newest of each show
        (of the shows you listen to, with ahead_shows=listened; in the set hours, if any)."""
        now = now or time.time()
        eps = self._episodes()
        done = self.index().get('eps', {})
        state = self._read(self.state_path, {})
        prog = self.record('progress').get('data', {}).get('progress', {})
        playing = self.playing(now)
        wanted = list(playing)
        req = self.record('adfree-requests').get('data', {}).get('requests', {})
        wanted += [k for k, at in sorted(req.items(), key=lambda kv: -kv[1]) if now - at < 2 * 86400]
        if self.cfg.ahead > 0 and self.ahead_now(now):
            shows = self.listened(prog, now) if self.cfg.ahead_shows == 'listened' else None
            by_show = {}
            for eid, (sid, ep) in eps.items():
                if shows is None or sid in shows:
                    by_show.setdefault(sid, []).append(ep)
            for sid, lst in by_show.items():
                lst.sort(key=lambda e: -e.get('d', 0))
                wanted += [e['id'] for e in lst[:self.cfg.ahead] if now - e.get('d', 0) < AHEAD_DAYS * 86400
                           and not (prog.get(e['id']) or [0, 0, 0])[2]]
        seen, out = set(), []
        for k in wanted:
            st = state.get(k, {})
            if k in seen or k in done or k not in eps or st.get('tries', 0) >= MAX_TRIES or st.get('dropped') \
                    or now - st.get('failed_at', 0) < (300 if k in playing else RETRY):
                continue
            seen.add(k)
            out.append(k)
        return out

    def can_transcribe(self):
        return bool(self.cfg.whisper_url) or type(self.addons).transcribe is not addons_mod.Addons.transcribe

    def process(self, eid, urgent=False):
        """Makes one episode's copy (or notes that it has no ads to cut). Returns the index entry.
        urgent: someone is playing it (the add-ons may reach a faster model)."""
        sid, ep = self._episodes()[eid]
        self._note(eid, tries=1)
        rec = {'ep': eid, 'show': sid, 'title': ep.get('t', ''), 'urgent': urgent, 'secs': {}}
        started = last = time.time()

        def stage(name):
            nonlocal last
            rec['secs'][name] = round(time.time() - last, 1)
            last = time.time()
        try:
            entry = self._process(eid, sid, ep, urgent, stage, rec)
            rec['outcome'] = 'none' if entry.get('none') else 'done'
            return entry
        except addons_mod.Later as e:
            self._note(eid, tries=-1, failed_at=int(time.time()))
            rec.update(outcome='later', error=str(e)[:300])
            log(eid, 'later:', e)
            return None
        except Exception as e:
            self._note(eid, failed_at=int(time.time()))
            rec.update(outcome='failed', error=str(e)[:300])
            raise
        finally:
            rec.update(at=int(time.time()), wall_s=round(time.time() - started, 1))
            with open(self.log_path, 'a', encoding='utf-8') as f:
                f.write(json.dumps(rec, ensure_ascii=False) + '\n')

    def _note(self, eid, tries=0, **kv):
        with self.lock:
            state = self._read(self.state_path, {})
            st = state.setdefault(eid, {'tries': 0})
            st['tries'] = st.get('tries', 0) + tries
            st.update(kv)
            catalog.write_json(self.state_path, state)

    def _transcript(self, eid, src, total, urgent):
        """Speech-to-text of the download, kept until the episode is done (a model failing doesn't mean
        transcribing again)."""
        path = os.path.join(self.words, eid + '.json')
        cached = self._read(path, {})
        if cached.get('segments') and abs(cached.get('total', 0) - total) < 1:
            return cached['segments']
        segs = transcribe(self.cfg, src, total, self.addons, urgent, self._ep) or []
        if segs:
            os.makedirs(self.words, exist_ok=True)
            catalog.write_json(path, {'total': total, 'segments': [list(x) for x in segs]})
        return segs

    def _process(self, eid, sid, ep, urgent, stage, rec):
        self._ep = dict(ep, id=eid, show=sid)
        lines = None
        if not self.can_transcribe() and not (ep.get('tr') and ep.get('tt') in ('vtt', 'srt', 'json')):
            # Nothing to read the ads from: noted, so it isn't tried again (the app plays the original).
            return self._save(eid, {'at': int(time.time()), 'f': 0, 'd': ep.get('s', 0), 'o': ep.get('s', 0),
                                    'cuts': [], 'maybe': [], 'skip': [], 'none': 'no transcript'})
        # Beside the copies, so the finished one is renamed into place (a /tmp on another disk can't be).
        os.makedirs(self.folder, exist_ok=True)
        work = tempfile.mkdtemp(prefix='.work-', dir=self.folder)
        try:
            src = os.path.join(work, 'original')
            download(ep['u'], src)
            total = duration(src)
            stage('download')
            if self.can_transcribe():
                lines = segment_lines(self._transcript(eid, src, total, urgent))
            else:
                try:
                    lines = publisher_lines(ep, total, self.fetch)
                except Exception as e:     # noqa: BLE001
                    log('publisher transcript failed for', eid, e)
            if not lines:
                return self._save(eid, {'at': int(time.time()), 'f': 0, 'd': total, 'o': total, 'cuts': [], 'maybe': [], 'skip': [],
                                        'none': 'no transcript'})
            lines = [(float(t), x) for t, x in lines if 0 <= t < total]
            stage('transcribe')
            found = read_episode(self.cfg, lines, total, ask=self.addons.ask(dict(ep, id=eid, show=sid), urgent), description=ep.get('x'))
            stage('read')
            ads, chapters, summary, how = found['ads'], found['chapters'], found['summary'], found['how']
            cuts, maybe = plan(ads, total)
            clean_total = total - sum(e - s for s, e, _ in cuts)
            entry = {'at': int(time.time()), 'd': round(clean_total, 1), 'o': round(total, 1),
                     'cuts': [[round(s, 1), round(e, 1), k] for s, e, k in cuts],
                     'maybe': [[round(to_clean(cuts, s), 1), round(to_clean(cuts, e), 1), k] for s, e, k in maybe],
                     'skip': [], 'by': how}
            if cuts:
                cut(src, cuts, total, os.path.join(work, 'clean.mp3'))
                os.replace(os.path.join(work, 'clean.mp3'), os.path.join(self.folder, eid + '.mp3'))
                entry['f'] = 1
                entry['d'] = round(duration(os.path.join(self.folder, eid + '.mp3')), 1)
            else:
                entry['f'] = 0
            extras = {'transcript': {'timed': True, 'lines': [{'t': int(to_clean(cuts, t)), 'x': x} for t, x in lines
                                                                if not any(s <= t < e for s, e, _ in cuts)]}}
            if len(chapters) > 1:
                extras['chapters'] = [dict({'t': int(to_clean(cuts, t)), 'n': n}, **({'p': p} if p else {}))
                                      for t, n, p in chapters if n]
            if summary:
                extras['summary'] = summary
            if found['description'] is not None:
                extras['description'] = found['description'][:2000]
            catalog.write_json(os.path.join(self.folder, eid + '.extras.json'), extras)
            entry['x'] = 1
            stage('cut')
            log('%s: %d cut (%.0f s), %d maybe, by %s' % (eid, len(cuts), total - clean_total, len(maybe), how))
            rec.update(dur_s=round(total), cut_s=round(total - clean_total), cuts=len(cuts), maybe=len(maybe), by=how,
                       parts=found['parts'], chapters=len(chapters))
            self._save(eid, entry)
            try:
                os.remove(os.path.join(self.words, eid + '.json'))
            except FileNotFoundError:
                pass
            self.addons.found(dict(ep, show=sid), entry, extras, found)
            return entry
        finally:
            shutil.rmtree(work, ignore_errors=True)

    def _save(self, eid, entry):
        with self.lock:
            idx = self.index()
            idx.setdefault('eps', {})[eid] = entry
            # The newest copies stay; older ones (and their files) go.
            keep = sorted(idx['eps'].items(), key=lambda kv: -kv[1].get('at', 0))[:self.cfg.keep]
            gone = set(idx['eps']) - {k for k, _ in keep}
            idx['eps'] = dict(keep)
            idx['v'] = 1
            catalog.write_json(os.path.join(self.folder, 'index.json'), idx)
            for k in gone:
                for suffix in ('.mp3', '.extras.json'):
                    try:
                        os.remove(os.path.join(self.folder, k + suffix))
                    except FileNotFoundError:
                        pass
        return entry

    def tidy(self, now=None):
        """Copies of episodes finished over DROP_DAYS ago go (and aren't made again), and work folders a
        crash left behind."""
        now = now or time.time()
        for name in os.listdir(self.folder) if os.path.isdir(self.folder) else []:
            path = os.path.join(self.folder, name)
            if name.startswith('.work-') and now - os.path.getmtime(path) > 6 * 3600:
                shutil.rmtree(path, ignore_errors=True)
        prog = self.record('progress').get('data', {}).get('progress', {})
        gone = [k for k in self.index().get('eps', {}) if len(prog.get(k) or []) > 3 and prog[k][2] and now - prog[k][3] > DROP_DAYS * 86400]
        if not gone:
            return []
        with self.lock:
            idx = self.index()
            state = self._read(self.state_path, {})
            for k in gone:
                idx['eps'].pop(k, None)
                state.setdefault(k, {})['dropped'] = 1
                for suffix in ('.mp3', '.extras.json'):
                    try:
                        os.remove(os.path.join(self.folder, k + suffix))
                    except FileNotFoundError:
                        pass
            catalog.write_json(os.path.join(self.folder, 'index.json'), idx)
            catalog.write_json(self.state_path, state)
        return gone

    def loop(self):
        if not self.cfg.enabled:
            log('off (set BROOKSTREAM_ADFREE=on and install ffmpeg to turn it on)')
            return
        log('on: transcripts from %s, ads found by %s' % (
            'speech-to-text (%s)' % (self.cfg.whisper_url or 'add-ons') if self.can_transcribe() else 'the publisher, when it lines up',
            'a model (add-ons)' if type(self.addons).ask is not addons_mod.Addons.ask else self.cfg.llm_url or 'the built-in rules'))
        last_tidy = 0
        while True:
            try:
                if time.time() - last_tidy > 3600:
                    self.tidy()
                    last_tidy = time.time()
                q = self.queue()
                if q:
                    if self.process(q[0], urgent=q[0] in self.playing()) is not None:
                        continue
            except Exception as e:     # noqa: BLE001 - next episode
                log('failed:', e)
            time.sleep(60)
