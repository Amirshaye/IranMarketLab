import sys,unittest,datetime,copy,tempfile,csv
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import swing_research as s

def sample():
    days=[f'2026-01-{i:02d}' for i in range(1,11)]
    bars={d:{'A':(datetime.date.fromisoformat(d),100.,110.,90.,105.,10000000.,105.,105.),'B':(datetime.date.fromisoformat(d),100.,110.,90.,105.,10000000.,105.,105.)} for d in days}
    features={d:{'A':[0.]*21,'B':[0.]*21} for d in days}
    prior={(d,t):bars[days[i-1]][t] for i,d in enumerate(days) if i for t in bars[d]}
    return days,bars,features,prior,set(),[]
class SwingTests(unittest.TestCase):
    def run_sample(self,prepared=None,cost=.015,strict=False):
        p=prepared or sample()
        return s.simulate(p,'passive',2,'2026-01-02','2026-01-10',cost,strict)
    def test_strict_no_fills(self):
        v=self.run_sample(strict=True);self.assertEqual(v['return'],0);self.assertEqual(v['completed_positions'],0);self.assertGreater(v['blocked']['buy_queue_evidence_unavailable'],0)
    def test_one_price_buy(self):
        p=sample();d=p[0][1]
        for k,r in p[1][d].items():p[1][d][k]=(r[0],100,100,100,100,r[5],r[6],100)
        self.assertEqual(self.run_sample(p)['blocked']['buy_one_price_session'],2)
    def test_halt_sell_waits(self):
        p=sample();d=p[0][3];p[1][d]={}
        v=self.run_sample(p);self.assertEqual(v['blocked']['sell_halt_or_missing'],2)
    def test_cost_sensitivity(self):self.assertLess(self.run_sample(cost=.025)['return'],self.run_sample(cost=.005)['return'])
    def test_reference_break(self):
        p=sample();p[4].add((p[0][2],'A'));self.assertEqual(self.run_sample(p)['unresolved_reference_events'],1)
    def test_cannot_qualify_tiny_sample(self):
        v=self.run_sample();self.assertFalse(s.qualifies(v,{'return':-1}))
    def test_cannot_qualify_unresolved_event(self):
        v={'completed_positions':100,'return':.2,'drawdown':-.01,'unresolved_reference_events':1,'open_positions':0,'sharpe_zero_rf':2}
        self.assertFalse(s.qualifies(v,{'return':0}))
    def test_full_gate_fails_closed(self):
        self.assertFalse(s.gate({'deployment':{'status':'APPROVED','execution_validated':True}})['live_execution_enabled'])
    def test_negative_cost_rejected(self):
        with self.assertRaises(ValueError):self.run_sample(cost=-1)
    def test_no_future_feature(self):
        p=sample()
        # Missing preceding-day features: no first-day entry even though today's features exist.
        p[2][p[0][0]]={}
        v=s.simulate(p,'passive',1,'2026-01-02','2026-01-03',.01)
        self.assertEqual(v['attempts'],0)
    def test_partial_sell_limit(self):
        p=sample();d=p[0][3]
        for t in ('A','B'):
            r=p[3][d,t];p[3][d,t]=r[:5]+(1000.,)+r[6:]
        self.assertGreater(self.run_sample(p)['completed_positions'],0)
    def test_positive_proxy_not_real(self):
        self.assertIn('unverified',self.run_sample()['execution_evidence'])
if __name__=='__main__':unittest.main()

