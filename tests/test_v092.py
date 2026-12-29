import unittest,json,tempfile
from pathlib import Path
from datetime import datetime,timedelta
from unittest.mock import patch
from review090 import load_report,unique_pairs
from depth080 import executable
from forward092 import freeze
from evidence import ZONE
ROOT=Path(__file__).resolve().parents[1]
class Audit092(unittest.TestCase):
    def test_duplicates(self):
        for raw in ('{"x":1,"x":2}','{"x":{"a":1,"a":2}}'):
            with self.assertRaises(ValueError):json.loads(raw,object_pairs_hook=unique_pairs)
    def test_legacy_report(self):
        self.assertEqual(len(load_report(ROOT/'examples/market-report-v0.9.1.json')['per_security']),799)
    def test_malformed_book(self):
        before=dict(status='two_sided',time='09:05:00',upper=105,lower=95,ask=101,ask_volume=3000,observed_volume=100000,bid=99,bid_volume=250)
        after=dict(status='two_sided',time='09:06:00',last_trade='09:05:45',last=100,observed_volume=130000,ask=101,ask_levels=[[101,1000]],bid=99,bid_levels=[[99,900]])
        self.assertEqual(executable(before,after,'buy'),(101,30))
        for bad in (dict(ask=0),dict(bid=float('nan')),dict(time='99:06:00'),dict(ask_levels=[[101,-5]]),dict(last_trade=None)):
            self.assertIsNone(executable(before,dict(after,**bad),'buy'))
        self.assertIsNone(executable(before,{'status':'two_sided'},'buy'))
    def test_frozen_journal(self):
        r=ROOT/'examples/market-report-v0.9.1.json'
        stamp=datetime.fromisoformat('2026-12-29T15:50:46+03:30')
        with tempfile.TemporaryDirectory() as d:
            db=Path(d)/'journal.sqlite'
            with self.assertRaises(ValueError):freeze(r,db,now=stamp+timedelta(days=1))
            self.assertGreater(freeze(r,db,now=stamp+timedelta(minutes=1))['count'],0)
            import sqlite3
            with self.assertRaises(sqlite3.IntegrityError):freeze(r,db,now=stamp+timedelta(minutes=2))
