import unittest
from dataclasses import dataclass
from types import SimpleNamespace
import numpy as np
from learning096 import (strengths,labels,inputs,slices,alternatives,select,ALTERNATIVES)
from run096_relative import validate

@dataclass
class MockMarket:
    order:dict
    factor:object

class RelativeSignals(unittest.TestCase):
    def test_ties_and_unknowns(self):
        np.testing.assert_allclose(strengths([1,1,4,4,np.nan]),[.25,.25,.75,.75,np.nan])

    def test_purged_split(self):
        days=np.array(['2021']*100+['2022']*100+['2023']*100+['2024']*100)
        for h in [20,60]:
            train,test=slices(days,2023,h)
            self.assertLess(train.stop-1+h,test.start)
            self.assertEqual((test.start,test.stop),(199,299))

    def test_label_path_and_alignment(self):
        bars=np.full((8,24,7),100.)
        bars[:,:,1]=110
        z=SimpleNamespace(p=SimpleNamespace(bars=bars),trade=np.ones((8,24),bool),
                          eligible=np.ones((8,24),bool),factor=np.ones((8,24)))
        bars[2,0,4]=70
        z.factor[2,1]=1.5
        y=labels(z,3)
        self.assertLess(y[0,0],y[0,2])
        self.assertTrue(np.isnan(y[0,1]))
        self.assertTrue(np.isnan(y[-3:]).all())
        bars[4:,2,4]=1
        np.testing.assert_equal(y[0],labels(z,3)[0])

    def test_inputs_prefix(self):
        bars=np.full((90,24,7),100.)
        x=np.zeros((90,24,15))
        z=SimpleNamespace(p=SimpleNamespace(bars=bars),trade=np.ones((90,24),bool),factor=np.ones((90,24)))
        old=inputs(z,x)
        bars[75:,:,0]*=.1
        x[75:,:,0]=1
        np.testing.assert_equal(inputs(z,x)[:75],old[:75])

    def test_entry_only(self):
        m=MockMarket(dict(industry=[np.arange(20)]*3,renewal=object()),object())
        pair=(m,object())
        p={h:np.tile(np.arange(20,dtype=float),(3,1)) for h in (20,60)}
        out=alternatives(pair,p)
        for v in out.values():validate(pair,v)
        self.assertEqual(len(out['persistence'][0].order['industry'][0]),0)
        self.assertGreater(len(out['persistence'][0].order['industry'][1]),0)
        with self.assertRaises(ValueError):validate(pair,(m,object()))

    def test_selection_is_complete(self):
        with self.assertRaises(ValueError):select({})
        self.assertEqual(select({k:dict(score=i) for i,k in enumerate(ALTERNATIVES)}),ALTERNATIVES[-1])

    def test_market_liquidity_switch(self):
        from run096_liquidity import constrained
        from dataclasses import replace
        m=MockMarket(dict(industry=[np.arange(3)]*4,renewal=object()),object())
        g=object()
        reduced=replace(m,order=dict(m.order,industry=[np.arange(2)]*4))
        pair,active=constrained((m,g),(reduced,g),[None,0,10**6,10**9])
        validate((m,g),pair)
        self.assertEqual(active,[False,True,True,False])
        self.assertEqual(list(map(len,pair[0].order['industry'])),[3,2,2,3])
        with self.assertRaises(ValueError):constrained((m,g),(reduced,g),[])

    def test_archived_selection(self):
        import json
        from pathlib import Path
        r=json.loads((Path(__file__).resolve().parents[1]/'docs/validation-096-rc19.json').read_text(encoding='utf-8'))
        self.assertEqual(r['version'],'0.9.6-rc19')
        self.assertEqual(r['primary'],max(r['development'],key=r['development'].get))
        self.assertEqual(set(r['experiments']),{'rc17','rc18',*ALTERNATIVES})
        self.assertEqual(r['checks'],r['experiments'][r['primary']]['checks'])
