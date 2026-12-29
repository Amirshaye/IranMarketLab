import csv, tempfile, unittest, sys
from pathlib import Path
from datetime import date, timedelta
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import iran_market as m
from contextlib import contextmanager
from uuid import uuid4
@contextmanager
def fixture_dir():
    base=Path(__file__).parent / ('fixture-'+uuid4().hex)
    base.mkdir()
    try: yield base
    finally:
        for p in base.iterdir(): p.unlink()
        base.rmdir()

class Tests(unittest.TestCase):
    def bars(self,n=100,flag=False,volume=100000):
        return [m.Bar(date(2024,1,1)+timedelta(days=i),100+i,105+i,95+i,101+i,volume,flag,flag) for i in range(n)]
    def test_rsi(self):
        self.assertEqual(m.rsi(list(range(1,30))),100)
        self.assertEqual(m.rsi([1]*30),50)
        self.assertIsNone(m.rsi([1,2]))
    def test_drawdown(self): self.assertAlmostEqual(m.drawdown([100,120,90,110]),25)
    def test_no_future_order(self):
        r=m.backtest(self.bars(),fast=3,slow=5)
        self.assertTrue(r["trades"])
        self.assertTrue(all(x["signal_date"]<x["date"] for x in r["trades"]))
        self.assertGreaterEqual(r["cash"],0)
    def test_blocked(self):
        self.assertEqual(m.backtest(self.bars(flag=True),fast=3,slow=5)["order_count"],0)
    def test_unknown(self):
        self.assertEqual(m.backtest(self.bars(flag=None),fast=3,slow=5)["order_count"],0)
        self.assertGreater(m.backtest(self.bars(flag=None),fast=3,slow=5,strict=False)["order_count"],0)
    def test_no_volume(self):
        self.assertEqual(m.backtest(self.bars(volume=0),fast=3,slow=5)["order_count"],0)
    def test_holdout(self):
        r=m.walk_forward(self.bars(),fast=3,slow=5)
        self.assertTrue(all(x["date"]>=r["split_date"] for x in r["held_out_period"]["trades"]))
    def test_future_disclosure(self):
        with fixture_dir() as d:
            p=Path(d)/"facts.json";p.write_text('{"published_date":"2025-01-01","source":"test","facts":{}}')
            self.assertEqual(m.load_context(p,date(2024,1,1))["status"],"unavailable")
    def test_demo_csv(self):
        with fixture_dir() as d:
            p=Path(d)/"data.csv";m.demo(p);self.assertEqual(len(m.read_bars(p)),220)
    def test_duplicate_rejected(self):
        with fixture_dir() as d:
            p=Path(d)/"data.csv";p.write_text("date,open,high,low,close,volume\n2024-01-01,1,2,1,2,1\n2024-01-01,1,2,1,2,1\n")
            with self.assertRaises(ValueError): m.read_bars(p)
    def test_invalid_ohlc_rejected(self):
        with fixture_dir() as d:
            p=Path(d)/"data.csv";p.write_text("date,open,high,low,close,volume\n2024-01-01,3,2,1,2,1\n")
            with self.assertRaises(ValueError): m.read_bars(p)
    def test_missing_orderflow(self):
        self.assertEqual(m.orderflow(self.bars()[0])["status"],"unavailable")
    def test_costs(self):
        a=m.backtest(self.bars(),fast=3,slow=5,buy_fee=0,sell_fee=0,slippage=0)
        b=m.backtest(self.bars(),fast=3,slow=5,buy_fee=.03,sell_fee=.03,slippage=.01)
        self.assertLess(b["final_equity"],a["final_equity"])
if __name__=="__main__": unittest.main()

