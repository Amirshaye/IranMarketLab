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

class ForwardTests(unittest.TestCase):
    def test_require_external_review(self):
        from prospective096 import independent
        from tempfile import TemporaryDirectory
        from pathlib import Path
        with TemporaryDirectory() as d:
            ts='2026-12-30T14:00:00+03:30'
            self.assertFalse(independent(d,ts)['accepted'])
            (Path(d)/'audit.json').write_text('{"passed":true,"independent":true}')
            with self.assertRaises(ValueError):independent(d,ts)

    def test_no_backdating(self):
        from prospective096 import recent
        ts='2026-12-30T14:00:00+03:30'
        for clock,expected in [('13:59:59',False),('14:15:00',True),('14:15:01',False)]:
            self.assertIs(recent(ts,instant(f'2026-12-30T{clock}+03:30')),expected)

    def test_both_codal_compressions(self):
        import gzip,lzma
        from zipfile import ZipFile
        from tempfile import TemporaryDirectory
        from pathlib import Path
        from evidence import notices
        text='codal-1,2026-12-30T10:00:00+03:30,,نماد,,,پرداخت سود,123,https://codal.ir/test\n'
        with TemporaryDirectory() as d:
            for codec,ext in [(gzip,'gz'),(lzma,'xz')]:
                path=Path(d)/'test.zip'
                with ZipFile(path,'w') as z:
                    z.writestr('root/archive/d_codal.csv.'+ext,codec.compress(text.encode()))
                self.assertEqual(notices(path)['نماد'][0]['tracing'],'123')

class EntryTests(unittest.TestCase):
    def test_downside_is_entry_only(self):
        import numpy as np
        from downside096 import rank
        ids=np.arange(100)
        p=np.zeros((100,4))
        p[0,2]=-.3
        p[3,1]=np.nan
        moved=rank(ids,[p]*3)
        self.assertEqual(set(moved),set(ids))
        self.assertGreater(np.where(moved==0)[0][0],0)
        self.assertGreaterEqual(np.where(moved==3)[0][0],3)
        self.assertLessEqual(max(abs(ids-moved)),10)

class CompressedSession(unittest.TestCase):
    def test_limit_applies_to_morning(self):
        from depth080 import morning_rows
        from io import BytesIO
        morning=b'time,price\n09:05:00,1\n09:30:00,2\n09:30:01,3\n'
        rows=list(morning_rows(BytesIO(morning+b'a'*128),len(morning)))
        self.assertEqual(len(rows),3)
        with self.assertRaises(ValueError):list(morning_rows(BytesIO(morning),15))
        with self.assertRaises(ValueError):
            list(morning_rows(BytesIO(b'time,x\n09:10:00,1\n09:09:00,2\n')))

class LedgerTests(unittest.TestCase):
    def test_partial_proceeds_do_not_count_as_closed_pnl(self):
        from run096_validation import book_attribution
        r=dict(ledger=[(3,5,11,-200.,'loss'),(6,9,13,121.,'profit_lock')],completed=2,
               closed_pnl_irr=-79.,realized_including_partial_irr=1000.)
        self.assertEqual(book_attribution(r),dict(loss=-200.,profit_lock=121.))
        with self.assertRaises(ValueError):book_attribution(dict(r,closed_pnl_irr=1000.))
