import json
from pathlib import Path
import unittest

from score import score


class Scoring(unittest.TestCase):
    def setUp(self):
        fixtures = json.loads(Path(__file__).with_name('cases.json').read_text())
        self.cases = [case for case in fixtures if case['id'] in ('clip-01','clip-02','clip-03','clip-04')]
        self.answers = {c['id']:c['expected'] for c in self.cases}

    def test_perfect(self):
        report = score(self.cases,self.answers)
        self.assertEqual(report['precision'], 1)
        self.assertEqual(report['recall'], 1)
        self.assertEqual(report['totals']['ad_found_s'], 49)

    def test_overlaps_and_false_positives(self):
        self.answers['clip-01'] = [[12,28],[6,15],[12,28]]
        self.answers['clip-04'] = [[5,18]]
        self.answers['clip-03'] = [[5,18]]
        report = score(self.cases,self.answers)
        self.assertEqual(report['totals'], {'ad_found_s':33, 'content_lost_s':15, 'ad_missed_s':16})

    def test_no_skips_and_missing_answers(self):
        self.assertIsNone(score(self.cases,dict.fromkeys(self.answers,[]))['precision'])
        with self.assertRaises(ValueError):
            score(self.cases,{})

    def test_invalid(self):
        for bad in ([[0,45]], [[5,5]], [[1,False]], [[0,float('nan')]], 'broken'):
            self.answers['clip-01'] = bad
            with self.assertRaises(ValueError):
                score(self.cases,self.answers)
