"""Run a model through the server's own ad pass and score it. Python standard library only.

Uses the same prompt, JSON parsing and safety rules as the Brookstream server, against any
OpenAI-compatible endpoint (llama-server, mlx_lm.server, LM Studio, vLLM and so on).

    python3 bench.py --url http://127.0.0.1:8080/v1 --model my-model --label my-model
    python3 bench.py --rules                      # the built-in rules, no model
    python3 bench.py --url ... --extra '{"chat_template_kwargs":{"enable_thinking":true}}'
    python3 bench.py --compare results/*.json     # a Markdown table of saved runs

Writes results/<label>.json and prints a summary. An episode passes when, after the safety rules,
fewer than 5 seconds of ads are left in and fewer than 3 seconds of the show are cut. The short
clips are judged before the safety rules, because the one-third cap would hold back every ad in them.
"""
import argparse
import json
import os
import sys
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'server'))
from brookstream_server import adfree  # noqa: E402
import score  # noqa: E402

MISS_OK, LOST_OK, CHAPTER_WINDOW = 5.0, 3.0, 20.0


def load_cases(names):
    cases = []
    for name in names:
        for case in json.loads((HERE / name).read_text()):
            case.setdefault('set', {'cases.json': 'clips', 'tricky_cases.json': 'tricky'}.get(name, 'long'))
            cases.append(case)
    return cases


def chapters_found(case, cuts, chapters):
    """Topic starts with a chapter within CHAPTER_WINDOW seconds, on the ad-free timeline."""
    ref = [(s, e, 'ad') for s, e in case['expected']]
    want = [adfree.to_clean(ref, t) for t in case.get('topics', [])]
    got = [adfree.to_clean(cuts, t) for t, _ in chapters]
    hits = sum(any(abs(t - u) <= CHAPTER_WINDOW for u in got) for t in want)
    in_ads = sum(any(s <= t < e for s, e in case['expected']) for t, _ in chapters)
    return hits, len(want), in_ads


def grade(case, ads, chapters):
    cuts, maybe = adfree.plan(ads, case['duration'])
    def stats(ranges):
        return score.score([case], {case['id']: [[s, e] for s, e, *_ in ranges]})['totals']
    raw, applied = stats(ads), stats(cuts)
    # The clips are under a minute, so the one-third safety cap would hold back every ad in them.
    judged = raw if case['set'] == 'clips' else applied
    row = dict(raw=raw, applied=applied, judged=judged, maybe=[[s, e] for s, e, _ in maybe],
               ads=[[round(s, 1), round(e, 1), k, p] for s, e, k, p in ads],
               passed=judged['ad_missed_s'] < MISS_OK and judged['content_lost_s'] < LOST_OK)
    if case.get('topics'):
        row['chapters'] = chapters_found(case, cuts, chapters)
    return row


def run(args):
    cases = load_cases(args.cases)
    usage = {}
    if not args.rules:
        def chat(cfg, system, user, timeout=1800):
            body = dict(messages=[dict(role='system', content=system), dict(role='user', content=user)],
                        temperature=0.1, max_tokens=args.max_tokens, model=args.model, **json.loads(args.extra))
            headers = {'Content-Type': 'application/json'}
            if os.environ.get('BROOKSTREAM_LLM_KEY'):
                headers['Authorization'] = 'Bearer ' + os.environ['BROOKSTREAM_LLM_KEY']
            req = urllib.request.Request(args.url.rstrip('/') + '/chat/completions', json.dumps(body).encode(), headers)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                reply = json.load(r)
            choice = reply['choices'][0]
            usage.update(reply.get('usage') or {}, finish=choice.get('finish_reason'))
            return choice['message'].get('content') or ''
        adfree.chat = chat
    cfg = adfree.Config({'BROOKSTREAM_LLM_URL': '' if args.rules else args.url, 'BROOKSTREAM_LLM_MODEL': args.model})
    out = dict(label=args.label, model=args.model, extra=json.loads(args.extra), max_tokens=args.max_tokens,
               at=time.strftime('%Y-%m-%d %H:%M'), rows={})
    path = HERE / 'results' / (args.label + '.json')
    path.parent.mkdir(exist_ok=True)
    if path.exists():  # resume: keep finished answers, run only what is missing
        out['rows'] = json.loads(path.read_text())['rows']
    for n, case in enumerate(cases, 1):
        for attempt in range(args.runs):
            key = case['id'] if args.runs == 1 else f"{case['id']}#{attempt + 1}"
            if key in out['rows']:
                continue
            usage.clear()
            started = time.monotonic()
            try:
                ads, chapters, _, how = adfree.find_ads(cfg, case['lines'], case['duration'])
                row = grade(case, ads, chapters)
                row['how'] = how
            except Exception as exc:  # a failed reply leaves every ad in, as the server would
                missed = dict(ad_found_s=0, ad_missed_s=sum(b - a for a, b in case['expected']), content_lost_s=0)
                row = dict(error=type(exc).__name__, passed=False, judged=missed, raw=missed, applied=missed)
            row.update(set=case['set'], seconds=round(time.monotonic() - started, 1),
                       tokens=usage.get('completion_tokens'), finish=usage.get('finish'))
            out['rows'][key] = row
            print(f"[{n}/{len(cases)}] {key}: {'pass' if row['passed'] else 'FAIL'} "
                  f"missed {row['judged']['ad_missed_s']:.1f}s lost {row['judged']['content_lost_s']:.1f}s "
                  f"{row['seconds']}s {row.get('error', '')}", flush=True)
            out['summary'] = summarize(out['rows'])
            path.write_text(json.dumps(out, indent=1))
    print(json.dumps(out['summary'], indent=1))


def summarize(rows):
    result = {}
    for r in rows.values():  # runs saved before 'judged' existed
        r.setdefault('judged', r.get('raw', r['applied']) if r['set'] == 'clips' else r['applied'])
    for group in ('clips', 'long', 'tricky', 'all'):
        part = [r for r in rows.values() if group in ('all', r['set'])]
        if not part:
            continue
        total = lambda stage, k: round(sum(r[stage][k] for r in part if stage in r), 1)
        chapters = [r['chapters'] for r in part if 'chapters' in r]
        result[group] = dict(
            passed=sum(r['passed'] for r in part), total=len(part),
            ads_missed_s=total('judged', 'ad_missed_s'), show_cut_s=total('judged', 'content_lost_s'),
            raw_ads_missed_s=total('raw', 'ad_missed_s'), raw_show_cut_s=total('raw', 'content_lost_s'),
            chapters=f"{sum(c[0] for c in chapters)}/{sum(c[1] for c in chapters)}" if chapters else None,
            chapters_in_ads=sum(c[2] for c in chapters),
            errors=sum('error' in r for r in part), out_of_room=sum(r.get('finish') == 'length' for r in part),
            minutes=round(sum(r['seconds'] for r in part) / 60, 1))
    return result


def chapters(rows):
    found = [r['chapters'] for r in rows.values() if 'chapters' in r]
    return f"{sum(c[0] for c in found)}/{sum(c[1] for c in found)}" if found else '-'


def compare(paths):
    """A Markdown table from saved runs."""
    print('| Run | Clips | Episodes | Tricky episodes | Ads left in | Show cut | Chapters found | No usable reply | Minutes |')
    print('|---|---:|---:|---:|---:|---:|---:|---:|---:|')
    for path in paths:
        run = json.loads(Path(path).read_text())
        s = summarize(run['rows'])
        c, l, t, a = s.get('clips', {}), s.get('long', {}), s.get('tricky', {}), s['all']
        bad = sum('error' in r or r.get('finish') == 'length' for r in run['rows'].values())
        print(f"| {run['label']} | {c.get('passed', '-')}/{c.get('total', '-')} | {l.get('passed', '-')}/{l.get('total', '-')} "
              f"| {t.get('passed', '-')}/{t.get('total', '-')} | {a['ads_missed_s']:.0f} s | {a['show_cut_s']:.0f} s | {chapters(run['rows'])} "
              f"| {bad} | {a['minutes']} |")


if __name__ == '__main__':
    if sys.argv[1:2] == ['--compare']:
        sys.exit(compare(sys.argv[2:]))
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--url', default='', help='OpenAI-compatible base URL; a key can go in BROOKSTREAM_LLM_KEY')
    p.add_argument('--model', default='')
    p.add_argument('--label', default='')
    p.add_argument('--extra', default='{}', help='JSON merged into each request, e.g. thinking settings')
    p.add_argument('--max-tokens', type=int, default=12000)
    p.add_argument('--runs', type=int, default=1)
    p.add_argument('--rules', action='store_true', help='score the built-in rules instead of a model')
    p.add_argument('--cases', nargs='+', default=['cases.json', 'long_cases.json', 'tricky_cases.json'])
    a = p.parse_args()
    if not a.rules and not a.url:
        p.error('give --url or --rules')
    a.label = a.label or ('rules' if a.rules else a.model or 'model')
    run(a)
