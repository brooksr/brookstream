import json
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / 'server'))
import bench  # noqa: E402
import build_long  # noqa: E402
import score  # noqa: E402


class LongCasesTest(unittest.TestCase):
    def setUp(self):
        self.long = json.loads((HERE / 'long_cases.json').read_text())
        self.cases = self.long + json.loads((HERE / 'tricky_cases.json').read_text())

    def test_files_match_builder(self):
        built = build_long.build() + build_long.build_tricky()
        self.assertEqual(self.cases, json.loads(json.dumps(built)))

    def test_labels_sit_on_line_boundaries(self):
        for case in self.cases:
            stamps = {t for t, _ in case['lines']} | {case['duration']}
            times = [t for t, _ in case['lines']]
            self.assertEqual(times, sorted(set(times)), case['id'])
            for a, b in case['expected']:
                self.assertIn(a, stamps)
                self.assertIn(b, stamps)
            # Every labeled episode stays under the server's one-third cap, so a perfect answer is applied.
            self.assertLess(sum(b - a for a, b in case['expected']), case['duration'] / 3, case['id'])
            score.covered(case['expected'], case['duration'])

    def test_perfect_answer_passes_and_rules_baseline_runs(self):
        for case in self.cases:
            case['set'] = 'long'
            ads = [(a, b, 'sponsor', 1.0) for a, b in case['expected']]
            row = bench.grade(case, ads, [(t, 'x') for t in case['topics']])
            self.assertTrue(row['passed'], case['id'])
            self.assertEqual(row['chapters'][:2], (len(case['topics']),) * 2)

    def test_cutting_the_show_fails(self):
        case = dict(self.long[3], set='long')  # no ads
        row = bench.grade(case, [(60.0, 90.0, 'sponsor', 0.9)], [])
        self.assertFalse(row['passed'])
        self.assertEqual(row['applied']['content_lost_s'], 30.0)


if __name__ == '__main__':
    unittest.main()
