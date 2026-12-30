import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
import numpy as np
from issuer096 import alternate_cases,estimate,offline_notices

class IssuerTests(unittest.TestCase):
    def setUp(self):
        self.r=json.loads((Path(__file__).parents[1]/'examples/capital-sources-096.json').read_text(encoding='utf-8'))[0]
        self.e=dict(ins_code=self.r['code'],symbol=self.r['symbol'],on='2025-01-20',previous='2025-01-08',raw=11000,reference=5920)
    def test_only_first_stage(self):
        self.assertAlmostEqual(estimate(self.r,self.e)['factor'],65/35)
        for changes in (dict(paid=15000000,after=80000000),dict(unit='IRR'),dict(code='0'),
                        dict(source='press'),dict(meeting='2025-01-21'),dict(after=80000000)):
            with self.assertRaises(ValueError):estimate(dict(self.r,**changes),self.e)
        with self.assertRaises(ValueError):estimate(self.r,dict(self.e,reference=5800))
    def test_isolation(self):
        p=SimpleNamespace(matched=np.array([[False]]),factor=np.array([[11000/5920]]))
        _,cases=alternate_cases(p,{(0,0):self.e},[self.r])
        self.assertFalse(p.matched[0,0])
        self.assertFalse(cases['press'][0][0,0])
        self.assertTrue(cases['issuer'][0][0,0])
        self.assertAlmostEqual(p.factor[0,0],11000/5920)
        with self.assertRaises(ValueError):alternate_cases(p,{(0,0):self.e},[self.r,self.r])
    def test_index(self):
        with TemporaryDirectory() as d:
            root=Path(d)/'index'
            root.mkdir()
            r=dict(Title='تصمیمات مجمع عمومی فوق العاده',Symbol='ونیکی',
                   PublishDateTime='۱۴۰۳/۱۰/۲۳ ۰۸:۳۲:۴۵',TracingNo=1,Url='/Reports/Decision.aspx?LetterSerial=abc')
            def export(items):
                (root/'page.json').write_text(json.dumps(dict(Letters=items)),encoding='utf-8')
                return offline_notices(d)
            a=export([r,r,dict(r,Title='دعوت به مجمع')])
            v=next(iter(a.values()))
            self.assertEqual(len(v),1)
            self.assertEqual(v[0]['published'],'2025-01-12')
            self.assertEqual(v[0]['kind'],'capital')
            with self.assertRaises(ValueError):export([r,dict(r,Symbol='سپید')])
            with self.assertRaises(ValueError):export([dict(r,Url='https://invalid.example/Reports/Decision.aspx?LetterSerial=x')])

class SoftBrakeTests(unittest.TestCase):
    def test_wait_and_hard_priority(self):
        from universe_research import EntryRecovery
        b=EntryRecovery(100,True)
        g=SimpleNamespace(entry_drawdown=.08)
        for i in range(20):
            self.assertTrue(b.blocked(g,i,91,100,False,True,20))
        self.assertFalse(b.blocked(g,20,91,100,False,True,20))
        self.assertEqual(b.restarts,[20])
        self.assertFalse(b.blocked(g,21,90,100,False,False,20))
        self.assertTrue(b.blocked(g,22,88,100,True,False,20))
        self.assertTrue(b.blocked(g,50,88,100,True,True,20))
        self.assertEqual(b.restarts,[20])
    def test_no_reset_while_holding(self):
        from universe_research import EntryRecovery
        g=SimpleNamespace(entry_drawdown=.08)
        for enabled in (False,True):
            b=EntryRecovery(100,enabled)
            for i in range(80):
                self.assertTrue(b.blocked(g,i,90,100,False,not enabled,20))
            self.assertEqual(b.restarts,[])
