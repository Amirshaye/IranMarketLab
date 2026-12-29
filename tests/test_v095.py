import unittest
from dataclasses import make_dataclass
from types import SimpleNamespace
import numpy as np
from run095 import Basket, Control, percentile, independent, tail_factor

class PortfolioTests(unittest.TestCase):
    def test_ties_and_missing(self):
        np.testing.assert_allclose(percentile(np.array([1.,1.,3.,np.nan])),[1/3,1/3,5/6,.5])
        self.assertEqual(percentile(np.array([])).size,0)

    def test_joint_crash(self):
        x=np.zeros((150,3))
        x[:12]=[-.03,-.09,.02]
        self.assertAlmostEqual(tail_factor(x,119,1,[0]),.4)
        self.assertEqual(tail_factor(x,119,2,[0]),1.)
        x[120:]=[-.2,.3,-.4]
        self.assertAlmostEqual(tail_factor(x,119,1,[0]),.4)

    def test_sparse(self):
        x=np.full((120,3),np.nan)
        self.assertEqual(tail_factor(x,119,1,[]),1.)
        self.assertEqual(tail_factor(x,119,1,[0]),.8)
        x[:]=0.
        self.assertEqual(tail_factor(x,119,1,[0]),1.)

    def test_preserve_controls(self):
        for name in ('exit','scale','target','floor'):
            self.assertIs(getattr(Basket,name),getattr(Control,name))

    def test_rank_only(self):
        model=make_dataclass('Model',['order','adv','p'])
        ids=np.array([0,1,2])
        z=model(dict(industry=[ids],renewal=[ids]),np.ones((1,3)),
                SimpleNamespace(bars=np.ones((1,3,5))))
        x=np.zeros((1,3,9))
        x[0,2,3]=.1
        a=independent(z,x)
        self.assertIs(a.order['renewal'],z.order['renewal'])
        np.testing.assert_array_equal(a.order['industry'][0],[2,0,1])
        np.testing.assert_array_equal(z.order['industry'][0],[0,1,2])
