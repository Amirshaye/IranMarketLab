"""Regime routing, prior loss evidence, crowding checks and staged liquidation."""
from __future__ import annotations
from collections import Counter
from dataclasses import dataclass,replace
import math
import numpy as np
from universe_research import CORE,rolling_sum,simulate
from adaptive070 import Limits,thresholds
from ensemble070 import mean


def stress_features(z,x):
    """Close t only. A flag is a historical warning, not a crash prediction guarantee."""
    n=np.maximum(z.eligible.sum(1),1)
    market=(np.where(z.eligible,x[:,:,0],0.)).sum(1)/n
    red=((x[:,:,0]<-.015)&z.eligible).sum(1)/n
    breadth=((x[:,:,1]>0)&z.eligible).sum(1)/n
    withdrawal=((x[:,:,10]<-.15)&z.eligible).sum(1)/n
    weak=((z.p.bars[:,:,1]==z.p.bars[:,:,2])&(x[:,:,0]<0)&z.eligible).sum(1)/n
    last=np.r_[breadth[0],breadth[:-1]]
    votes=((red>.48).astype(int)+(breadth<.28)+(last-breadth>.20)+
           (rolling_sum(market,3)<-.033)+(withdrawal>.3)+(weak>.12))
    alert=(votes>=3)|(market<-.033)
    elevated=(votes>=2)|z.risk_off
    return np.where(alert,2,np.where(elevated,1,0)).astype('i1'),market


def alert_check(days,levels,market):
    h=5
    t=np.flatnonzero((days>='2023')&(np.arange(len(days))+h<len(days)))
    future=np.cumsum(np.array([market[t+k] for k in range(1,h+1)]),axis=0)
    loss=future.min(0)<=np.log(.96)
    flag=levels[t]==2
    hits=int((loss&flag).sum())
    return dict(horizon=h,observations=len(t),alerts=int(flag.sum()),declines=int(loss.sum()),
                true_positive=hits,false_positive=int((~loss&flag).sum()),missed=int((loss&~flag).sum()),
                precision=hits/max(int(flag.sum()),1),recall=hits/max(int(loss.sum()),1),
                baseline=float(loss.mean()))


def industry_inflow(z,x,rates):
    """Industry net retail volume share and its acceleration. Exclude the issuer itself."""
    result=np.zeros(z.trade.shape,np.float32)
    for sector in sorted(set(z.p.sectors)-{'','unknown'}):
        js=np.flatnonzero(np.asarray(z.p.sectors)==sector)
        if len(js)<4:
            continue
        val=rates[:,js,0]
        known=z.eligible[:,js]&np.isfinite(val)
        # Equal weight prevents a single large instrument dominating the peer measure.
        a=np.where(known,np.clip(val,-.6,.6),0.)
        n=known.sum(1,keepdims=True)-known.astype(int)
        flow=np.where(n>=3,(a.sum(1,keepdims=True)-a)/np.maximum(n,1),np.nan)
        fast,slow=mean(flow,3),mean(flow,15)
        result[:,js]=np.where(np.isfinite(flow),np.clip(2*fast-slow,-.3,.3),0.)
    return result


def failures(z,x,ledger,reg):
    """Learn relative loss incidence in entry buckets. Update at the exit close, never earlier."""
    family=((reg[:,None]+1)*12+(x[:,:,1]<0)*6+(x[:,:,6]>2)*3+
            (x[:,:,5]>.022).astype(int)+(x[:,:,5]>.038).astype(int)).astype(int)
    losses=np.zeros(36,float)
    total=np.zeros(36,float)
    penalty=np.zeros_like(x[:,:,0])
    p=0
    ledger=sorted(ledger,key=lambda r:r[1])
    reasons=Counter()
    for i in range(len(z.p.days)):
        while p<len(ledger) and ledger[p][1]<=i:
            entry,exit,j,pnl,reason=ledger[p]
            if not 0<entry<=exit:
                raise ValueError('Invalid ledger dates')
            k=family[entry-1,j]
            if pnl<0:
                reasons[reason]+=1
                losses[k]+=1
            total[k]+=1
            p+=1
        base=(losses.sum()+4)/(total.sum()+8)
        rate=(losses+12*base)/(total+12)
        penalty[i]=np.clip(rate[family[i]]-base,-.2,.2)
    return penalty,dict(closed=int(total.sum()),losses=int(losses.sum()),loss_reasons=dict(reasons),
                      observed_buckets=int((total>0).sum()))


class Correlations:
    """Pairwise complete recent returns. Memoize per session and held set within a run."""
    def __init__(self,z,x):
        self.r=np.where(z.trade,x[:,:,0],np.nan)
        self.memo={}

    def factor(self,i,j,held):
        if not held:
            return 1.
        key=(int(i),int(j),tuple(held))
        if key in self.memo:
            return self.memo[key]
        window=self.r[max(0,i-59):i+1]
        left=window[:,j:j+1]
        right=window[:,held]
        good=np.isfinite(left)&np.isfinite(right)
        n=good.sum(0)
        a=np.where(good,left,0.)
        b=np.where(good,right,0.)
        cross=(a*b).sum(0)*n-a.sum(0)*b.sum(0)
        var=((a*a).sum(0)*n-a.sum(0)**2)*((b*b).sum(0)*n-b.sum(0)**2)
        rho=cross/np.sqrt(np.maximum(var,1e-16))
        strong=int(((rho>.78)&(n>=35)).sum())
        factor=0. if strong>=3 else .6 if strong>=1 else 1.
        if (n<35).all():
            factor=min(factor,.8)
        if len(self.memo)>40000:
            self.memo.clear()
        self.memo[key]=factor
        return factor


@dataclass(frozen=True)
class Settings:
    scale: float=.12
    shift: float=1.
    throttle: float=1.
    correlation: bool=True
    rotation: bool=True
    fundamental: bool=True
    learn: bool=True
    routing: bool=True
    warning: bool=True
    liquidity: float=0.
    retrace: bool=True
    capacity: float=.25
    adaptive_capacity: bool=False
    risk_budget: bool=False
    protect_trend: bool=False
    confirmation: bool=False


    def __post_init__(self):
        if not (0<=self.scale<=.40 and 0<=self.shift<=3 and 0<=self.throttle<=1 and 0<self.capacity<=1 and 0<=self.liquidity<=30):
            raise ValueError('Invalid strategy settings')


@dataclass
class Context:
    stress: np.ndarray
    market: np.ndarray
    inflow: np.ndarray
    penalty: np.ndarray
    quality: np.ndarray
    weak: np.ndarray
    correlation: Correlations
    failures: dict


def context(z,x,rates,quality,weak,baseline,reg):
    levels,market=stress_features(z,x)
    penalty,summary=failures(z,x,baseline,reg)
    return Context(levels,market,industry_inflow(z,x,rates),penalty,quality,weak,Correlations(z,x),summary)


class Control:
    enhanced=True
    def __init__(self,base,ctx,opt):
        self.base=base
        self.atr=base.atr
        self.min_fraction=max(base.min_fraction,opt.capacity)
        self.ctx=ctx
        self.opt=opt

    def floor(self,i):
        if self.opt.adaptive_capacity and (self.base.regime[i]!=1 or self.ctx.stress[i]>0):
            return self.base.min_fraction
        return self.min_fraction

    def target(self,i):
        level=self.ctx.stress[i] if self.opt.warning else 0
        cut=(0.,.12,.48)[level]*self.opt.throttle
        return CORE['target_exposure']*(1-cut)

    def weight(self,i,j):
        w=self.base.weight(i,j)
        if self.opt.fundamental and self.ctx.weak[i,j]:
            return 0.
        level=self.ctx.stress[i] if self.opt.warning else 0
        if self.opt.learn and self.ctx.penalty[i,j]>.11 and (not self.opt.confirmation or level>0):
            w*=.8
        if self.opt.risk_budget and self.base.regime[i]<0:
            w*=.75
        return w*(1-(0.,.18,.6)[level]*self.opt.throttle)

    def diversify(self,i,j,held):
        if not self.opt.correlation:
            return 1.
        discount=self.ctx.correlation.factor(i,j,held)
        if self.opt.confirmation and self.ctx.stress[i]==0 and discount>0:
            return 1.
        return discount

    def exit(self,i,j,pos,equity):
        # All existing stops have priority. The remaining lot also has its own trailing floor.
        reason=self.base.exit(i,j,pos,equity)
        if not reason and pos.stage and pos.remaining_basis>0:
            residual=(equity-pos.proceeds)/pos.remaining_basis
            stop,trail=thresholds(pos.initial_atr)
            if residual<=max(1-stop,pos.residual_peak*(1-trail)):
                return 'remaining_trail'
        return reason

    def scale(self,i,j,pos,half):
        if not self.opt.scale or pos.stage>=2 or pos.remaining_basis<=0:
            return 0.
        gain=pos.qty*pos.mark*(1-half)/pos.remaining_basis-1
        stress=self.ctx.stress[i] if self.opt.warning else 0
        trigger=(max(.35,11*pos.initial_atr) if pos.stage==0 else max(.80,22*pos.initial_atr))
        if self.opt.confirmation:
            # Keep mature winners unless price and market weakness agree.
            pullback=1-(gain+1)/pos.residual_peak
            if stress<1 or (stress<2 and pullback<.075):
                return 0.
        if self.opt.protect_trend:
            trigger*=1.6
            if self.base.regime[i]>0 and not stress:
                return 0.
        if stress==2:
            trigger*=.72
        if self.opt.retrace and stress<2:
            draw=1-(gain+1)/pos.residual_peak
            if draw<min(.07,max(.025,1.5*pos.initial_atr)):
                return 0.
        if gain<trigger:
            return 0.
        fraction=self.opt.scale*(1.5 if pos.stage else 1.)
        return float(math.floor(min(pos.qty-1,pos.qty*fraction))) if pos.qty>=2 else 0.


def variant(base,legacy,x,ctx,opt):
    ranks=[]
    for i,ids in enumerate(base.order['industry']):
        if len(ids)==0 or opt.shift==0:
            ranks.append(ids)
            continue
        s=np.zeros(len(ids))
        if opt.routing:
            if ctx.stress[i]==2 and opt.warning:
                s-=np.clip(x[i,ids,5]*180,0,14)
            elif legacy.regime[i]>0:
                s+=np.clip(x[i,ids,2]*22,-7,7)
            elif legacy.regime[i]<0:
                s-=np.clip(x[i,ids,4]*260,0,10)
            else:
                s-=np.clip(x[i,ids,1]*32,-5,5)
        if opt.rotation:
            s+=48*ctx.inflow[i,ids]
        if opt.fundamental:
            s+=12*ctx.quality[i,ids]
        if opt.learn:
            s-=35*ctx.penalty[i,ids]
        capacity=base.adv[i,ids]*base.p.bars[i,ids,4]*CORE['participation']
        adequacy=np.clip(capacity/(CORE['capital_irr']*CORE['position_weight']),.1,1.)
        if opt.confirmation:
            # Reorder entries only when several independent filters support the change.
            s=np.where(np.abs(s)>=6.,s,0.)
        score=-np.arange(len(ids))+opt.shift*s+opt.liquidity*np.log(adequacy)
        ranks.append(ids[np.argsort(-score,kind='stable')])
    return replace(base,order={**base.order,'industry':ranks}),Control(legacy,ctx,opt)
