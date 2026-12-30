import importlib.util
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('offline096',ROOT/'skills/iran-market-research/scripts/review096.py')
offline=importlib.util.module_from_spec(spec)
spec.loader.exec_module(offline)

class PortableResearch(unittest.TestCase):
    def test_pinned_copy_matches(self):
        result=offline.review()
        self.assertEqual(result,offline.review(ROOT/'docs/validation-096-rc17.json'))
        self.assertEqual(result['decision'],'ABSTAIN')
        self.assertEqual(result['passed'],4)
        self.assertEqual(result['failed'],['paired_positive','book_positive','independent_forward','original_action_complete'])

    def test_guardrails(self):
        for key in ('positive','fake_fills','relabel','small_universe'):
            r=json.loads(offline.SOURCE.read_bytes())
            b=r['experiments'][r['primary']]
            if key=='positive':b['closed_book_irr']=1.
            elif key=='fake_fills':r['prospective']['verified_fills']=1
            elif key=='relabel':r['checks']['paired_positive']=True
            else:r['snapshot']['ids']=798
            with self.assertRaises(ValueError):offline.evaluate_report(r)

    def test_windows_and_edits(self):
        with TemporaryDirectory() as d:
            p=Path(d)/'copy.json'
            raw=offline.SOURCE.read_bytes().replace(b'\r\n',b'\n')
            p.write_bytes(raw.replace(b'\n',b'\r\n'))
            self.assertEqual(offline.review(p),offline.review())
            p.write_bytes(raw+b' ')
            with self.assertRaises(ValueError):offline.review(p)
