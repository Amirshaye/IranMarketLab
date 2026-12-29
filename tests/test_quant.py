import sys,unittest,tempfile,json
from datetime import date,timedelta
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import quant_model as q
import research
class QuantTests(unittest.TestCase):
    def bars(self):
        return [(date(2024,1,1)+timedelta(days=i),100,110,90,105,1000,100,104) for i in range(60)]
    def test_feature_alignment(self):
        bars=self.bars(); old=q.features(bars); new=q.features(bars,include_last=True)
        self.assertEqual(old,new[:-1]); self.assertIsNone(new[-1]['y']);self.assertIsNone(new[-1]['date'])
        self.assertEqual(new[-1]['feature_date'],bars[-1][0].isoformat())
    def test_no_future_feature(self):
        bars=self.bars(); old=q.features(bars); b=list(bars[-1]);b[4]=95;bars[-1]=tuple(b);new=q.features(bars)
        self.assertEqual(old[-1]['x'],new[-1]['x']); self.assertNotEqual(old[-1]['y'],new[-1]['y'])
    def test_metrics(self):
        self.assertEqual(q.scores([0,1,1,0],[0,1,0,1])['balanced_accuracy'],.5)
    def test_independent_sources(self):
        with patch.object(Path,'mkdir'),patch.object(Path,'write_text'),patch.object(research.live,'resolve',side_effect=RuntimeError('offline')),patch.object(research.live,'codal_disclosures',return_value=[{'title':'test'}]):
            r=research.collect('ABC','unused-test-path','2024-01-01');self.assertIn('unavailable',r['status']['market']);self.assertEqual(len(r['disclosures']),1)
if __name__=='__main__':unittest.main()
