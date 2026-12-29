import unittest
from types import SimpleNamespace
from unittest.mock import patch
import numpy as np
from run093 import EntryGuard,liquidity,Guard
from strategy080 import Control

class LiquidityTests(unittest.TestCase):
    def test_no_future_or_halt(self):
        bars=np.tile([100.,103.,98.,100.,100.,100.,5000000000.],(50,1,1))
        z=SimpleNamespace(p=SimpleNamespace(bars=bars),trade=np.ones((50,1),bool),factor=np.ones((50,1)))
        a=liquidity(z)
        bars[30:,:,1]=98
        b=liquidity(z)
        np.testing.assert_array_equal(a[:30],b[:30])
        self.assertEqual(b[49,0],0.)
        self.assertEqual(a[29,0],1.)
    def test_unchanged_exits(self):
        for name in ('exit','scale','diversify','target','floor'):
            self.assertIs(getattr(EntryGuard,name),getattr(Control,name))
    def test_only_reduce(self):
        g=EntryGuard.__new__(EntryGuard)
        g.ctx=SimpleNamespace(stress=[0,2,1])
        g.liq=np.array([[1.],[.9],[.3]])
        g.cut=.5
        with patch.object(Guard,'weight',return_value=.02):
            self.assertEqual(g.weight(0,0),.02)
            self.assertAlmostEqual(g.weight(1,0),.0145)
            self.assertAlmostEqual(g.weight(2,0),.01575)
            g.ctx.stress=[0,0,0]
            self.assertEqual(g.weight(2,0),.02)

    def test_offline_audit(self):
        from risk_report093 import explain,load_report
        from pathlib import Path
        text=explain(load_report(Path(__file__).resolve().parents[1]/'examples/market-report-v0.9.2.json'))
        self.assertIn('منفی',text)
        self.assertIn('25,134,501',text)
