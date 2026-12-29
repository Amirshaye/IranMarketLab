import unittest
import numpy as np
from strategy090 import partitions,calibrate,Profile,HORIZONS
from run090 import mc100

class Validation(unittest.TestCase):
    def test_purged_partitions(self):
        days=np.arange(np.datetime64('2015-01-01'),np.datetime64('2026-12-30')).astype(str)
        for h in HORIZONS:
            for year in range(2023,2027):
                with self.subTest(h=h,year=year):
                    train,cal,test=partitions(days,h,year)
                    self.assertLess(train.stop-1+h,cal.start)
                    self.assertLess(cal.stop-1+h,test.start)
                    self.assertLess(test.start,test.stop)

    def test_calibration(self):
        raw=np.linspace(0,1,1000);y=raw-.5
        b,t=calibrate(raw,y)
        self.assertTrue(np.all((t[:,0]>=0)&(t[:,0]<=1)))
        self.assertLess(t[0,0],t[-1,0])
        self.assertTrue(np.all(t[:,2]<=t[:,3]))
        self.assertEqual(int(t[:,4].sum()),1000)

    def test_tied_calibration(self):
        b,t=calibrate(np.ones(100),np.zeros(100))
        self.assertTrue(np.isfinite(t).all())
        self.assertEqual(int(t[:,4].sum()),100)

    def test_profiles(self):
        for tilt,brake in [(-1,0),(101,0),(0,-.1),(0,.9),(float('nan'),0)]:
            with self.assertRaises(ValueError):Profile(tilt,brake)

    def test_monte_carlo_constant(self):
        result=mc100(np.zeros(50))
        self.assertEqual(result['paths'],100000)
        self.assertEqual(result['return_p05_p50_p95'],[0.,0.,0.])
        self.assertEqual(result['drawdown_p05_p50_p95'],[0.,0.,0.])
        self.assertEqual(result['loss_share'],0.)

    def test_invalid_monte_carlo(self):
        for a in [np.zeros(19),np.full(30,np.nan),np.full(30,-1.)]:
            with self.assertRaises(ValueError):mc100(a)

if __name__=='__main__':unittest.main()
