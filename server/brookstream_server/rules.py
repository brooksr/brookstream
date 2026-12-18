"""The conservative sponsor rules, the same as detector.js (the browser player's): a suggestion needs a sponsor
cue, an offer and a return to the show within three minutes, with nothing editorial about it. Used when no
model is configured, and as the benchmark's CI baseline."""
import re

CUE = re.compile(r"\b(?:thanks to our sponsor|brought to you by|a word from our sponsor|sponsored by)\b", re.I)
OFFER = re.compile(r"\b(?:(?:use|enter) (?:the |promo )?code|free trial|at checkout|off your first|free shipping)\b", re.I)
END = re.compile(r"^(?:back (?:to|at)|now (?:listen|back)|let.s (?:return|get back)|welcome back)\b", re.I)
EDITORIAL = re.compile(r"\b(?:fictional|parody|quote|quoting|mock ad|made up|not sponsored|no such company|old commercial|"
                       r"example|spoof|ad copy|imitation|satire|used to be sponsored)\b", re.I)


def suggest(lines, duration):
    """[[start_seconds, text], ...] -> [[start, end], ...] of likely sponsor reads."""
    prev = -1
    for row in lines:
        if not (isinstance(row, (list, tuple)) and len(row) >= 2 and isinstance(row[0], (int, float))
                and prev < row[0] < duration and isinstance(row[1], str)):
            raise ValueError('Check transcript timestamps and media duration.')
        prev = row[0]
    out = []
    for i, (t0, text) in enumerate(lines):
        if not CUE.search(text):
            continue
        for j in range(i + 1, len(lines)):
            if lines[j][0] - t0 > 180 or CUE.search(lines[j][1]):
                break
            if not END.search(lines[j][1].strip()):
                continue
            context = ' '.join(r[1] for r in lines[max(0, i - 2):j + 1])
            if (not EDITORIAL.search(context) and any(OFFER.search(r[1]) for r in lines[i:j])
                    and lines[j][0] - t0 >= 8):
                out.append([t0, lines[j][0]])
            break
    return out
