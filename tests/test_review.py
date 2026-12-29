import json
import copy
import sys
import unittest
from pathlib import Path
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import review_market as review


class PackageAudit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data=json.loads((root/'examples/full-market-report.json').read_text(encoding='utf-8'))

    def test_all_ids(self):
        report=review.review(self.data)
        self.assertEqual(report['coverage']['valid_holdout'],799)
        self.assertEqual(len(self.data['per_security']),799)
        self.assertFalse(report['live_execution_enabled'])

    def test_ambiguous_issuer(self):
        report=review.review(self.data,'غبهار')
        self.assertTrue(report['ambiguous'])
        self.assertEqual(len(report['matches']),2)

    def test_code_lookup(self):
        self.assertEqual(review.review(self.data,'46348559193224090')['matches'][0]['symbol'],'فولاد')

    def test_invalid_equity_curve(self):
        r=copy.deepcopy(self.data)
        r['curves']['balanced'][-1]=7
        with self.assertRaises(ValueError):
            review.review(r)

    def test_disallow_live(self):
        with self.assertRaises(ValueError):
            review.review(dict(self.data,status='APPROVED'))

    def test_journal_counts(self):
        self.assertEqual(len(self.data['daily_books']),61)
        self.assertTrue(all(sum(x.values())==799 for x in self.data['daily_books'].values()))
        self.assertEqual(sum(sum(x['book_states'].values()) for x in self.data['per_security']),799*61)

    def test_industry_all_ids(self):
        exp=self.data['industry_research']
        self.assertEqual(sum(exp['isolated'].values()),799)
        self.assertEqual(sum(x['industry_portfolio_entries'] for x in self.data['per_security']),
                         exp['strategies']['industry']['continuous']['entries'])

    def test_quote_conservation(self):
        for item in self.data['industry_research']['strategies'].values():
            self.assertTrue(item['continuous']['risk'])
            self.assertFalse(item['quote_strict']['entries'])
            q=item['quote_window']
            self.assertEqual(q['completed']+q['open_positions'],q['entries'])
            self.assertEqual(q['entries']+sum(v for k,v in q['blocked'].items() if k.startswith('buy_')),q['attempts'])

    def test_notices_precede_event(self):
        c=self.data['codal']
        for row in c['candidate_links']:
            for t in row['candidates']:
                self.assertLess(c['notice_index'][t]['published'][:10],row['date'])
        self.assertFalse(any(x['applied_to_nav'] for x in c['external_checks']))
