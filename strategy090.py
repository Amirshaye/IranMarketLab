"""Causal multi-horizon forecasts and entry-only specialist routing for IranMarketLab."""
from dataclasses import dataclass, replace
import numpy as np
from ensemble070 import targets, mean
from universe_research import rolling_sum
from strategy080 import Control

HORIZONS=(1,3,5,10,20)

def features090(z,x,rates,ctx,q):
    o,h,l,c,last,ref,v=z.p.bars.transpose(2,0,1)
    ret=x[:,:,0]; fast=x[:,:,1]; slow=x[:,:,2]
    vol=np.log1p(np.clip(x[:,:,6],0,30))
    loc=x[:,:,7]
    # Observations known by the session close. Flags are patterns, not ownership claims.
    prior_high=np.vstack((np.full((1,len(z.p.ids)),np.nan),mean(h/ref,20)[:-1]))
    breakout=(ret>0)&(fast>0)&(vol>np.log(2))&(loc>.65)
    rejection=(ret>0)&(loc<.3)&(vol>np.log(2))
    recovery=(fast<0)&(ret>0)&(loc>.65)
    divergence=mean(rates[:,:,0],3)-mean(rates[:,:,0],15)
    velocity=fast-.25*slow
    unusual=np.abs(rates[:,:,1])>2
    extra=(vol,velocity,breakout,rejection,recovery,divergence,unusual,
           ctx.inflow,ctx.quality,ctx.weak,ctx.penalty,q[:,:,0],q[:,:,1],
           np.broadcast_to(ctx.stress[:,None],ret.shape),prior_high)
    return np.concatenate([x,np.stack(extra,axis=-1,dtype=np.float32)],axis=-1)

def partitions(days,h,year):
    if h not in HORIZONS or year not in range(2023,2027) or len(days)<2 or np.any(days[1:]<=days[:-1]):
        raise ValueError('Invalid horizon or chronological dates')
    first=int(np.searchsorted(days,str(year)))-1
    end=int(np.searchsorted(days,str(year+1)))-1
    if year==2026 and str(days[-1])<'2027': end=len(days)
    cal=first-100
    if cal-h<80 or end<=first: raise ValueError('Insufficient chronology')
    return slice(0,cal-h),slice(cal,first-h),slice(first,end)

def sample_rows(y,sl,seed,cap):
    a,b=np.where(np.isfinite(y[sl])); a+=sl.start
    sel=np.random.default_rng(seed).choice(len(a),min(cap,len(a)),replace=False)
    return a[sel],b[sel]

def calibrate(raw,y):
    # Equal-frequency bins on past calibration predictions. Shrink toward past base rate.
    raw=np.asarray(raw,float);y=np.asarray(y,float)
    if raw.ndim!=1 or y.shape!=raw.shape or not len(raw) or not np.isfinite(raw).all() or not np.isfinite(y).all() or np.any((raw<0)|(raw>1)):
        raise ValueError('Invalid calibration inputs')
    bounds=np.unique(np.quantile(raw,np.linspace(0,1,11)[1:-1]))
    bins=np.searchsorted(bounds,raw)
    prior=float(np.mean(y>0))
    table=[]
    for i in range(len(bounds)+1):
        a=y[bins==i]
        n=len(a)
        table.append((float(((a>0).sum()+40*prior)/(n+40)),
                      float((np.clip(a,-.5,.5).sum()+40*np.mean(np.clip(y,-.5,.5)))/(n+40)),
                      float(np.quantile(a,.1)) if n>=50 else float(np.quantile(y,.1)),
                      float(np.quantile(a,.9)) if n>=50 else float(np.quantile(y,.9)),n))
    return bounds,np.asarray(table)

def walk090(z,x):
    from lightgbm import LGBMClassifier
    days=z.p.days
    predictions={}; scores=[]
    for h in HORIZONS:
        y=targets(z,h)
        out=np.full((*y.shape,4),np.nan,dtype=np.float32)
        for year in range(2023,2027):
            train,cal,test=partitions(days,h,year)
            t,j=sample_rows(y,train,900+year+h,60000)
            a,b=sample_rows(y,cal,901+year+h,30000)
            if not len(t) or not len(a) or len(np.unique(y[t,j]>0))<2: raise ValueError('Insufficient labels')
            model=LGBMClassifier(n_estimators=70,num_leaves=15,min_child_samples=120,
                  learning_rate=.06,n_jobs=2,deterministic=True,force_col_wise=True,verbosity=-1,random_state=year+h)
            model.fit(x[t,j],y[t,j]>0)
            bounds,table=calibrate(model.predict_proba(x[a,b])[:,1],y[a,b])
            p,k=np.where(z.eligible[test]); p+=test.start
            if len(p)==0: continue
            raw=model.predict_proba(x[p,k])[:,1]
            pred=table[np.searchsorted(bounds,raw),:4]
            out[p,k]=pred
            valid=np.isfinite(y[p,k])&(p+h<test.stop)
            v=y[p[valid],k[valid]]
            prob=pred[valid,0]
            if not len(v): continue
            scores.append(dict(year=year,horizon=h,train_last=str(days[t.max()+h]),calibration_last=str(days[a.max()+h]),
                test_first=str(days[test.start]),n=int(len(v)),brier=float(np.mean((prob-(v>0))**2)),
                baseline=float(np.mean((float(np.mean(y[a,b]>0))-(v>0))**2)),
                mae=float(np.mean(np.abs(pred[valid,1]-v))),
                interval_coverage=float(np.mean((v>=pred[valid,2])&(v<=pred[valid,3])))))
        predictions[h]=out
    return predictions,scores

@dataclass(frozen=True)
class Profile:
    tilt:float=0.
    brake:float=0.
    def __post_init__(self):
        if not (0<=self.tilt<=100 and 0<=self.brake<=.8): raise ValueError('Invalid profile')

class Guard(Control):
    """Keep 0.8 sale and emergency methods unchanged. Only restrict new entry."""
    def __init__(self,parent,profile,score):
        super().__init__(parent.base,parent.ctx,parent.opt)
        self.profile=profile; self.score=score
    def weight(self,i,j):
        w=super().weight(i,j)
        val=self.score[i,j]
        return w*(1-self.profile.brake) if np.isfinite(val) and val<-.02 else w

def route(base,limits,x,pred,profile):
    # Momentum, downside, mean-reversion and volatility specialists.
    short=pred[3][:,:,1]; mid=pred[10][:,:,1]; long=pred[20][:,:,1]
    bear=pred[5][:,:,2]; confidence=pred[5][:,:,0]-.5
    score=np.where(limits.base.regime[:,None]>0,.65*long+.35*mid,
        np.where(limits.base.regime[:,None]<0,short+.5*bear,.7*short+.3*mid))
    score=np.where(limits.ctx.stress[:,None]>0,.65*score+.35*bear,score)
    score+=.02*confidence + .01*x[:,:,17]-.012*x[:,:,18]+.008*x[:,:,20]
    ranks=[]
    for i,ids in enumerate(base.order['industry']):
        s=np.nan_to_num(score[i,ids],nan=0.,posinf=0.,neginf=0.)
        rank=-np.arange(len(ids))+profile.tilt*np.clip(s,-.25,.25)
        ranks.append(ids[np.argsort(-rank,kind='stable')])
    return replace(base,order={**base.order,'industry':ranks}),Guard(limits,profile,score)
