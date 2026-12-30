import unittest
from reconciliation096 import chain,share_match,entitlements,held_events
from types import SimpleNamespace
from unittest.mock import patch
from reconciliation096 import validate_mappings

class ActionsRC8(unittest.TestCase):
    def setUp(self):
        self.e=dict(previous='2025-01-01',on='2025-01-05',raw=2000,reference=1000)
        self.a=('2025-01-02',1500,2000)
        self.b=('2025-01-03',1000,1500)

    def test_strict_path(self):
        self.assertEqual(len(chain(self.e,[self.b,self.a])),2)
        self.assertIsNone(chain(self.e,[self.a,self.a,self.b]))
        self.assertIsNone(chain(self.e,[self.a,('2025-01-06',1000,1500)]))
        self.assertIsNone(chain(self.e,[self.a,('2025-01-01',1000,1500)]))
        self.assertIsNone(chain(self.e,[self.a,('2025-01-03',1001,1500)]))

    def test_same_day(self):
        self.assertEqual(len(chain(self.e,[self.a,('2025-01-02',1000,1500)])),2)
        self.assertIsNone(chain(self.e,[self.a,self.b,('2025-01-02',1400,2000)]))

    def test_shares(self):
        a=('2025-01-02',100,200)
        self.assertEqual(share_match(self.e,[a])['ratio'],2)
        self.assertIsNone(share_match(self.e,[a,a]))
        self.assertIsNone(share_match(self.e,[('2025-01-10',100,200)]))
        self.assertIsNone(share_match(self.e,[('2025-01-02',100,240)]))

    def test_separate_cash(self):
        terms=dict(dps_irr=240,bonus_ratio=.25,paid_ratio=.5,subscription_irr=1000)
        x=entitlements(101,terms)
        self.assertEqual(x['dividend_receivable_irr'],'24240')
        self.assertEqual(x['pending_bonus'],'25.25')
        self.assertEqual(x['subscription_rights'],'50.5')
        self.assertEqual(x['optional_subscription_cost_irr'],'50500.0')
        self.assertEqual(x['cash_available_irr']+x['additional_tradable_shares'],0)
        for q in (-1,0,float('nan')):
            with self.assertRaises(ValueError):entitlements(q,terms)
        with self.assertRaises(ValueError):entitlements(100,dict(terms,subscription_irr=0))

    def test_document_reuse(self):
        r=dict(tracing='192',ins_code='555',url='https://codal.ir/a',document_sha256='a'*64,
               effective='2025-01-05',kind='dividend',reviewed=True)
        for rows in ([r,r],[dict(r,reviewed=False)]):
            with patch('reconciliation096.load_terms',return_value=rows):
                with self.assertRaises(ValueError):validate_mappings('test')

    def test_no_inferred_claim(self):
        e=dict(self.e,symbol='A',ins_code='1',archive=False,chain=None,terms=None)
        a=held_events([(0,2,10.,True)],{(0,2):e})[0]
        self.assertNotIn('reviewed_claim',a)
        self.assertEqual(a['price_gap_irr'],10000)
