import unittest
from capacity096 import capacity,read_intent
import numpy as np

class ExitCapacityTests(unittest.TestCase):
    def test_calendar_and_causal_average(self):
        day={'quotes':{'1':{'sell':(1000,90)}}}
        result=capacity(['a','b','c','d'],['1','2'],{'b':day,'d':day})
        self.assertTrue(np.isnan(result[0,0]))
        self.assertEqual(list(result[1:,0]),[90000,45000,60000])
        self.assertEqual(list(result[1:,1]),[0,0,0])
    def test_window_expires(self):
        days=[f'{i:02}' for i in range(21)]
        res=capacity(days,['1'],{'00':{'quotes':{'1':{'sell':(100,50)}}}})
        self.assertEqual(res[19,0],250)
        self.assertEqual(res[20,0],0)
    def test_never_trust_replaced_record(self):
        with self.assertRaises(ValueError):
            read_intent(b'{}',{'prospective':{'sha256':'a'*64}})
