import unittest
from run096_validation import snapshot_gate, instant, universe, research_checks

class SessionGate(unittest.TestCase):
    def test_exact_universe(self):
        ids=list(range(799))
        universe(ids,ids)
        for actual in [ids[:-1],ids[:-1]+[0],ids[::-1],ids[:-1]+[900]]:
            with self.assertRaises(ValueError):universe(actual,ids)

    def test_incomplete_is_separate(self):
        for hour,expected in [(13,False),(14,True)]:
            ts=f'2026-12-30T{hour}:00:00+03:30'
            self.assertIs(snapshot_gate(ts,'a',('a',ts),instant(ts)),expected)

    def test_no_future_or_wrong_source(self):
        ts='2026-12-30T14:00:00+03:30'
        for rev,now in [('a','2026-12-30T13:59:59+03:30'),('b',ts)]:
            with self.assertRaises(ValueError):snapshot_gate(ts,rev,('a',ts),instant(now))

    def test_evidence_not_substituted(self):
        def metrics(r):
            return {k:{'return':r,'drawdown':-.04} for k in ('temporal','temporal_stress')}
        data=dict(metrics=metrics(.3),paired={'interval95_bp':[0.,1.]},closed_book_irr=0)
        checks=research_checks(metrics(.1),data,dict(events=4617,documented=4616))
        self.assertEqual(len(checks),8)
        self.assertEqual({k for k,v in checks.items() if not v},
            {'paired_positive','book_positive','independent_forward','original_action_complete'})
        self.assertFalse(research_checks(metrics(.1),data,dict(events=0,documented=0))['original_action_complete'])
