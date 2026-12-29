"""Regression tests for the offline 0.8.0 replay."""
from pathlib import Path
from types import SimpleNamespace
import json
import unittest
import numpy as np
from test_v070 import sample
import universe_research as eng
from adaptive070 import Limits
from strategy080 import Control,Settings,Correlations,failures,industry_inflow
from review080 import load_report,review,check
from actions080 import combine
from depth080 import executable
from fundamental080 import gregorian,dated_values
from selection080 import exploratory_grid

ROOT=Path(__file__).resolve().parents[1]


class Evidence(unittest.TestCase):
    def setUp(self):
        self.cap=dict(kind='capital',bonus_ratio=.25,cash_ratio=.25,subscription=1000,
                      document_sha256='a'*64,unit='IRR',dividend=0)
        self.div=dict(kind='dividend',bonus_ratio=0,cash_ratio=0,subscription=0,
                      document_sha256='b'*64,unit='IRR',dividend=100)

    def test_paid_free_and_dps(self):
        a=combine(1350,1000,[self.cap,self.div])
        self.assertEqual(a['net_cash_per_old_share'],-150)
        self.assertEqual(a['expected_irr'],1000)
        self.assertIsNone(combine(1350,1002,[self.cap,self.div]))

    def test_reject_ambiguous(self):
        self.assertIsNone(combine(1100,1000,[self.div,self.div]))
        for bad in [dict(unit='toman'),dict(document_sha256=''),dict(dividend=-5),dict(bonus_ratio=.1)]:
            self.assertIsNone(combine(1100,1000,[dict(self.div,**bad)]))

    def test_calendar(self):
        self.assertEqual(str(gregorian('۱۴۰۵/۱۰/۰۸')),'2026-12-29')
        for d in ['1404/12/30','1404/13/01','1405/08/31']:
            with self.assertRaises(ValueError):gregorian(d)

    def test_publication_and_expiry(self):
        p=sample()
        r=dated_values(p,{0:[(p.days[1],'2022-09-01',1,.4),(p.days[8],'2022-08-01',2,.9)]})
        self.assertTrue(np.isnan(r[:2,0]).all())
        self.assertTrue(np.allclose(r[2:77,0],.4))
        self.assertTrue(np.isnan(r[77:,0]).all())
        self.assertTrue(np.isnan(r[:,1]).all())

    def test_follow_through(self):
        a=dict(status='two_sided',time='09:05:00',upper=105,lower=95,ask=101,
               ask_volume=3000,observed_volume=100000,bid=99,bid_volume=250)
        b=dict(status='two_sided',time='09:06:00',last_trade='09:05:45',last=100,
               observed_volume=130000,ask=101,ask_levels=[[101,1000]],bid=99,bid_levels=[[99,900]])
        self.assertEqual(executable(a,b,'buy'),(101,30))
        self.assertEqual(executable(a,b,'sell'),(99,12))
        for v in [dict(time='09:05:15'),dict(status='sell_queue'),dict(time='09:16:00'),
                  dict(observed_volume=99999),dict(last_trade='09:04:59'),dict(ask=102),
                  dict(last=102),dict(ask_levels=[[102,900]])]:
            self.assertIsNone(executable(a,dict(b,**v),'buy'))


class Controls(unittest.TestCase):
    def setUp(self):
        self.p=sample(90,1)
        self.ctx=SimpleNamespace(stress=np.zeros(90,int))
        self.lim=Limits(np.full((90,1),.02),np.zeros(90,int),np.zeros((90,1),bool))
        self.ctl=Control(self.lim,self.ctx,Settings(scale=.1,retrace=False,
                         learn=False,correlation=False,fundamental=False))
        self.pos=eng.Position(100,10000,250,150,15000,0,remaining_basis=10000,initial_atr=.02)

    def test_stages_do_not_replace_loss(self):
        self.assertEqual(self.ctl.scale(0,0,self.pos,0.),10)
        self.pos.stage=1
        self.pos.qty=90
        self.pos.remaining_basis=9000
        self.pos.mark=200
        self.assertEqual(self.ctl.scale(0,0,self.pos,0.),13)
        self.pos.stage=2
        self.assertEqual(self.ctl.scale(0,0,self.pos,0.),0)
        self.assertEqual(self.ctl.exit(0,0,self.pos,7900),'atr_loss')
        self.pos.residual_peak=2.5
        self.assertEqual(self.ctl.exit(0,0,self.pos,14900),'remaining_trail')

    def test_risk_contraction(self):
        self.ctx.stress[1:3]=[1,2]
        self.assertGreater(self.ctl.target(0),self.ctl.target(1))
        self.assertGreater(self.ctl.weight(1,0),self.ctl.weight(2,0))
        self.lim.danger[2,0]=True
        self.assertEqual(self.ctl.weight(2,0),0.)

    def run_path(self,blocked=False,risk=True):
        p=self.p
        p.bars[61,0,:6]=[100,151,99,150,150,100]
        p.bars[62,0,:6]=[60,60,60,60,60,150] if blocked else [150,151,149,150,150,150]
        p.bars[63,0,:6]=[65,68,59,65,65,60] if blocked else [150,152,149,150,150,150]
        z=eng.prepare(p)
        z.order['industry']=[(0,) if i==59 else () for i in range(len(p.days))]
        return eng.simulate(z,'industry',240,p.days[60],p.days[63],core=True,
                            trace=True,risk=risk,overlay=self.ctl)

    def test_prior_stop_overrides_pending_stage(self):
        a=self.run_path(True)
        self.assertEqual((a['completed'],a['scale_waits'],a['scale_overrides']),(1,1,1))
        self.assertEqual(a['sales'][0][-1],'loss')
        self.assertEqual(a['scale_fills'],0)
        self.assertEqual(a['unrealized_irr'],0.)

    def test_cash_and_remaining_lot_reconcile(self):
        a=self.run_path()
        self.assertEqual((a['scale_fills'],a['open_positions'],a['completed']),(1,1,0))
        self.assertGreater(a['realized_including_partial_irr'],0)
        self.assertAlmostEqual(a['return']*eng.CORE['capital_irr'],
              a['realized_including_partial_irr']+a['unrealized_irr'],delta=.05)

    def test_guard_cannot_be_disabled(self):
        with self.assertRaises(ValueError):self.run_path(risk=False)

    def test_correlation_observed_pairs_only(self):
        x=np.arange(80)[:,None,None]*np.ones((80,4,1))
        z=SimpleNamespace(trade=np.ones((80,4),bool))
        corr=Correlations(z,x)
        self.assertEqual(corr.factor(44,0,[]),1)
        self.assertEqual(corr.factor(20,0,[1]),.8)
        self.assertEqual(corr.factor(44,0,[1,2]),.6)
        self.assertEqual(corr.factor(44,0,[1,2,3]),0)

    def test_loss_learning_only_after_exit(self):
        z=SimpleNamespace(p=self.p)
        a,s=failures(z,np.zeros((90,1,12)),[(3,35,0,-1,'loss')],np.zeros(90,int))
        self.assertTrue((a[:35]==0).all())
        self.assertGreater(a[35,0],0)
        self.assertEqual(s['loss_reasons'],{'loss':1})

    def test_own_flow_excluded(self):
        z=eng.prepare(sample(90,4))
        z.eligible[:]=True
        rates=np.full((90,4,2),.1)
        a=industry_inflow(z,None,rates)
        rates[:,0,0]=-.5
        b=industry_inflow(z,None,rates)
        np.testing.assert_allclose(a[:,0],b[:,0],atol=1.e-7)
        self.assertLess(b[-1,1],a[-1,1])


class Published(unittest.TestCase):
    def setUp(self):
        self.r=load_report(ROOT/'examples/market-report-v0.8.0.json')

    def test_frozen_coverage(self):
        a=self.r
        self.assertEqual(a['data']['final_snapshot']['counts'],dict(older_day=68,priced=731))
        self.assertEqual(len(a['selection']['variants']),len(list(exploratory_grid())))
        self.assertEqual(len(a['books']),61)
        self.assertTrue(all(x['snapshot']['last'] is None for x in a['per_security'] if x['refresh_state']=='older_day'))
        self.assertEqual(len(a['dates']),896)
        for label in ['v070','v080']:
            self.assertEqual(a['comparison'][label]['mc']['paths'],50000)
            self.assertEqual(a['comparison'][label]['stress']['strict']['entries'],0)
        audit=json.loads((ROOT/'examples/action-audit-v0.8.0.json').read_text(encoding='utf-8'))
        self.assertEqual(len(audit['rows']),sum(x['events'] for x in a['per_security']))
        self.assertEqual(audit['events'],a['action_audit']['events'])

    def test_ticker_resolution_and_abstention(self):
        self.assertEqual(review(self.r,'فولاد')['decision'],'ABSTAIN')
        self.assertTrue(review(self.r,'غبهار')['ambiguous'])
        with self.assertRaises(ValueError):review(self.r,'no such ID')

    def test_reject_target_or_path_tampering(self):
        self.r['gate']['promoted']=True
        with self.assertRaises(ValueError):check(self.r)
        self.r['gate']['promoted']=False
        self.r['paths']['v080'][1]+=.001
        with self.assertRaises(ValueError):check(self.r)

    def test_id_collision(self):
        self.r['per_security'][0]=self.r['per_security'][1]
        with self.assertRaises(ValueError):check(self.r)

    def test_stale_price_cannot_be_reused(self):
        row=next(r for r in self.r['per_security'] if r['refresh_state']=='older_day')
        row['snapshot']['last']=100
        with self.assertRaises(ValueError):check(self.r)

    def test_stress_accounting(self):
        self.r['comparison']['v080']['stress']['combined']['return']+=.01
        with self.assertRaises(ValueError):check(self.r)

    def test_paper_configuration_frozen(self):
        import paper080
        self.assertEqual(len(paper080.fingerprint(self.r)),64)
        self.r['selection']['profile']['scale']=0
        with self.assertRaises(ValueError):paper080.fingerprint(self.r)

    def test_no_backdated_paper_sessions(self):
        from paper080 import instant,validate_time
        cutoff='2026-12-29'
        t='2026-12-30T14:05:00+03:30'
        self.assertEqual(validate_time(t,cutoff,instant(t)),instant(t))
        for stamp,current in [('2026-12-29T14:05:00+03:30',t),(t,'2026-12-30T14:25:00+03:30'),
                              (t,'2026-12-30T14:04:00+03:30'),(t,'2026-12-31T14:05:00+03:30')]:
            with self.assertRaises(ValueError):validate_time(stamp,cutoff,instant(current))

    def test_extension_retains_missing_observations(self):
        from paper080 import extend
        p=sample(90,2)
        books,depth={},{}
        day='2023-01-01'
        event=dict(as_of=day+'T14:50:00+03:30',mode='close',evidence={'0':[list(p.bars[0,0]),[.1,None]]},
                   first={'quotes':{}},second={'quotes':{},'stats':{'missing':2}})
        q,rates=extend(p,np.zeros((90,2,2)),books,depth,[event])
        self.assertEqual(q.days[-1],day)
        self.assertTrue(np.isnan(q.bars[-1,1]).all())
        self.assertTrue(np.isnan(rates[-1,0,1]))
        self.assertEqual(depth[day]['stats']['missing'],2)
        with self.assertRaises(ValueError):extend(q,rates,books,depth,[event])
