import unittest
from types import SimpleNamespace
import numpy as np
from run096_compare import controls,beats
from universe_research import trim_choices,CORE
from run096_start import Ramp
from strategy080 import Control

class CompareTests(unittest.TestCase):
    def test_capacity_fixed(self):
        z=SimpleNamespace(p=SimpleNamespace(boards=['IFB_BASE','TSE']))
        c=[(0,51_000_000,20),(1,10_000_000,90)]
        self.assertEqual(trim_choices(c,lambda i,j:.8,1,z,CORE),[(1,8_000_000,90)])
        for k in (-1,1.1,float('nan')):
            with self.assertRaises(ValueError):trim_choices(c,lambda i,j:k,1,z,CORE)
    def test_exits(self):
        self.assertIs(Ramp.exit,Control.exit)
        self.assertIs(Ramp.scale,Control.scale)
    def test_no_forward_changes(self):
        g=SimpleNamespace(ctx=SimpleNamespace(stress=np.zeros(4)),base=SimpleNamespace(regime=np.ones(4)))
        x=np.zeros((4,2,10))
        before=controls(g,x)
        x[2:]=1.
        after=controls(g,x)
        for k,v in after.items():
            np.testing.assert_array_equal(v[:2],before[k][:2])
            self.assertTrue(np.all((v>=0)&(v<=1)))
    def test_require_both(self):
        r={'stress':[.1,-.05]}
        self.assertFalse(beats(r,{'stress':[.11,-.06]})['stress'])
        self.assertFalse(beats(r,r)['stress'])
        self.assertTrue(beats(r,{'stress':[.11,-.04]})['stress'])

    def test_calendar_gate(self):
        from run096_compare import restricted
        from dataclasses import make_dataclass
        M=make_dataclass('M',['order'])
        a=M(dict(industry=[[1,2],[1,2]],renewal=[1,2]))
        b=M(dict(industry=[[2,1],[2,1]],renewal=[2,1]))
        r=restricted(a,b,[True,False])
        self.assertEqual(r.order['industry'],[[2,1],[1,2]])
        self.assertIs(r.order['renewal'],a.order['renewal'])
        with self.assertRaises(ValueError):restricted(a,b,[True])

    def test_gap_expiry_and_direction(self):
        from run096_compare import gap_cost
        f=np.ones((7,3))
        f[1]=[1.2,1/1.2,1.01]
        out=gap_cost(f,4,.05,True)
        np.testing.assert_array_equal(out[:,0],[0,1,.75,.5,.25,0,0])
        np.testing.assert_array_equal(out[:,0],out[:,1])
        self.assertFalse(out[:,2].any())
        f[6]=2.
        np.testing.assert_array_equal(gap_cost(f,4,.05,True)[:6],out[:6])

    def test_return_never_overrides_other_checks(self):
        from run096_compare import research_checks
        m={k:{'return':1.,'drawdown':-.05} for k in ('temporal','temporal_stress')}
        b={k:{'return':.5,'drawdown':-.06} for k in m}
        r=research_checks(b,dict(metrics=m,paired={'interval95_bp':[-.1,1.]},closed_book_irr=-1),
                          dict(events=4617,documented=0))
        self.assertEqual(len(r),8)
        self.assertTrue(r['stress_gain'] and r['holdout_risk'])
        for key in ('paired_positive','book_positive','independent_forward','original_action_complete'):
            self.assertFalse(r[key])

    def test_startup_is_relative_to_each_replay(self):
        from universe_research import startup_scale
        self.assertAlmostEqual(startup_scale(0,20,.1),.9)
        self.assertAlmostEqual(startup_scale(10,20,.1),.95)
        self.assertEqual(startup_scale(20,20,.1),1.)
        self.assertEqual(startup_scale(300,20,.1),1.)
        with self.assertRaises(ValueError):startup_scale(-1,20,.1)
