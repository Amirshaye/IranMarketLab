import json
import sqlite3
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import archive
import market_panel as mp
import universe_research as u


def fixture(n=95,k=4):
    days = np.arange(np.datetime64('2023-01-01'),np.datetime64('2023-01-01')+n).astype(str)
    a = np.tile([1000.,1020.,970.,1000.,1000.,1000.,500_000_000.],(n,k,1))
    keys = [str(j) for j in range(k)]
    return mp.Panel(days,a,keys,keys.copy(),keys.copy(),['TSE']*k,{})


def exercise(p,hold=5,end=85,**kw):
    z = u.prepare(p)
    return u.simulate(z,'liquidity',hold,p.days[60],p.days[end],risk=False,trace=True,**kw)


class IdentityTests(unittest.TestCase):
    def identity(self,key='IRO1FOLD0001',flow=1,iid='',name='فولاد'):
        return mp.classify(('123','فولاد',name,key,iid,flow,'27'))

    def test_missing_redundant_id(self):
        self.assertEqual(self.identity(),'equity_candidate')

    def test_all_boards_and_exception(self):
        for key,flow in [('IRO3SAIZ0001',2),('IRO5KLSS0001',2),('IRO7TRKP0001',4),
                         ('IRO1ABCD0011',1)]:
            self.assertEqual(self.identity(key,flow),'equity_candidate')

    def test_exclude_non_shares(self):
        for key in ['IRR1FOLD0001','IRT1FOLD0001','IRO9FOLD0001','IRO1FOLD0002',
                    'IRO1FOLD0003','IRO1FOLD0013','IRO1FOLD','IRB1ABCD0001']:
            self.assertNotEqual(self.identity(key),'equity_candidate')

    def test_no_name_substring_false_positive(self):
        self.assertEqual(self.identity(name='بورس اوراق بهادار تهران'),'equity_candidate')
        self.assertEqual(self.identity(name='سرمایهگذاریصندوقبازنشستگی'),'equity_candidate')

    def test_conflicts(self):
        self.assertEqual(self.identity(flow=4),'inconsistent_flow')
        self.assertEqual(self.identity(iid='IRO1FAKE0001'),'conflicting_id')

    def test_sqlite_full_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/'test.sqlite'
            with closing(sqlite3.connect(path)) as db:
                db.executescript("""
                CREATE TABLE instruments(ins_code,symbol,name,isin,instrument_id,flow,sector_code);
                INSERT INTO instruments VALUES ('1','A','A','IRO1FOLD0001','',1,'x');
                INSERT INTO instruments VALUES ('2','B','B','IRO3SAIZ0001','',2,'x');
                CREATE TABLE daily_prices(ins_code,date,open,high,low,close,last,yesterday,volume);
                INSERT INTO daily_prices VALUES ('1','2023-01-01',10,12,8,10,9,11,100);
                INSERT INTO daily_prices VALUES ('1','2023-01-02',0,0,0,10,9,10,0);
                INSERT INTO daily_prices VALUES ('1','2023-01-03',10,12,8,10,15,11,100);
                """)
            with self.assertRaises(ValueError):
                mp.read_db(path)
            p = mp.read_db(path,sha=archive.digest(path))
            self.assertEqual(len(p.ids),2)
            self.assertEqual(p.stats['priced_candidates'],1)
            self.assertEqual(p.stats['zero_volume_rows'],1)
            self.assertEqual(p.stats['invalid_rows_in_window'],1)


class CausalityTests(unittest.TestCase):
    def test_no_last_day_lookahead(self):
        a,b = exercise(fixture(),end=69),exercise(fixture())
        self.assertEqual(a['orders'],b['orders'][:10])
        self.assertEqual(a['path'],b['path'][:10])
        self.assertTrue(a['open_positions'])

    def test_prefix_invariance_after_new_bars(self):
        a,b = fixture(),fixture()
        b.bars[70:,0] *= 5
        b.bars[70:,1] = np.nan
        aa,bb = exercise(a),exercise(b)
        self.assertEqual(aa['orders'][:11],bb['orders'][:11])
        self.assertEqual(aa['path'][:10],bb['path'][:10])

    def test_ranking_prefix(self):
        a,b=fixture(),fixture()
        b.bars[68:,:,3] *= .94
        a,b=u.prepare(a),u.prepare(b)
        for k in a.order:
            for x,y in zip(a.order[k][:68],b.order[k][:68]):
                np.testing.assert_array_equal(x,y)

    def test_no_cash_recycling(self):
        p=fixture(k=1)
        x=exercise(p,hold=1,end=62)
        self.assertFalse(x['orders'][1][1])
        self.assertEqual(x['orders'][1][2],[0])
        self.assertEqual(x['entries'],2)

    def test_no_first_day_substitute(self):
        p=fixture(k=3)
        p.sectors=['x']*3
        p.bars[60,0]=np.nan
        v=exercise(p,end=60)
        self.assertEqual(v['orders'][0][1][0][0],0)
        self.assertEqual(v['entries'],1)

    def test_duplicate_name(self):
        p=fixture()
        p.names=['A']*4
        self.assertEqual(exercise(p,end=60)['entries'],1)

    def test_exact_event_timing(self):
        p=fixture(k=1)
        p.bars[62,0,5]=500
        p.bars[62,0,:5]/=2
        p.bars[63:,0,:6]/=2
        p.events={'0':[(p.days[63],500.,1000.)]}
        raw = exercise(p,end=63,basis='matched')
        self.assertEqual(raw['matched_events'],0)
        p.events={'0':[(p.days[62],500.,1000.)]}
        matched=exercise(p,end=63,basis='matched')
        self.assertEqual(matched['matched_events'],1)
        self.assertGreater(matched['return'],raw['return'])
        self.assertEqual(matched['return'],exercise(p,end=63)['return'])

    def test_missing_buy_and_sale(self):
        p=fixture(k=1)
        p.bars[61:66,0]=np.nan
        x=exercise(p,hold=1,end=65)
        self.assertEqual(x['blocked']['sell_halt_or_missing'],5)
        self.assertEqual(x['open_exit_requests'],1)
        self.assertEqual(exercise(p,hold=1,end=66)['completed'],1)

    def test_partial_sell(self):
        p=fixture(k=1)
        p.bars[61,0,6]=1000000
        x=exercise(p,hold=1,end=61)
        self.assertEqual((x['partial_sells'],x['completed']),(1,0))

    def test_strict_blocks_all(self):
        x=exercise(fixture(),strict=True)
        self.assertEqual(x['return'],0)
        self.assertEqual(x['entries'],0)
        self.assertGreater(x['attempts'],0)

    def test_one_price_halts(self):
        p=fixture()
        p.bars[60,:,:5]=1000.
        self.assertEqual(exercise(p,end=60)['entries'],0)

    def test_small_budget_and_base_floor(self):
        p=fixture(k=1)
        self.assertEqual(exercise(p,capital=500_000_000,end=60)['entries'],1)
        p.boards=['IFB_BASE']
        self.assertEqual(exercise(p,capital=500_000_000,end=60)['entries'],0)

    def test_cost_and_haircut(self):
        a=exercise(fixture())
        self.assertLess(exercise(fixture(),cost=.03)['return'],a['return'])
        self.assertLess(exercise(fixture(),terminal_haircut=.2)['return'],a['return'])

    def test_stop_loss_not_guaranteed(self):
        p=fixture(k=1)
        z=u.prepare(p)
        z.risk_on[:]=True
        z.risk_off[:]=False
        p.bars[60,0,4]=900
        p.bars[60,0,2]=900
        p.bars[61,0,:5]=800
        p.bars[62,0,:5]=[700,710,690,700,700]
        v=u.simulate(z,'liquidity',40,p.days[60],p.days[62])
        self.assertEqual(v['exits']['loss'],1)
        self.assertLess(v['worst_position'],-.30)

    def test_gate_rejects_injected_approval(self):
        self.assertFalse(u.gate({'status':'APPROVED','execution_validated':True})['live_execution_enabled'])

    def test_bootstrap_paired(self):
        self.assertEqual(u.paired([.1]*30,[.1]*30)['interval95_bp'],[0.,0.])

    def test_invalid_inputs(self):
        for kwargs in ({'hold':0},{'basis':'foo'},{'cost':-.001},{'capital':0}):
            with self.assertRaises(ValueError):
                exercise(fixture(),**kwargs)

    def test_unknown_history(self):
        p=fixture(k=1)
        p.bars[:80]=np.nan
        self.assertFalse(u.prepare(p).eligible.any())


if __name__=='__main__':
    unittest.main()
