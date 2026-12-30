from types import SimpleNamespace
import unittest
import numpy as np
from run096_reserve import restrict,scale,sell_history,PRIMARY,NAMES
from prospective096 import independent
from tempfile import TemporaryDirectory
from pathlib import Path

class OrderReserve(unittest.TestCase):
    def test_future_cannot_change_past(self):
        days=list('abcdefg')
        depth={d:{'quotes':{'1':{'sell':(5,20)}}} for d in days}
        a=sell_history(days,['1','2'],depth)
        depth['g']={'quotes':{}}
        b=sell_history(days,['1','2'],depth)
        np.testing.assert_equal(a[:-1],b[:-1])
        self.assertTrue(np.isnan(a[3,0]))
        self.assertEqual(a[4,0],1)
        self.assertEqual(a[4,1],0)
        self.assertLess(b[-1,0],1)

    def test_only_reduce_prior_limits(self):
        x=np.zeros((1,1,15))
        original=SimpleNamespace(entry_trim=lambda i,j:.8)
        m=object()
        for value in [np.nan,0,.03,.20,1.]:
            for name in NAMES:
                model,guard=restrict((m,original),name,x,np.array([[value]]))
                self.assertIs(model,m)
                self.assertTrue(0<=guard.entry_trim(0,0)<=.8*.95)
                self.assertEqual(original.entry_trim(0,0),.8)
        self.assertEqual(scale(PRIMARY,x,None,0,0),.95)

    def test_no_sell_evidence(self):
        self.assertEqual(scale('liquid_exit',None,np.zeros((1,1)),0,0),0)

    def test_forward_scope_is_not_portable(self):
        with TemporaryDirectory() as d:
            t='2026-12-30T17:00:00+03:30'
            self.assertFalse(independent(d,t,expected_lock='other')['accepted'])
            (Path(d)/'audit.json').write_text('{"verified_execution":true}')
            with self.assertRaises(ValueError):independent(d,t,expected_lock='other')
