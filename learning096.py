"""Causal cross-sectional entry research. The target is for fitting only."""
from dataclasses import replace
import numpy as np
from universe_research import rolling_sum
from selection080 import evaluate,scenarios

HORIZONS=(20,60)
ALTERNATIVES=('rank','tail','consensus','persistence')

def strengths(v):
    """Cross-sectional percentiles, giving equal forecasts equal scores."""
    v=np.asarray(v,float)
    valid=np.isfinite(v)
    out=np.full(v.shape,np.nan,dtype=np.float32)
    if valid.any():
        _,ix,n=np.unique(v[valid],return_inverse=True,return_counts=True)
        out[valid]=(np.cumsum(n)-.5*n)[ix]/valid.sum()
    return out

def labels(z,h):
    """Signal close to next open entry. Penalize drawdown, gaps and suspended sessions.
    Exclude reference discontinuities and unusable endpoints rather than impute proceeds.
    """
    if h<1 or h>=len(z.trade):raise ValueError('Bad horizon')
    o,hi,lo,_,last,_,_=z.p.bars.transpose(2,0,1)
    n=len(o)-h
    y=np.full(o.shape,np.nan,np.float32)
    first=o[1:n+1]
    ok=(z.eligible[:n] & z.trade[1:n+1] & (hi[1:n+1]>lo[1:n+1]) &
        z.trade[h:] & (hi[h:]>lo[h:]) & (first>0))
    ok&=rolling_sum(np.abs(z.factor-1)>1e-8,h)[h:]==0
    low=first.copy()
    for step in range(1,h+1):
        low=np.fmin(low,last[step:step+n])
    fee=(1-.0075)/(1+.0075)
    with np.errstate(divide='ignore',invalid='ignore'):
        net=last[h:]/first*fee-1.
        adverse=low/first*fee-1.
    missing=1.-rolling_sum(z.trade,h)[h:]/h
    utility=np.clip(net,-.5,.5)+np.minimum(0.,adverse)-.1*missing
    for i in range(n):
        ids=np.flatnonzero(ok[i]&np.isfinite(utility[i]))
        if len(ids)>=20:y[i,ids]=strengths(utility[i,ids])-.5
    return y

def inputs(z,x):
    # Raw history only. Never use current company identity, future membership or target values.
    r=x[:,:,0]
    valid=z.trade
    extra=[]
    for w in HORIZONS:
        abs_sum=rolling_sum(np.abs(r),w)
        extra += [rolling_sum(r,w)/np.maximum(abs_sum,1e-6),
                  rolling_sum((r>0)&valid,w)/w,rolling_sum(~valid,w)/w,
                  rolling_sum(np.abs(z.factor-1)>1e-8,w)/w]
    prior=z.p.bars[:,:,5]
    with np.errstate(divide='ignore',invalid='ignore'):
        gap=z.p.bars[:,:,0]/prior-1
    extra += [rolling_sum((gap<-.02)&valid,20)/20]
    data=np.concatenate([x[:,:,:12],np.stack(extra,axis=2).astype(np.float32)],axis=2)
    data[~np.isfinite(data)]=np.nan
    return data

def slices(days,year,h):
    # The last signal of December targets the first session of the next year.
    first=int(np.searchsorted(days,str(year)))-1
    stop=int(np.searchsorted(days,str(year+1)))
    if stop<len(days):stop-=1
    if first<=h or stop<=first:raise ValueError('Insufficient history')
    return slice(0,first-h),slice(first,stop)

def walk(z,x):
    from lightgbm import LGBMRegressor
    days=z.p.days
    if np.any(days[1:]<=days[:-1]):raise ValueError('Non-chronological panel')
    features=inputs(z,x)
    models={}
    audit=[]
    for h in HORIZONS:
        y=labels(z,h)
        out=np.full_like(y,np.nan)
        for year in range(2023,2027):
            train,test=slices(days,year,h)
            i,j=np.where(np.isfinite(y[train]))
            chosen=np.random.default_rng(1900+year+h).choice(len(i),min(100000,len(i)),replace=False)
            i,j=i[chosen],j[chosen]
            if not len(i) or i.max()+h>=test.start:raise ValueError('Future training label')
            reg=LGBMRegressor(n_estimators=80,num_leaves=12,min_child_samples=200,
                learning_rate=.04,n_jobs=2,deterministic=True,force_col_wise=True,
                random_state=year+h,verbosity=-1)
            reg.fit(features[i,j],y[i,j])
            p,k=np.where(z.eligible[test])
            p+=test.start
            out[p,k]=reg.predict(features[p,k])
            audit.append(dict(year=year,h=h,train_count=len(i),last_label=str(days[i.max()+h]),
                              first_signal=str(days[test.start]),predictions=len(p)))
        models[h]=out
    return models,audit

def alternatives(pair,pred):
    model,guard=pair
    orders=model.order['industry']
    result={k:[] for k in ALTERNATIVES}
    prev=set()
    for i,ids in enumerate(orders):
        a,b=(strengths(pred[h][i,ids]) for h in HORIZONS)
        strength=.5*(a+b)
        ok=np.isfinite(strength)
        # Holding an existing position is independent of these new-entry rules.
        position=np.arange(len(ids))
        shift=np.where(ok,1.-strength,1.)
        ranked=ids[np.argsort(position+np.minimum(15.,len(ids)*.15)*shift,kind='stable')]
        result['rank'].append(ranked)
        result['tail'].append(ids[ok&((a>=.25)|(b>=.25))])
        result['consensus'].append(ids[ok&(a>=.25)&(b>=.25)])
        eligible={int(j) for j,s in zip(ids,strength) if s>=.4}
        result['persistence'].append(np.asarray([j for j in ids if j in prev and j in eligible],dtype=ids.dtype))
        prev=eligible
    return {k:(replace(model,order={**model.order,'industry':rows}),guard) for k,rows in result.items()}

def score(pair,days):
    # Pre-2025 only. Multiple starts for sensitivity, not independent observations.
    pool=days[(days>='2023')&(days<'2025')]
    windows=[(str(pool[0]),str(pool[-1]))]+[(str(pool[i]),str(pool[i+179])) for i in range(0,len(pool)-179,60)]
    rows=[]
    for start,end in windows:
        v=[evaluate(*pair,start=start,end=end,**kw) for kw in ({},scenarios()['combined'])]
        # Drawdowns are negative, so a larger loss lowers utility.
        utility=[np.log1p(r['return'])+2*r['drawdown'] for r in v]
        rows.append(dict(start=start,end=end,normal=utility[0],stress=utility[1],
                         value=.5*(utility[0]+utility[1])))
    values=np.asarray([r['value'] for r in rows[1:]])
    return dict(score=float(.5*rows[0]['value']+.25*np.median(values)+.25*np.min(values)),windows=rows)

def select(scores):
    if set(scores)!=set(ALTERNATIVES):raise ValueError('Incomplete prespecified alternatives')
    if not all(np.isfinite(v['score']) for v in scores.values()):raise ValueError('Bad scores')
    return max(ALTERNATIVES,key=lambda k:scores[k]['score'])
