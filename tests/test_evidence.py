from pathlib import Path
import hashlib
import tempfile
import json
import sys
import unittest
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import evidence as e
import universe_research as u
from test_v060 import fixture


def snap():
    v=['']*27
    v[0]='09:05:00'
    v[3]='09:04:50'
    v[11]='100000000'
    v[21:27]=['990','1200000','3','1010','800000','12']
    return v


class QuoteTests(unittest.TestCase):
    def test_bid_and_ask(self):
        quote=e.book(snap(),1050,950)
        self.assertEqual(quote['status'],'two_sided')
        p=fixture(k=1)
        z=u.prepare(p)
        book={d:{'quotes':{'0':quote}} for d in p.days}
        v=u.simulate(z,'liquidity',1,p.days[60],p.days[61],cost=0,risk=False,books=book)
        self.assertEqual(v['entries'],1)
        self.assertAlmostEqual(v['return'],(990-1010)*80000/u.POLICY['capital_irr'])

    def test_buy_sell_queues(self):
        s=snap()
        s[21:27]=['1050','50000','2','0','0','0']
        self.assertEqual(e.book(s,1050,950)['status'],'buy_queue')
        s[21:27]=['0','0','0','950','80000','4']
        self.assertEqual(e.book(s,1050,950)['status'],'sell_queue')

    def test_no_invented_fills(self):
        p=fixture()
        z=u.prepare(p)
        r=u.simulate(z,'liquidity',1,p.days[60],p.days[69],risk=False,books={})
        self.assertFalse(r['entries'])
        self.assertTrue(r['blocked']['buy_missing_book'])

    def test_stale_and_missing_bands(self):
        s=snap()
        s[3]='08:45:00'
        self.assertEqual(e.book(s,1050,950)['status'],'stale')
        self.assertEqual(e.book(s,0,0)['status'],'bad_quote')

    def test_crossed(self):
        s=snap()
        s[21]='1020'
        self.assertNotEqual(e.book(s,1050,950)['status'],'two_sided')

    def test_circuit_still_vetoes_entries(self):
        p=fixture()
        z=u.prepare(p)
        z.risk_off[:]=True
        z.order['industry'][60]=np.array([1])
        self.assertFalse(u.plan(z,60,'industry',{},1.e9,1.e9,True,True,u.CORE))
        self.assertTrue(u.plan(z,60,'industry',{},1.e9,1.e9,True,False,u.CORE))

    def test_sector_needs_actual_peers(self):
        p=fixture(k=6)
        p.bars[-20:,:,3]=965.
        p.bars[-20:,0,3]=1020.
        z=u.prepare(p)
        self.assertTrue(z.risk_off[-1])
        self.assertEqual(len(z.order['industry'][-1]),0)


class CorporateTests(unittest.TestCase):
    def setUp(self):
        self.url='https://www.codal.ir/Reports/Decision.aspx?LetterSerial=test'
        self.n=dict(url=self.url,kind='dividend',tracing='123',published='2026-02-01T13:30:00+03:30')
        self.record=dict(self.n,unit='IRR',document_sha256='abc',effective='2026-02-02',
                         bonus_ratio=0,cash_ratio=0,dividend=50,subscription=0)

    def test_dividend_and_mismatch(self):
        self.assertTrue(e.verify_terms(1000,950,self.record,self.n,'2026-02-02'))
        self.assertFalse(e.verify_terms(1000,990,self.record,self.n,'2026-02-02'))

    def test_no_same_day_or_future(self):
        for d in ['2026-02-02','2026-02-03']:
            self.assertFalse(e.verify_terms(1000,950,self.record,dict(self.n,published=d),'2026-02-02'))

    def test_bonus_and_rights(self):
        n=dict(self.n,kind='capital')
        r=dict(self.record,kind='capital',bonus_ratio=.5,cash_ratio=.5,subscription=1000,dividend=0.)
        self.assertTrue(e.verify_terms(3500,2000,r,n,'2026-02-02'))

    def test_original_document_mapping(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)
            raw='<table><tr><td>سود نقدی</td><td>۵۰</td></tr></table>'.encode()
            (path/'x.html').write_bytes(raw)
            meta=dict(self.record,table=0,label_column=0,value_column=1,labels={'dividend':'سود نقدی'},
                      document_sha256=hashlib.sha256(raw).hexdigest())
            (path/'x.json').write_text(json.dumps(meta))
            self.assertEqual(e.load_terms(path)[0]['dividend'],50)
            (path/'x.html').write_bytes(raw+b' ')
            with self.assertRaises(ValueError):
                e.load_terms(path)

    def test_headline_not_enough(self):
        p=fixture(k=1)
        p.bars[66,0,5]=950
        v=u.prepare(p)
        n=dict(self.n,published=str(p.days[65])+'T10:00:00+03:30')
        links,verified=e.reconcile(v,{'0':[n]})
        self.assertTrue(links[0]['candidates'])
        self.assertFalse(verified.any())
