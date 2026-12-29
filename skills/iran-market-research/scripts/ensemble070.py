"""Chronological, local three-tree ensemble. No network calls or model deserialization."""
from __future__ import annotations
import numpy as np
from universe_research import rolling_sum, simulate, stable_log_ratio

NAMES=('ret1','ret5','ret20','ret60','downside20','atr14','turnover_ratio','range_location',
       'peer20','rotation','retail_net5','retail_power5','market20','breadth20','risk_off')
HORIZON=20


def mean(x,w):
    good=np.isfinite(x)
    n=rolling_sum(good,w)
    return np.where(n>0,rolling_sum(np.where(good,x,0.),w)/np.maximum(n,1),np.nan)


def features(z,rates):
    o,h,l,c,last,ref,v=z.p.bars.transpose(2,0,1)
    r=np.where(z.trade,np.clip(stable_log_ratio(c/ref),-.12,.12),0.)
    r5,r20,r60=(rolling_sum(r,w) for w in (5,20,60))
    downside=np.sqrt(rolling_sum(np.minimum(0.,r)**2,20)/20.)
    tr=(np.maximum(h,ref)-np.minimum(l,ref))/ref
    atr=mean(tr,14)
    # Use yesterday's average rather than including a high-volume day in its own baseline.
    prior=np.vstack((np.full((1,len(z.p.ids)),np.nan),z.adv[:-1]))
    vol=v/np.maximum(prior,1.)
    loc=(last-l)/np.maximum(1.,h-l)
    peer=np.zeros_like(r)
    rotation=np.zeros_like(r)
    for sector in sorted(set(z.p.sectors)-{'','unknown'}):
        js=np.flatnonzero(np.asarray(z.p.sectors)==sector)
        mask=z.eligible[:,js]
        n=mask.sum(1,keepdims=True)-mask.astype(int)
        def peers(x):
            a=np.where(mask,np.clip(x[:,js],-.4,.4),0.)
            return np.where(n>=3,(a.sum(1,keepdims=True)-a)/np.maximum(n,1),0.)
        peer[:,js]=peers(r20)
        rotation[:,js]=peers(r5)-.25*peer[:,js]
    net=mean(rates[:,:,0],5)
    power=mean(np.clip(rates[:,:,1],-4.,4.),5)
    n=np.maximum(1,z.eligible.sum(1))
    market=rolling_sum((r*z.eligible).sum(1)/n,20)
    breadth=((r20>0)&z.eligible).sum(1)/n
    cols=(r,r5,r20,r60,downside,atr,vol,loc,peer,rotation,net,power,market[:,None],
          breadth[:,None],z.risk_off[:,None])
    return np.stack(np.broadcast_arrays(*cols),axis=-1,dtype=np.float32)


def targets(z,h=HORIZON):
    """Open after feature close to last trade h sessions out. Exclude discontinuities."""
    o,hi,lo,c,last,ref,v=z.p.bars.transpose(2,0,1)
    ok=z.trade & (np.abs(z.factor-1)<1e-8)
    target=np.full_like(o,np.nan)
    net=(last[h:]/o[1:len(o)-h+1])*(1-.0075)/(1+.0075)-1
    tradable=(rolling_sum(ok,h)[h:]==h)&(hi[1:len(o)-h+1]>lo[1:len(o)-h+1])&(hi[h:]>lo[h:])
    target[:-h]=np.where(tradable&z.eligible[:-h],net,np.nan)
    return target


def models():
    import xgboost as xgb
    import lightgbm as lgb
    import catboost as cb
    return {
        'xgboost':xgb.XGBClassifier(n_estimators=70,max_depth=4,min_child_weight=30,learning_rate=.07,
                    n_jobs=2,tree_method='hist',random_state=706),
        'lightgbm':lgb.LGBMClassifier(n_estimators=70,num_leaves=15,min_child_samples=120,
                    learning_rate=.07,n_jobs=2,random_state=706,verbosity=-1,deterministic=True,force_col_wise=True),
        'catboost':cb.CatBoostClassifier(iterations=70,depth=4,learning_rate=.07,thread_count=2,
                    random_seed=706,verbose=False,allow_writing_files=False)
    },dict(xgboost=xgb.__version__,lightgbm=lgb.__version__,catboost=cb.__version__)


def split(days,y,eligible,year,h=HORIZON):
    # Include the final close before Jan 1 as the first prediction of the next fold.
    first=int(np.searchsorted(days,str(year)))-1
    stop=int(np.searchsorted(days,str(year+1)))
    if stop<len(days):
        stop-=1
    if first<=h or first>=stop:
        raise ValueError('Insufficient dates')
    t,j=np.where(np.isfinite(y[:first-h]))
    a,b=np.where(eligible[first:stop])
    return t,j,a+first,b


def walk(z,x,years=(2023,2024,2025,2026),extend_last=False):
    y=targets(z)
    out=np.full_like(y,np.nan,dtype=np.float32)
    folds=[]
    prior=simulate(z,'industry',240,'2016','2026-12-31',core=True,trace=True)['ledger']
    for year in years:
        t,j,a,b=split(z.p.days,y,z.eligible,year)
        if extend_last and year==years[-1]:
            first=int(np.searchsorted(z.p.days,str(year)))-1
            a,b=np.where(z.eligible[first:])
            a=a+first
        # Add past failures explicitly. Do not look at exits from the test fold.
        bad=[(entry-1,k) for entry,exit,k,pnl,_ in prior if exit<a.min() and pnl<0 and
             entry>0 and entry-1+HORIZON<a.min() and np.isfinite(y[entry-1,k])]
        pick=np.random.default_rng(year).choice(len(t),size=min(95000,len(t)),replace=False)
        t,j=t[pick],j[pick]
        if bad:
            t=np.r_[t,[k[0] for k in bad]]
            j=np.r_[j,[k[1] for k in bad]]
        weights=np.ones(len(t))
        if bad:
            weights[-len(bad):]=3.
        assert t.max()+HORIZON<a.min()
        data=x[t,j]
        label=(y[t,j]>0).astype(int)
        test=x[a,b]
        estimators,versions=models()
        preds={}
        for name,model in estimators.items():
            model.fit(data,label,sample_weight=weights)
            if name=='lightgbm':
                preds[name]=model.booster_.predict(test,num_threads=2)
            else:
                preds[name]=model.predict_proba(test)[:,1]
        avg=np.mean(list(preds.values()),axis=0)
        if not np.isfinite(avg).all():
            raise ValueError('Invalid probability')
        out[a,b]=avg
        valid=np.isfinite(y[a,b]) & (a+HORIZON<=a.max())
        actual=(y[a,b][valid]>0).astype(int)
        measured={}
        for key,guess in dict(preds,ensemble=avg,prior=np.full_like(avg,label.mean())).items():
            g=guess[valid]
            measured[key]=dict(brier=float(np.mean((g-actual)**2)),accuracy=float(np.mean((g>=.5)==actual)),
                         top_quintile_precision=float(np.mean(actual[g>=np.quantile(g,.8)])))
        folds.append(dict(year=year,versions=versions,training=len(t),prior_failures_reweighted=len(bad),
             train_outcome_last=str(z.p.days[t.max()+HORIZON]),first_prediction=str(z.p.days[a.min()]),
             last_prediction=str(z.p.days[a.max()]),predictions=len(a),scored=len(actual),scores=measured))
    return out,folds
