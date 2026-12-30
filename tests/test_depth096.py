import unittest
from types import SimpleNamespace
import numpy as np
from depth096 import capacities,limited,windows,terminal,summary,distribution,compare_windows

class DepthDiagnostics(unittest.TestCase):
    def test_capacity_at_signal(self):
        days=[f'{i:02}' for i in range(26)]
        data={d:dict(quotes={'a':{'sell':[20,1000]},'b':{'sell':[1,1]}}) for d in days}
        del data['02']
        v=capacities(days,['a','b','c'],data,[200]*26)
        self.assertTrue(np.isnan(v[:19]).all())
        np.testing.assert_array_equal(v[19],[200,4.75,0])
        self.assertEqual(v[-1,1],5.)
        data['20']['quotes']['b']={'sell':[1e6,10]}
        w=capacities(days,['a','b','c'],data,[200]*26)
        np.testing.assert_equal(v[:20],w[:20])
        self.assertEqual(w[20,1],54.5)

    def test_no_credit_for_missing_or_fractional_units(self):
        days=[f'{i:02}' for i in range(22)]
        obs={'02':dict(quotes={'a':dict(sell=(100,.9)),'b':dict(sell=(99999,1))})}
        v=capacities(days,['a','b'],obs,[100]*22)
        self.assertTrue(np.isnan(v[:21]).all())
        np.testing.assert_equal(v[-1],[0,25])
        with self.assertRaises(ValueError):capacities(days,['a','a'],obs,[10]*22)
        with self.assertRaises(ValueError):capacities(days,['a'],obs,[10]*21+[None])

    def test_ceiling_never_increases_parent_or_mutates_risk(self):
        parent=SimpleNamespace(entry_ceiling=lambda i,j:30,exit=object(),scale=object())
        model=SimpleNamespace(adv=np.ones((1,4)))
        m,g=limited((model,parent),np.array([[np.nan,60,10,0]]))
        self.assertIs(m,model)
        self.assertIs(g.exit,parent.exit)
        self.assertIs(g.scale,parent.scale)
        self.assertEqual([g.entry_ceiling(0,j) for j in range(4)],[30,30,10,0])
        self.assertEqual(parent.entry_ceiling(0,3),30)

    def test_fixed_lengths(self):
        cases=windows(list(range(63)))
        self.assertEqual(len(cases),53)
        self.assertTrue(all(b-a+1==n for a,b,n in cases))
        self.assertIn((33,62,30),cases)
        self.assertIn((18,62,45),cases)
        with self.assertRaises(ValueError):windows(list(range(45))+[44])

    def test_cash_is_not_haircut(self):
        self.assertAlmostEqual(terminal(dict(gain=.2,weight=.5),.2),.08)
        self.assertAlmostEqual(terminal(dict(gain=.2,weight=0),1.),.2)
        with self.assertRaises(ValueError):terminal(dict(gain=.2,weight=.5),-1.)
        with self.assertRaises(ValueError):summary({'return':0.,'open_value_fraction':.2,
            'realized_including_partial_irr':0.,'unrealized_irr':1.})

    def test_window_pairing(self):
        a=dict(start='a',end='b',gain=.1,drawdown=-.1,net=0,entries=1,closed=0)
        b=dict(a,gain=.05,drawdown=-.06,net=1,closed=1)
        c=compare_windows([a],[b])
        self.assertEqual(c['gain']['lower'],1)
        self.assertEqual(c['drawdown']['higher'],1)
        self.assertEqual(distribution([a,b])['no_closures'],1)
        with self.assertRaises(ValueError):compare_windows([a],[dict(b,end='c')])
