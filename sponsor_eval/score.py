"""Compare the union of proposed skips with labeled audio. Python standard library only."""
import argparse
import json
import math
from pathlib import Path


def covered(intervals, duration):
    """Yield disjoint half-open ranges, merging adjacent and overlapping proposals."""
    if not isinstance(intervals, list):
        raise ValueError('expected an array of intervals')
    pairs = []
    for interval in intervals:
        if not isinstance(interval, list) or len(interval) != 2:
            raise ValueError('each interval needs [start, end]')
        a, b = interval
        if any(type(t) not in (int, float) or not math.isfinite(t) for t in interval) or not 0 <= a < b <= duration:
            raise ValueError('invalid or out-of-bounds interval')
        pairs.append((a, b))
    result = []
    for a,b in sorted(pairs):
        if result and a <= result[-1][1]:
            result[-1] = (result[-1][0], max(result[-1][1], b))
        else:
            result.append((a,b))
    return result


def score(cases, predictions):
    ids = {case['id'] for case in cases}
    if len(ids) != len(cases) or not isinstance(predictions, dict) or set(predictions) != ids:
        raise ValueError('supply exactly one answer per case, including empty predictions')
    totals = {'ad_found_s':0, 'ad_missed_s':0, 'content_lost_s':0}
    details = {}
    for case in cases:
        key, duration = case['id'], case['duration']
        truth = covered(case['expected'], duration)
        proposed = covered(predictions[key], duration)
        hit = sum(max(0, min(b,d)-max(a,c)) for a,b in truth for c,d in proposed)
        details[key] = {'ad_found_s':hit, 'ad_missed_s':sum(b-a for a,b in truth)-hit,
                        'content_lost_s':sum(b-a for a,b in proposed)-hit}
        for metric in totals:
            totals[metric] += details[key][metric]
    hit = totals['ad_found_s']
    skipped = hit + totals['content_lost_s']
    ads = hit + totals['ad_missed_s']
    return {'totals':totals, 'precision':hit/skipped if skipped else None,
            'recall':hit/ads if ads else None, 'cases':details}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('predictions', type=Path, nargs='?', help='JSON object mapping case IDs to skip ranges')
    parser.add_argument('--cases', type=Path, default=Path(__file__).with_name('cases.json'))
    parser.add_argument('--inputs', action='store_true', help='print unlabeled inputs for a detector')
    args = parser.parse_args()
    fixtures = json.loads(args.cases.read_text(encoding='utf-8'))
    if args.inputs:
        result = [{k:case[k] for k in ('id','duration','lines')} for case in fixtures]
    elif args.predictions:
        result = score(fixtures, json.loads(args.predictions.read_text(encoding='utf-8')))
    else:
        parser.error('provide a predictions file or --inputs')
    print(json.dumps(result, indent=2))
