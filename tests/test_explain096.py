import unittest
from unittest.mock import patch
from explain096 import classify,sequence,check_sources,STEPS

class TestStressSteps(unittest.TestCase):
    def test_monetary_terms_are_separate(self):
        log=[(1,2,3.,True),(3,4,1.,False)]
        events={(1,2):dict(archive=True,terms=None,notices=['10']),
                (3,4):dict(archive=False,terms=None,notices=[])}
        self.assertEqual(classify(log,events),dict(held=2,matched=1,missing=2,linked=1))
        with self.assertRaises(ValueError):classify([(1,2,3.,False)],events)

    def test_order_and_execution_invariance(self):
        self.assertEqual([x for x,_ in STEPS],['normal','matched','higher_cost','delay','terminal'])
        self.assertEqual(dict(STEPS[-2][1],terminal_haircut=.2),STEPS[-1][1])
        q={'return':.1,'reference_events':0,'last_day':'d','drawdown':-.1,
           'closed_pnl_irr':.2,'entries':1}
        with patch('explain096.evaluate',side_effect=[q]*4+[dict(q,entries=2)]):
            with self.assertRaises(ValueError):sequence((1,2),'a','d',None,[.1,.1],{})

    def test_links_cannot_confirm_amounts(self):
        raw=[dict(tracing=1658244,status='received_unreviewed'),
             dict(tracing=1659567,status='untrusted response')]
        with patch('probe096.probe',return_value=raw), patch('explain096.save') as save, patch('builtins.print'):
            from pathlib import Path
            check_sources(None,None,Path('.'))
            x=save.call_args.args[1]
            self.assertFalse(any(q['verified'] for q in x))
            self.assertEqual(x[1]['status'],'connection_error')
