from run094 import consensus,objective
import unittest
class EntryTests(unittest.TestCase):
    def test_future_and_universe(self):
        a=[[1,2],[2,0],[1,0]]
        b=[[1,2],[2,0],[0,1]]
        first=consensus(a,a,a,3,.5,.5)
        second=consensus(b,b,b,3,.5,.5)
        for i in range(2):self.assertEqual(list(first[i]),list(second[i]))
        for x,y in zip(a,first):self.assertEqual(set(x),set(y))
    def test_reject_drift(self):
        with self.assertRaises(ValueError):consensus([[1]],[[2]],[[1]],3,.5,.5)
        with self.assertRaises(ValueError):consensus([[1,1]],[[1,1]],[[1,1]],3,.5,.5)
    def test_no_change(self):
        a=[[],[1,2,0],[2,0]]
        self.assertEqual([list(x) for x in consensus(a,a,a,3,0.,0.)],a)
    def test_drawdown_penalty(self):
        a=[dict(net=.1,dd=-.1)]
        b=[dict(net=.1,dd=-.2)]
        self.assertGreater(objective(a,b),0)
        self.assertEqual(objective(a,a),0)
