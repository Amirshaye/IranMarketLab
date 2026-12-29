"""Regression tests for the 0.9.1 bugfix-only release."""
import copy,json,unittest
from datetime import date,timedelta
from pathlib import Path
from unittest.mock import patch
import numpy as np
from review090 import check,load_report
from run090 import legacy_report_path,mc100
from strategy090 import partitions,calibrate
from depth080 import executable
from universe_research import summarize
ROOT=Path(__file__).resolve().parents[1]

class ReportIntegrity(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report=load_report(ROOT/'examples/market-report-v0.9.0.json')

    def test_baseline_valid(self):
        self.assertEqual(len(self.report['per_security']),799)

    def test_corrupted_summary_and_accounting(self):
        for mutate in (
            lambda r:r['comparison']['v090']['base'].update(return_=2,drawdown=-.9),
            lambda r:r['details']['v090']['continuous'].update(unrealized_irr=0),
            lambda r:r['details']['v090']['stress']['combined'].update(cost=0),
            lambda r:r['paths']['v090'].pop(),
            lambda r:r['paths']['v090'].__setitem__(0,-2),
            lambda r:r['comparison']['v090']['mc'].update(paths=99999),
            lambda r:r.update(promoted=0),
            lambda r:r['calibration'][0].update(train_last='2100-01-01')):
            a=copy.deepcopy(self.report);mutate(a)
            with self.assertRaises(ValueError):check(a)

    def test_stale_price_and_duplicate(self):
        r=copy.deepcopy(self.report)
        row=next(x for x in r['per_security'] if x['refresh_state']!='priced')
        row['snapshot']['last']=100
        with self.assertRaises(ValueError):check(r)
        r=copy.deepcopy(self.report)
        r['per_security'][0]['ins_code']=r['per_security'][1]['ins_code']
        with self.assertRaises(ValueError):check(r)

    def test_packaged_reference_path(self):
        self.assertTrue(legacy_report_path().is_file())
        with patch('run090.__file__',str(ROOT/'skills/iran-market-research/scripts/run090.py')):
            self.assertTrue(legacy_report_path().is_file())

class InvalidInputs(unittest.TestCase):
    def test_partitions(self):
        days=np.array([(date(2020,1,1)+timedelta(days=i)).isoformat() for i in range(2700)])
        self.assertLessEqual(days[partitions(days,5,2026)[2]][-1],'2026-12-31')
        for d,h,y in [(days,0,2026),(days,5,2027),(days[::-1],5,2026)]:
            with self.assertRaises(ValueError):partitions(d,h,y)

    def test_calibration(self):
        for x,y in [([float('nan')],[1]),([1.2],[1]),([.1,.2],[1]),([],[])]:
            with self.assertRaises(ValueError):calibrate(x,y)

    def test_mc_dimension(self):
        with self.assertRaises(ValueError):mc100(np.zeros((40,2)))

    def test_depth_time_and_side(self):
        a=dict(status='two_sided',time='09:05:00',upper=105,lower=95,ask=101,
               ask_volume=3000,observed_volume=100000,bid=99,bid_volume=250)
        b=dict(status='two_sided',time='09:06:00',last_trade='09:05:45',last=100,
               observed_volume=130000,ask=101,ask_levels=[[101,1000]],bid=99,bid_levels=[[99,900]])
        self.assertEqual(executable(a,b,'buy'),(101,30))
        self.assertIsNone(executable(a,b,'unknown'))
        self.assertIsNone(executable(a,dict(b,last_trade='09:06:01'),'buy'))

    def test_invalid_portfolio_returns(self):
        for value in ([-1.],[-2.],[float('nan')],[[.1,.2]]):
            with self.assertRaises(ValueError):summarize(value)
