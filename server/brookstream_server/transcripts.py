"""Publishers' chapters and transcripts (Podcasting 2.0): JSON chapters; VTT, SRT, JSON or plain-text transcripts.
Line times are seconds to the hundredth, so ads are cut where their lines start."""
import json
import re

from .catalog import fetch, text


def json_chapters(url, fetch=fetch):
    data = json.loads(fetch(url))
    return [{'t': int(c.get('startTime', 0)), 'n': text(c.get('title', ''))}
            for c in data.get('chapters', []) if c.get('toc', True) is not False]


def stamp(v):
    """'01:02:03.500', '02:03,500' or '3.5' -> seconds."""
    v = v.strip().replace(',', '.')
    total = 0.0
    for p in v.split(':'):
        total = total * 60 + float(p)
    return round(total, 2)


def transcript(kind, url, fetch=fetch):
    raw = fetch(url).decode('utf-8', 'replace')
    lines = []
    if kind in ('vtt', 'srt'):
        for block in re.split(r'\n\s*\n', raw.replace('\r', '')):
            m = re.search(r'([\d:.,]+)\s*-->', block)
            if not m:
                continue
            body = block[m.end():].split('\n', 1)
            body = body[1] if len(body) > 1 else ''
            who = re.search(r'<v\s+([^>]+)>', body)
            words = text(body)
            # "Speaker 1: ..." written into the text, as iHeart's are
            said = re.match(r'^([A-Z][\w .\'-]{0,40}):\s+(.*)$', words)
            if said and not who:
                who, words = said, said.group(2)
            if words:
                lines.append({'t': stamp(m.group(1)), 's': who.group(1).strip() if who else '', 'x': words})
    elif kind == 'json':
        for seg in json.loads(raw).get('segments', []):
            words = text(seg.get('body', ''))
            if words:
                lines.append({'t': round(float(seg.get('startTime', 0)), 2), 's': seg.get('speaker') or '', 'x': words})
    else:
        for para in re.split(r'\n\s*\n|</p>|<br\s*/?>\s*<br\s*/?>', raw):
            words = text(para)
            if words:
                lines.append({'t': 0, 'x': words})
        return {'timed': False, 'lines': lines}
    # Subtitle cues are a few words each; join them into sentences of up to ~25 s.
    merged = []
    for ln in lines:
        last = merged[-1] if merged else None
        if last and last['s'] == ln['s'] and ln['t'] - last['t'] < 25 and not re.search(r'[.!?]["”]?$', last['x']):
            last['x'] += ' ' + ln['x']
        else:
            merged.append(dict(ln))
    # The speaker only where it changes ('s'); none at all if there's only one.
    prev = None
    for ln in merged:
        if not ln['s'] or ln['s'] == prev:
            del ln['s']
        else:
            prev = ln['s']
    return {'timed': True, 'lines': merged}
