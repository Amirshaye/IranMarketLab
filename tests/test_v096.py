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

    def test_reference_history(self):
        from run096 import continuity
        model=make_dataclass('Model',['order','factor'])
        ids=np.arange(3)
        z=model(dict(industry=[ids]*4),np.ones((4,3)))
        z.factor[1,0]=2.
        out=continuity(z,2,5).order['industry']
        self.assertEqual([int(x[0]) for x in out],[0,1,1,0])

    def test_single_terminal_charge(self):
        from run096 import fixed_terminal
        r=fixed_terminal([0.]*60,-.15)
        self.assertEqual(r['loss_share'],1)
        self.assertEqual(r['dd_beyond_10_share'],1)
        self.assertEqual(fixed_terminal([0.]*60,0.)['loss_share'],0)

    def test_history_cannot_override_stress_freeze(self):
        from run096 import continuity
        model=make_dataclass('Model',['order','factor'])
        ids=np.arange(3)
        z=model(dict(industry=[ids]*3),np.ones((3,3)))
        z.factor[0,0]=1.2
        g=SimpleNamespace(ctx=SimpleNamespace(stress=[0,1,0]),base=SimpleNamespace(regime=[1,0,-1]))
        out=continuity(z,3,5,g).order['industry']
        self.assertEqual([int(x[0]) for x in out],[1,0,0])
