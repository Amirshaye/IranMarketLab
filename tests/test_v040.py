import sys,unittest,sqlite3,tempfile,json,datetime,math
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import archive, fundamentals as f, market_inputs as mi, market_engine as me, portfolio_risk as pr, journal, rahavard_import as ri
class V040Tests(unittest.TestCase):
    def test_schema(self):
        c=sqlite3.connect(':memory:');c.execute('CREATE TABLE daily_prices(ins_code TEXT,date TEXT,open REAL,high REAL,low REAL,close REAL,last REAL,yesterday REAL,volume REAL)');s=archive.schema(c);m=archive.map_columns(s['daily_prices']);self.assertEqual(m['prev_close'],'yesterday')
    def test_ambiguous_schema(self):
        with self.assertRaises(ValueError): archive.map_columns(['ins_code','date','open','high','low','pClosing','close','last','yesterday','volume'])
    def test_bad_identifier(self):
        with self.assertRaises(ValueError):archive.identifier('foo;drop')
    def test_date(self):self.assertEqual(archive.iso('20261227'),'2026-12-27')
    def meta(self):return {'symbol':'A','published_date':'2026-01-15','period_end':'2025-12-31','period_months':12,'unit_multiplier_irr':1000000,'scope':'standalone','audited':True,'source':'https://codal.ir/Reports/fixture','table_index':0,'label_column':0,'value_column':1,'labels':{'revenue':'Revenue','gross_profit':'Gross','net_income':'Net','missing':'Missing'}}
    def test_fundamental_extract(self):
        html='<table><tr><td>Revenue</td><td>1,000</td></tr><tr><td>Gross</td><td>250</td></tr><tr><td>Net</td><td>(10)</td></tr></table>';r=f.extract(html,self.meta(),'2026-01-15');self.assertEqual(r['facts_irr']['net_income'],-10000000);self.assertEqual(r['missing_or_ambiguous'],['missing']);self.assertEqual(f.ratios([r],'2026-01-15')['metrics']['gross_margin'],.25)
    def test_future_filing(self):
        with self.assertRaises(ValueError):f.extract('<table></table>',self.meta(),'2026-01-14')
    def test_complex_filing(self):
        with self.assertRaises(ValueError):f.extract('<table><tr><td colspan="2">x</td></tr></table>',self.meta(),'2026-02-01')
    def test_duplicate_label(self):
        r=f.extract('<table><tr><td>Revenue</td><td>1</td></tr><tr><td>Revenue</td><td>2</td></tr></table>',self.meta(),'2026-02-01');self.assertNotIn('revenue',r['facts_irr'])
    def test_snapshot_stale_and_future(self):
        d={'observed_at':'2026-12-28T12:30:00+03:30','source':'https://example.com/market','coverage_complete':False,'rows':[{'symbol':'A','change_pct':2},{'symbol':'B','change_pct':-1}]};r=mi.snapshot(d,'2026-12-28T14:00:00+03:30');self.assertEqual(r['data_status'],'stale');self.assertEqual(r['breadth'],.5)
        with self.assertRaises(ValueError):mi.snapshot(d,'2026-12-28T12:29:00+03:30')
    def test_flow_no_money_inference(self):
        d=mi.flow({'real_buy_volume':100,'real_sell_volume':20,'real_buy_count':2,'real_sell_count':1});self.assertEqual(d['shares']['net'],80);self.assertIsNone(d['money_irr']['net']);self.assertEqual(d['shares']['power_ratio'],2.5)
    def test_microstructure_missing(self):self.assertIsNone(mi.microstructure({})['at_up_limit_bid'])
    def test_evidence_no_future(self):
        r=mi.evidence([{'published_at':'2026-12-28T10:00:00+03:30','observed_at':'2026-12-28T12:00:00+03:30','source':'https://example.com','kind':'fx','value':2,'unit':'IRR','basis':'official'}],'2026-12-28T11:00:00+03:30');self.assertEqual(len(r['rejected']),1)
    def test_portable_ensemble(self):
        a={'type':'constant','value':.2};b={'type':'constant','value':.8};m={'type':'ensemble','weights':[.5,.5],'models':[a,b]};self.assertEqual(me.predict(m,[{'x':[0]*len(me.FEATURES)}]),[.5])
    def test_portfolio_no_leverage(self):
        with self.assertRaises(ValueError):pr.evaluate({'a':1.2},[],'2026-12-28')
    def test_journal_bad_hash(self):
        with self.assertRaises(ValueError):journal.add('unused','A','2026-01-01',.5,.5,'not a hash','historical')
    def test_rahavard_ref_consistency(self):
        from io import StringIO
        with patch.object(Path,'open',return_value=StringIO('1405/10/06,100,115,90,110,10,109,9,500\n')):
            r=ri.parse('unused','2026-12-27');self.assertEqual(r['2026-12-27'],[100,115,90,110,500,100,109])
        with patch.object(Path,'open',return_value=StringIO('1405/10/06,100,115,90,110,10,109,10,500\n')):
            with self.assertRaises(ValueError):ri.parse('unused','2026-12-27')
    def test_proxy_loss_cost(self):
        r={'date':'2026-01-01','proxy_return':0};v=me.proxy([r],[1],.5,.01);self.assertAlmostEqual(v['hypothetical_return'],-.01)
    def test_model_dimensions(self):
        with self.assertRaises(ValueError):me.predict({'type':'constant','value':.5},[{'x':[0]}])
    def test_snapshot_cross_source(self):
        a={'observed_at':'2026-12-28T12:29:00+03:30','source':'https://example.com','coverage_complete':False,'rows':[{'symbol':'A','change_pct':1}]};b=dict(a,rows=[{'symbol':'A','change_pct':2}]);r=mi.compare_snapshots(a,b,'2026-12-28T12:30:00+03:30');self.assertEqual(r['matching_signs'],1);self.assertEqual(r['max_abs_difference_percentage_points'],1)
if __name__=='__main__':unittest.main()
