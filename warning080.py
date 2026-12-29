"""Pooled breadth features. Expanding-time five-session decline warning, with a label gap."""
import numpy as np
from universe_research import rolling_sum
from strategy080 import stress_features,alert_check


def market_table(z,x):
    rules,r=stress_features(z,x)
    n=z.eligible.sum(1).clip(1)
    def fraction(condition):
        return (condition&z.eligible).sum(1)/n
    positive=fraction(x[:,:,0]>0)
    breadth=fraction(x[:,:,2]>0)
    locks=fraction((z.p.bars[:,:,1]==z.p.bars[:,:,2])&(x[:,:,0]<0))
    sell=fraction(x[:,:,10]<-.15)
    wave=fraction(x[:,:,0]<-.02)
    volatility=np.sqrt(rolling_sum(r*r,20)/20)
    low=fraction(x[:,:,1]<-.075)
    features=np.column_stack((r,rolling_sum(r,3),rolling_sum(r,10),rolling_sum(r,40),volatility,
          positive,rolling_sum(positive,3)/3,breadth,locks,sell,wave,low,
          fraction(x[:,:,6]>2),fraction(x[:,:,11]<-.6)))
    return features,r,rules


def walk_warning(z,x):
    from sklearn.ensemble import ExtraTreesClassifier
    data,r,rules=market_table(z,x)
    horizon=5
    t=np.arange(len(r)-horizon)
    y=(np.cumsum([r[t+k] for k in range(1,6)],axis=0).min(axis=0)<=np.log(.96)).astype(int)
    estimates=np.full(len(r),np.nan)
    flags=np.zeros(len(r),np.int8)
    audit=[]
    for year in range(2021,2027):
        start=int(np.searchsorted(z.p.days,str(year)))-1
        end=(int(np.searchsorted(z.p.days,str(year+1)))-1 if year<2026 else len(r))
        if start<=horizon+200 or end<=start:
            continue
        train=np.arange(60,start-horizon)
        if len(np.unique(y[train]))!=2:
            continue
        model=ExtraTreesClassifier(n_estimators=140,min_samples_leaf=15,max_features=.65,
                           n_jobs=1,random_state=year)
        model.fit(data[train],y[train])
        estimates[start:end]=model.predict_proba(data[start:end])[:,1]
        prev=estimates[:start]
        prev=prev[np.isfinite(prev)]
        # Freeze thresholds at the annual boundary, using previous predictions only.
        middle,high=np.quantile(prev,[.64,.84]) if len(prev)>=120 else (.12,.21)
        block=estimates[start:end]
        flags[start:end]=np.where(block>=high,2,np.where(block>=middle,1,0))
        audit.append(dict(year=year,last_label=str(z.p.days[max(train)+horizon]),first=str(z.p.days[start]),
                     normal_cut=float(middle),high_cut=float(high)))
    stats=dict(folds=audit,tree=alert_check(z.p.days,flags,r),rule=alert_check(z.p.days,rules,r))
    return flags,estimates,stats
