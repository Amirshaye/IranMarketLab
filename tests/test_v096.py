import unittest
from types import SimpleNamespace
import numpy as np
from run096 import bounded,revise,Capacity,Control,pnl
from dataclasses import make_dataclass

class RepairTests(unittest.TestCase):
    def test_bounded(self):
        ids=np.arange(80)
        for span in (0,2,4,8):
            result=bounded(ids,ids[::-1],span)
            self.assertEqual(sorted(result),list(ids))
            self.assertLessEqual(max(abs(ids-result)),span)

    def test_stress_freezes_rank(self):
        model=make_dataclass('Model',['order'])
        ids=np.arange(4)
        z=model(dict(industry=[ids]*3,renewal=[ids]*3))
        alt=model(dict(industry=[ids[::-1]]*3))
        g=SimpleNamespace(ctx=SimpleNamespace(stress=[0,1,0]),base=SimpleNamespace(regime=[1,1,-1]))
        m=revise(z,alt,g,8)
        np.testing.assert_array_equal(m.order['industry'][0],ids[::-1])
        self.assertIs(m.order['industry'][1],ids)
        self.assertIs(m.order['industry'][2],ids)
        self.assertIs(m.order['renewal'],z.order['renewal'])

    def test_no_override(self):
        for name in ('exit','scale','target'):
            self.assertIs(getattr(Capacity,name),getattr(Control,name))
        g=SimpleNamespace(base=SimpleNamespace(atr=None,min_fraction=.2),ctx=None,
                          opt=SimpleNamespace(capacity=.3),floor=lambda i:[.25,.9][i])
        c=Capacity(g,.75)
        self.assertEqual([c.floor(0),c.floor(1)],[.75,.9])

    def test_sale_and_open(self):
        z=SimpleNamespace(p=SimpleNamespace(ids=['1']))
        t=dict(sales=[('d',0,2,7,-3,'partial')],holdings=[dict(ins_code='1',unrealized_irr=7)],
               realized_including_partial_irr=-3,unrealized_irr=7)
        self.assertEqual(pnl(z,t)['1'],4)
        t['unrealized_irr']=3
        with self.assertRaises(ArithmeticError):pnl(z,t)

    def test_confirmation_uses_previous_close(self):
        from run096 import confirmation
        model=make_dataclass('Model',['order'])
        a=np.array([2,1,0])
        b=np.array([3,2,1,0])
        g=SimpleNamespace(ctx=SimpleNamespace(stress=[0,0,1]),base=SimpleNamespace(regime=[1]*3))
        z=model(dict(industry=[a,b,b],renewal=[a,b,b]))
        m=confirmation(z,g,4)
        self.assertIs(m.order['industry'][0],a)
        self.assertEqual(m.order['industry'][1][0],2)
        self.assertIs(m.order['industry'][2],b)
        self.assertIs(m.order['renewal'],z.order['renewal'])
