import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('offline_rc18',ROOT/'skills/iran-market-research/scripts/review096_rc18.py')
review=importlib.util.module_from_spec(spec)
spec.loader.exec_module(review)

class ReplayReview(unittest.TestCase):
    def test_equal_snapshots(self):
        r=review.review()
        self.assertEqual(r,review.review(ROOT/'docs/validation-096-rc18.json'))
        self.assertEqual(r['passed'],4)
        self.assertEqual(r['decision'],'ABSTAIN')
        self.assertEqual(r['models']['rc18']['book']['closed'],6)
        self.assertIn('پرهیز از معامله',review.persian(r))

    def test_no_false_promotion(self):
        for case in ('gate','cash','execution','annual','row','simulations'):
            r=json.loads(review.SOURCE.read_bytes())
            if case=='gate':r['checks']['book_positive']=True
            if case=='cash':r['rc18']['closed_trades'][0]['pnl']=1
            if case=='execution':r['prospective']['verified_fills']=20
            if case=='annual':r['rc18']['annual']['2024']['mean_bp']=42
            if case=='row':r['snapshot']['ids']=798
            if case=='simulations':r['rc18']['mc_stress']['2025']['paths']=10
            with self.assertRaises(ValueError):review.verify(r)

    def test_changed_blob(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'fake.json'
            p.write_bytes(review.SOURCE.read_bytes().replace(b'ABSTAIN',b'BUY'))
            with self.assertRaises(ValueError):review.review(p)
