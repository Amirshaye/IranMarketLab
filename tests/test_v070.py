import copy
import csv
from datetime import timedelta
from io import StringIO
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest
import numpy as np
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import adaptive070 as adaptive
import codal070
import data070
import ensemble070
import evaluation070
import monitor070
import paper070
import review070
import universe_research as engine
from market_panel import Panel


def sample(n=130,k=6):
    days=np.arange(np.datetime64('2022-10-01'),np.datetime64('2022-10-01')+n).astype(str)
    b=np.tile([100.,102.,98.,100.,100.,100.,500_000_000.],(n,k,1))
    ids=[str(j) for j in range(k)]
    return Panel(days,b,ids,['G']*k,ids.copy(),['TSE']*k,{})


def sample_csv(t='2026-12-29T09:06:00+03:30',symbol='الف',swapped=False):
    header=['insCode','نماد','زمان آخرین معامله','حجم معاملات','سقف مجاز','کف مجاز',
          'حجم خرید حقیقی','تعداد خرید حقیقی','حجم فروش حقیقی','تعداد فروش حقیقی',
          'تقاضا1 حجم','تقاضا1 قیمت','عرضه1 قیمت','عرضه1 حجم','آخرین معامله','قیمت پایانی',
          'قیمت دیروز','اولین قیمت','کمترین','بیشترین','EPS','P/E','ارزش خرید حقیقی','ارزش فروش حقیقی']
    values=['1',symbol,t,5000,105,95,1000,2,500,4,200,99,101,100,100,100,100,100,99,102,2,50,100000,50000]
    fh=StringIO()
    w=csv.writer(fh)
    w.writerow(header[::-1] if swapped else header)
    w.writerow(values[::-1] if swapped else values)
    return fh.getvalue().encode()


class Causality(unittest.TestCase):
    def test_price_and_flow_future_independence(self):
        p=sample()
        flow=np.zeros((*p.bars.shape[:2],2))
        x=ensemble070.features(engine.prepare(p),flow)
        p.bars[92:,2,3]*=1.07
        flow[93:]=2
        y=ensemble070.features(engine.prepare(p),flow)
        np.testing.assert_equal(x[:92],y[:92])

    def test_label_horizon_and_purge(self):
        z=engine.prepare(sample())
        y=ensemble070.targets(z)
        t,j,a,b=ensemble070.split(z.p.days,y,z.eligible,2023)
        self.assertLess(max(t)+20,min(a))
        self.assertTrue(np.isnan(y[-20:]).all())
        self.assertLess(y[65,0],0)

    def test_discontinuity_excluded(self):
        p=sample()
        p.bars[88,0,5]=75
        y=ensemble070.targets(engine.prepare(p))
        self.assertTrue(np.isnan(y[75,0]))

    def test_queue_strict_chronology(self):
        p=sample(84,80)
        z=engine.prepare(p)
        f=ensemble070.features(z,np.zeros((*p.bars.shape[:2],2)))
        books={str(d):{'quotes':{s:{'status':'two_sided'} for s in p.ids}} for d in p.days}
        a,r=adaptive.queue_model(z,f,books)
        for book in books[p.days[-1]]['quotes'].values():
            book['status']='buy_queue'
        b,_=adaptive.queue_model(z,f,books)
        np.testing.assert_equal(a[:-1],b[:-1])
        self.assertGreater(b[-1,0,0],a[-1,0,0])
        self.assertGreater(r['scored'],0)

    def test_anomaly(self):
        x=np.zeros((2,3,15))
        x[1,2,6]=10
        self.assertEqual(int(adaptive.anomalies(x).sum()),1)

    def test_retail(self):
        self.assertAlmostEqual(data070.retail(1000,500,2,4,5000)[0],.1)
        with self.assertRaises(ValueError):
            data070.retail(6000,0,2,0,5000)

    def test_budgets(self):
        a=adaptive.Limits(np.array([[.04],[.04],[.04]]),np.array([-1,0,1]),np.zeros((3,1),bool))
        self.assertLess(a.weight(0,0),a.weight(2,0))
        self.assertLessEqual(a.weight(2,0),.025)
        a.danger[0,0]=True
        self.assertEqual(a.weight(0,0),0)

    def test_exit_limits(self):
        for atr in [0,.001,.02,.03,.10,.6,np.nan]:
            s,t=adaptive.thresholds(atr)
            self.assertLessEqual(s,engine.CORE['stop'])
            self.assertLessEqual(t,engine.CORE['trailing'])
        a=adaptive.Limits(None,None,None)
        p=engine.Position(1,100,123,120,130,1,initial_atr=.02)
        self.assertEqual(a.exit(1,0,p,118),'profit_lock')
        self.assertEqual(a.exit(1,0,p,89),'atr_loss')
        self.assertEqual(a.exit(1,0,p,110),'atr_trail')

    def test_persistent_original_stop(self):
        p=sample(k=1)
        p.bars[64,0,:]=[80,80,80,80,80,100,1e8]
        p.bars[65,0,:]=[100,100,100,100,100,80,1e8]
        z=engine.prepare(p)
        z.order['industry']=[np.array([0]) for _ in p.days]
        a=adaptive.Limits(np.full(z.trade.shape,.02),adaptive.regime(z),np.zeros_like(z.trade))
        r=engine.simulate(z,'industry',240,p.days[60],p.days[70],core=True,overlay=a,trace=True)
        self.assertEqual(r['exits'].get('loss'),1)
        self.assertGreater(r['delayed_exit_sessions'],0)

    def test_reproducible_monte_carlo(self):
        a=evaluation070.monte_carlo([-.01]*30,100,20)
        self.assertEqual(a['loss_share'],1)
        self.assertEqual(a,evaluation070.monte_carlo([-.01]*30,100,20))

    def test_gate_cannot_route(self):
        r=evaluation070.evidence_gate(dict(drawdown=-.03,profit_factor_closed=2,sharpe_zero_rf=3),[1,2],120,101)
        self.assertTrue(all(r['checks'].values()))
        self.assertFalse(r['live_execution_enabled'])


class Parsing(unittest.TestCase):
    def document(self):
        cells=[dict(isVisible=True,value='درآمدهاي عملياتي',address='A4',rowSequence=4,periodEndToDate=''),
               dict(isVisible=True,value='1,123',address='B4',rowSequence=4,periodEndToDate='1405/06/31'),
               dict(isVisible=True,value='1000',address='C4',rowSequence=4,periodEndToDate='1404/06/31')]
        body=dict(publishDateTime='1405/07/30 10:30:00',periodEndToDate='1405/06/31',period=6,
             isAudited=False,isConsolidated=False,tracingNo=12,sheets=[dict(tables=[dict(cells=cells)])])
        return ('<span id="txbSymbol">الف</span><p id="pPriceNote">میلیون ریال</p>'
              '<script>var datasource = '+json.dumps(body)+'; throw Error()</script>').encode()

    def test_dynamic_filing(self):
        a=codal070.analyse([self.document()],'1405/08/01 10:00:00')
        self.assertEqual(a['facts_irr']['revenue'],1123000000)
        self.assertAlmostEqual(a['comparable_growth']['revenue'],.123)
        self.assertIsNone(a['metrics']['current_ratio'])

    def test_unknown_units_and_late_filing(self):
        with self.assertRaises(ValueError):
            codal070.parse(self.document(),'1405/07/30 10:29:59')
        with self.assertRaises(ValueError):
            codal070.parse(self.document().replace('میلیون'.encode(),b''),'1405/08/01 10:00:00')

    def test_header_mapping(self):
        ts='2026-12-29T09:07:00+03:30'
        data,quotes=monitor070.read_tape(sample_csv(),ts,{'1':'الف'})
        self.assertEqual(quotes['1']['status'],'two_sided')
        self.assertEqual(monitor070.flow_row(data['1'])['net_value_irr'],50000)
        self.assertEqual((data,quotes),monitor070.read_tape(sample_csv(swapped=True),ts,{'1':'الف'}))

    def test_bad_tape(self):
        t='2026-12-29T09:07:00+03:30'
        with self.assertRaises(ValueError):
            monitor070.read_tape(sample_csv(),t,{'1':'الف','2':'ب'})
        _,quotes=monitor070.read_tape(sample_csv(t='2026-12-29T12:29:00+03:30'),t,{'1':'الف'})
        self.assertEqual(quotes['1']['status'],'future')

    def test_capture_timing_chain(self):
        sample_report=dict(version='0.7.0',policy={},selected={},data=dict(actual_last_day='2026-12-28'),
               per_security=[dict(ins_code='1',symbol='الف')])
        ts='2026-12-29T09:07:00+03:30'
        with tempfile.TemporaryDirectory() as tmp:
            db=Path(tmp)/'paper.sqlite'
            def record(mode,when):
                return paper070.capture(db,sample_report,sample_csv(),ts,mode,now=when)
            now=monitor070.instant(ts)
            with self.assertRaises(ValueError):
                record('close',now)
            with self.assertRaises(ValueError):
                record('open',now+timedelta(days=1))
            self.assertEqual(record('open',now)['decision'],'ABSTAIN')
            with self.assertRaises(ValueError):
                record('open',now)
            con=sqlite3.connect(db)
            try:
                self.assertEqual(len(paper070.verify(con)[0]),1)
                con.execute("UPDATE snapshots SET prev='tamper'")
                with self.assertRaises(ValueError):
                    paper070.verify(con)
            finally:
                con.close()


class RealReport(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report=review070.load_report(ROOT/'examples/market-report-v0.7.0.json')

    def test_all_identifiers(self):
        r=self.report
        self.assertEqual(sum(r['isolated'].values()),799)
        self.assertEqual(sum(r['refresh']['states'].values()),799)
        self.assertTrue(all(v['holdout_bars']>0 for v in r['per_security']))
        self.assertEqual(r['comparison']['v070']['continuous']['last_day'],'2026-12-28')
        self.assertFalse(r['refresh']['used_as_completed_session'])

    def test_book_and_exits(self):
        r=self.report['comparison']['v070']
        self.assertEqual(r['stress']['strict_book']['entries'],0)
        self.assertEqual(sum(r['continuous']['exits'].values()),r['continuous']['completed'])
        self.assertLess(r['stress']['book']['closed_pnl_irr'],0)
        self.assertLess(r['stress']['raw']['drawdown'],-.10)

    def test_fold_boundary_and_ablation(self):
        self.assertEqual(len(self.report['ensemble']),4)
        for fold in self.report['ensemble']:
            self.assertLess(fold['train_outcome_last'],fold['first_prediction'])
            self.assertEqual(set(fold['versions']),{'xgboost','lightgbm','catboost'})
        self.assertEqual(len(self.report['ablations']),7)

    def test_eight_views(self):
        view=review070.review(self.report,'فولاد')['matches'][0]
        self.assertTrue(view['risk_manager']['veto'])
        self.assertEqual(view['decision'],'ABSTAIN')
        for k in ('technical','fundamental','flow','macro','news','quantitative','risk_manager','independent_critic'):
            self.assertIn(k,view)
        self.assertTrue(review070.review(self.report,'غبهار')['ambiguous'])

    def test_forward_inputs_and_exits(self):
        z=sample()
        data=np.zeros((*z.bars.shape[:2],2))
        day='2026-12-29T13:10:00+03:30'
        event={'as_of':day,'mode':'close','evidence':{'1':[[100,101,99,100,100,100,3000],[.1,1.]]}}
        new,r,b,dates=paper070.extend_panel(z,data,{},[event])
        self.assertTrue(np.isnan(new.bars[-1,0,0]))
        self.assertEqual(new.bars[-1,1,0],100)
        self.assertEqual(dates,['2026-12-29'])


class MacroChecks(unittest.TestCase):
    def test_interest_pp_expenses_and_fx(self):
        from macro070 import scenario
        inputs=json.loads((ROOT/'examples/SYNTHETIC-macro.json').read_text())
        result=scenario(inputs)
        self.assertAlmostEqual(result['total_pre_tax_irr'],10_000_000)
        self.assertIsNone(result['estimated_stock_return'])
        with self.assertRaises(ValueError):
            scenario(dict(inputs,usd_change=float('nan')))

    def test_same_archive_different_zip_root(self):
        from unittest.mock import patch
        import data070
        from zipfile import ZipFile
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'mock.zip'
            with ZipFile(path,'w') as z:
                z.comment=b'test'
                z.writestr('project-sha/f.csv',b'example')
            sha=paper070.digest(b'f.csv'+bytes([0])+bytes.fromhex(paper070.digest(b'example')))
            with patch.dict(data070.MANIFESTS,{'mock':('test',sha)}):
                self.assertTrue(data070.pinned(path,'mock'))
            with patch.dict(data070.MANIFESTS,{'mock':('test','bad')}):
                self.assertFalse(data070.pinned(path,'mock'))
