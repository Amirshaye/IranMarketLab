"""Causal overlays for the 0.6 industry strategy. Advice and order routing are disabled."""
from __future__ import annotations
from dataclasses import dataclass,replace
from collections import Counter
import numpy as np
from universe_research import CORE


def queue_model(z,x,books):
    """Forecast *observed* buy and sell locks. Update only after the quote has been scored."""
    n,m=z.trade.shape
    q=np.full((n,m,2),np.nan,np.float32)
    counts=np.zeros((30,3),int)
    err=np.zeros(2)
    null=np.zeros(2)
    outcomes=Counter()
    tested=0
    lookup={s:j for j,s in enumerate(z.p.ids)}
    bins=(np.digitize(x[:,:,0],[-.02,-.005,.005,.02])*6+
          np.digitize(x[:,:,6],[.65,1.8])*2+(z.p.bars[:,:,1]==z.p.bars[:,:,2]))
    labels={'buy_queue':0,'sell_queue':1,'two_sided':2}
    for i in range(1,n):
        obs=books.get(str(z.p.days[i]),{}).get('quotes',{})
        prev=counts.sum(0)
        base=(prev+1)/(prev.sum()+3)
        for code,book in obs.items():
            j=lookup.get(code)
            k=labels.get(book['status'])
            if j is None or k is None or not z.trade[i-1,j]:
                continue
            if np.isfinite(q[i-1,j,0]):
                y=np.array([k==0,k==1],float)
                err+=(q[i-1,j]-y)**2
                null+=(base[:2]-y)**2
                tested+=1
                outcomes[book['status']]+=1
            counts[bins[i-1,j],k]+=1
        if counts.sum()>=1200:
            base=(counts.sum(0)+1)/(counts.sum()+3)
            by_state=(counts+50*base)/(counts.sum(1)[:,None]+50)
            q[i,z.trade[i]]=by_state[bins[i,z.trade[i]],:2]
    return q,dict(scored=tested,labels=dict(outcomes),class_order=['buy_queue','sell_queue'],
           brier=(err/tested).tolist() if tested else None,prior_brier=(null/tested).tolist() if tested else None,
           observations=int(counts.sum()),condition='Fresh, classifiable quote on a session following a trade')


def regime(z):
    return np.where(z.risk_off,-1,np.where(z.risk_on,1,0))


def anomalies(x):
    return ((x[:,:,6]>4.)&(np.abs(x[:,:,0])>.02)) | (x[:,:,6]>9.) | (np.abs(x[:,:,0])>.095)


def thresholds(atr):
    if not np.isfinite(atr) or atr<=0:
        return CORE['stop'],CORE['trailing']
    return min(CORE['stop'],max(.085,5*atr)),min(CORE['trailing'],max(.125,7*atr))


@dataclass
class Limits:
    atr: np.ndarray
    regime: np.ndarray
    danger: np.ndarray
    protection: bool=True
    sizing: bool=True
    budget: float=.0035
    min_fraction: float=0.

    def weight(self,i,j):
        a=float(self.atr[i,j])
        if self.danger[i,j] or not np.isfinite(a) or a<=0:
            return 0.
        if not self.sizing:
            return CORE['position_weight']
        risk=self.budget*(.65 if self.regime[i]<0 else .90 if self.regime[i]==0 else 1.)
        # Sizing estimate includes a round trip and a possible one-ATR gap. No loss guarantee.
        return min(CORE['position_weight'],risk/(thresholds(a)[0]+a+.015))

    def exit(self,i,j,pos,equity):
        if not self.protection:
            return ''
        stop,trail=thresholds(pos.initial_atr)
        if equity<=pos.cost*(1-stop):
            return 'atr_loss'
        if equity<=pos.high*(1-trail):
            return 'atr_trail'
        gain=pos.high/pos.cost-1
        if gain>=max(.24,9*pos.initial_atr) and equity<=pos.cost*(1+.65*gain):
            return 'profit_lock'
        return ''


def prepare_variant(z,x,prob,q,*,model=True,rotation=True,flow=True,guard=True,
                    protection=True,sizing=True,budget=.0035,tilt=1.,min_fraction=0.):
    """Only rerank the prequalified industry universe. Keep the legacy renewal list."""
    danger=anomalies(x) if guard else np.zeros_like(z.trade)
    if guard:
        danger |= (q[:,:,0]>.76)|(q[:,:,1]>.32)
    limits=Limits(x[:,:,5],regime(z),danger,protection,sizing,budget,min_fraction)
    ranks=[]
    for i,ids in enumerate(z.order['industry']):
        if not len(ids):
            ranks.append(ids)
            continue
        f=x[i,ids]
        score=-np.arange(len(ids),dtype=float)
        if model:
            pp=prob[i,ids]
            if np.isfinite(pp).any():
                score+=tilt*100*np.nan_to_num(pp-np.nanmedian(pp))
        if rotation:
            score+=tilt*120*np.clip(f[:,9],-.10,.10)
        if flow:
            score+=tilt*(8*np.clip(np.nan_to_num(f[:,10]),-.6,.6)+
                         3*np.clip(np.nan_to_num(f[:,11]),-1.,1.))
        ranks.append(ids[np.argsort(-score,kind='stable')])
    return replace(z,order={**z.order,'industry':ranks,'renewal':z.order['industry']}),limits


def select(z,x,prob,q):
    """Compare capacity and sizing on the reused 2023-24 development window only."""
    from universe_research import simulate
    rows=[]
    for tilt in (1.,2.):
        for floor in (0.,.25,.5):
            for budget in (.0035,.0045,.0055):
                opt=dict(tilt=tilt,min_fraction=floor,budget=budget)
                mod,lim=prepare_variant(z,x,prob,q,**opt)
                tests={}
                for tag,params in [('base',{}),('friction',dict(cost=.025)),
                                   ('timing',dict(cost=.025,lag=1)),('matched',dict(basis='matched'))]:
                    r=simulate(mod,'industry',240,'2023','2024-12-31',core=True,overlay=lim,**params)
                    tests[tag]={k:r[k] for k in ('return','drawdown','completed','mean_exposure','sharpe_zero_rf')}
                ok=tests['base']['drawdown']>-.10 and min(v['completed'] for v in tests.values())>=35
                scores=[np.log1p(t['return'])+t['drawdown'] for t in tests.values()]
                rows.append(dict(parameters=opt,scenarios=tests,allowed=ok,
                                 score=float(.7*np.median(scores)+.3*min(scores))))
    choices=[a for a in rows if a['allowed']]
    return (max(choices,key=lambda a:a['score'])['parameters'] if choices else None),rows
