from types import SimpleNamespace
from dataclasses import make_dataclass
import unittest
import numpy as np
from run096_start import Ramp,windows,setup,score,aggregate
from strategy080 import Control
from universe_research import CORE

class ColdStartTests(unittest.TestCase):
    def setUp(self):
        self.g=SimpleNamespace(base=SimpleNamespace(atr=None,min_fraction=.1),ctx=None,
            opt=SimpleNamespace(capacity=.25),target=lambda i:.3)
    def test_previous_close(self):
        g=Ramp(self.g,100,10)
        self.assertEqual(g.target(98),0.)
        self.assertAlmostEqual(g.target(99),CORE['target_exposure']/10)
        self.assertEqual(g.target(115),.3)
        self.assertEqual(Ramp(self.g,100,0).target(99),.3)

    def test_no_exit_override(self):
        for name in ('exit','scale'):
            self.assertIs(getattr(Ramp,name),getattr(Control,name))

    def test_warm_order(self):
        M=make_dataclass('Model',['p','order'])
        z=M(SimpleNamespace(days=np.array(['a','b','c','d'])),dict(industry=[0]*4,renewal=[9]*4))
        a=M(z.p,dict(industry=[1]*4))
        m,_=setup((z,self.g),a,'c',(0,2))
        self.assertEqual(m.order['industry'],[0,1,1,0])
        self.assertEqual(z.order['industry'],[0]*4)
        self.assertIs(m.order['renewal'],z.order['renewal'])

    def test_no_short_last_window(self):
        days=np.array(list('abcdefghij'))
        self.assertEqual(windows(days,'b','i',4,3),[('b','e'),('e','h')])
        with self.assertRaises(ValueError):windows(days,'b','i',0)

    def test_paired(self):
        a=dict(start='a',end='b',normal=[.1,-.05,0,1],stress=[-.2,-.2,1,2])
        self.assertEqual(score([a],[a]),0)
        self.assertEqual(aggregate([a])['stress']['losses'],1)
        with self.assertRaises(ValueError):score([a],[dict(a,start='c')])

    def test_fragility_never_uses_first_fill_or_future(self):
        from run096_start import fragile
        g=SimpleNamespace(ctx=SimpleNamespace(market=np.zeros(60),stress=np.zeros(60)),
                          base=SimpleNamespace(regime=np.ones(60)))
        self.assertFalse(fragile(g,30))
        g.ctx.market[30:]=-.1
        self.assertFalse(fragile(g,30))
        g.ctx.market[29]=-.035
        self.assertTrue(fragile(g,30))
        self.assertTrue(fragile(g,10))

    def test_entry_brake(self):
        from universe_research import entry_pause
        self.assertFalse(entry_pause(None,80,100))
        g=SimpleNamespace(entry_drawdown=.08)
        self.assertTrue(entry_pause(g,92,100))
        self.assertFalse(entry_pause(g,93,100))
        self.assertTrue(entry_pause(g,90,100))
        self.assertFalse(entry_pause(g,90,90))
