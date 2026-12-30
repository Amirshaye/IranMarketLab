from types import SimpleNamespace
import unittest
from run096_ticket import ceilings,with_ceiling,CORE
from universe_research import cap_orders

class TicketRisk(unittest.TestCase):
    def setUp(self):
        self.ids=list(map(str,range(20)))
        self.symbols=SimpleNamespace(p=SimpleNamespace(boards=['TSE','IFB_BASE']))
    def samples(self,value):
        return {'quotes':{k:{'sell':(value,1000)} for k in self.ids}}
    def test_only_uses_known_quotes(self):
        depth={'b':self.samples(10000),'c':self.samples(100000)}
        self.assertEqual(ceilings('abc',self.ids,depth)[:2],[None,10000000])
        depth['c']=self.samples(20000)
        self.assertEqual(ceilings('abc',self.ids,depth),[None,10000000,20000000])
    def test_stale_evidence_expires(self):
        self.assertEqual(ceilings('abc',self.ids,{'a':self.samples(10000)},window=2),
                         [10000000,10000000,0])
    def test_insufficient_evidence(self):
        self.assertEqual(ceilings('a',self.ids[:-1],{'a':self.samples(10000)}),[0])
    def test_no_recycling_or_override(self):
        g=SimpleNamespace(entry_ceiling=lambda i,j:10000000)
        model,control=with_ceiling((self.symbols,g),[20000000])
        orders=[(0,25000000,200),(1,90000000,100),(0,6000000,40)]
        self.assertEqual(cap_orders(orders,control.entry_ceiling,0,model,CORE),
                         [(0,10000000.,200),(0,6000000,40)])
        self.assertEqual(g.entry_ceiling(0,0),10000000)
    def test_reject_bad_caps(self):
        for v in [-1,float('nan'),float('inf')]:
            with self.assertRaises(ValueError):
                cap_orders([(0,2e7,100)],lambda i,j:v,0,self.symbols,CORE)
