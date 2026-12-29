"""0.9.3 research candidate. Adjust new entries only. Never route broker orders."""
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
import json, math, sys
import numpy as np
from run092 import collect, choose, route, evaluate_all, EXPECTED, REVISION
from selection080 import evaluate, scenarios
from universe_research import rolling_sum, screening, per_security, CORE
from review090 import load_report
from strategy090 import Guard

def liquidity(z):
    # At close t: only trailing data. Missing/halted sessions count against liquidity.
    a=z.p.bars
    active=z.trade & (a[:,:,1]>a[:,:,2]) & (np.abs(z.factor-1)<1e-8)
    fraction=rolling_sum(active,20)/20.
    capacity=np.where(active,a[:,:,4]*a[:,:,6]*CORE['participation'],0.)
    ratio=rolling_sum(capacity,20)/(20*CORE['capital_irr']*CORE['position_weight'])
    return np.minimum(fraction,np.clip(ratio,0.,1.))

class EntryGuard(Guard):
    def __init__(self,parent,liq,cut):
        if not math.isfinite(cut) or not 0<=cut<=.5:raise ValueError('Unsafe cut')
        super().__init__(parent,parent.profile,parent.score)
        self.liq,self.cut=liq,cut
    def weight(self,i,j):
        w=super().weight(i,j)
        value=self.liq[i,j]
        if not np.isfinite(value):return 0.
        stress=self.ctx.stress[i]
        penalty=(stress/2)*(.5+.5*(1-value))
        return w*(1-self.cut*penalty)

def variant(model,guard,liq,shift,cut):
    if not math.isfinite(shift) or shift<0 or shift>12:raise ValueError('Invalid rank shift')
    order=[]
    for i,ids in enumerate(model.order['industry']):
        score=-np.arange(len(ids))+shift*np.nan_to_num(liq[i,ids],nan=0.)
        order.append(ids[np.argsort(-score,kind='stable')])
    return replace(model,order={**model.order,'industry':order}),EntryGuard(guard,liq,cut)

def development(model,guard):
    rows=[]
    for start,end in [('2023-01-01','2023-12-31'),('2024-01-01','2024-12-31')]:
        for name,kw in scenarios().items():
            a=evaluate(model,guard,start=start,end=end,**kw)
            rows.append(dict(year=start[:4],case=name,net=a['return'],dd=a['drawdown'],entries=a['entries']))
    scores=[math.log1p(a['net'])+1.5*a['dd'] for a in rows]
    return .5*min(scores)+.5*sum(scores)/len(scores),rows

def metrics(result):
    return {k:result[k] for k in ('return','drawdown','completed','open_positions','win_rate','realized_including_partial_irr','unrealized_irr')}

def run(folder,dest):
    old=load_report(Path(__file__).parent/'examples/market-report-v0.9.2.json')
    args=SimpleNamespace(sqlite=folder/'tse.sqlite',prior=folder/'prior.zip',morning=folder/'morning.zip',
        latest=folder/'latest.zip',monthly=folder/'core.db',filings=folder/'statements',workers=3,
        revision=REVISION,as_of=EXPECTED,previous_day='2026-12-28')
    z,base,legacy,previous,lim,x,pred,cal,books,depth,*_=collect(args)
    profile,_=choose(previous,lim,x,pred)
    model,guard=route(previous,lim,x,pred,profile)
    ref,_=evaluate_all(model,guard,depth)
    if ref['path']!=old['paths']['v090'] or ref['mc']!=old['comparison']['v090']['mc'] or CORE!=old['policy']:
        raise ValueError('0.9.2 replay changed')
    if z.p.stats['final_snapshot']!=old['snapshot']:raise ValueError('Snapshot mismatch')
    liq=liquidity(z)
    trials=[]
    for shift in (0.,):
        for cut in (.15,.30,.45):
            m,g=variant(model,guard,liq,shift,cut)
            score,rows=development(m,g)
            trials.append(dict(shift=shift,cut=cut,score=score,rows=rows))
    best=max(trials,key=lambda t:t['score'])
    m,g=variant(model,guard,liq,best['shift'],best['cut'])
    result,trace=evaluate_all(m,g,depth)
    rows=screening(m)
    per_security(m,rows,'industry',240,core=True,overlay=g)
    if len(rows)!=799 or [x['ins_code'] for x in rows]!=[x['ins_code'] for x in old['per_security']]:
        raise ValueError('Universe changed')
    if result['mc']['paths']!=100000 or result['stress']['strict']['entries']!=0:raise ValueError('Audit incomplete')
    def view(a):
        return dict(base=metrics(a['continuous']),combined=metrics(a['stress']['combined']),
            temporal=metrics(a['holdout']['base']),temporal_stress=metrics(a['holdout']['combined']),
            book=metrics(a['stress']['two_snapshots']),mc=a['mc'])
    a,b=view(ref),view(result)
    gates={k:b[k]['return']>a[k]['return'] and b[k]['drawdown']>=a[k]['drawdown'] for k in ('base','combined','temporal','temporal_stress')}
    gates['book_realized_positive']=b['book']['realized_including_partial_irr']>0
    gates['independent_forward']=False
    # Retain the incumbent automatically if any historical risk/return check fails.
    research_selection='candidate' if all(gates[k] for k in ('base','combined','temporal','temporal_stress')) and gates['book_realized_positive'] else 'baseline'
    summary=dict(research_selection=research_selection,version='0.9.3-rc2',status='RESEARCH_ONLY_NO_TRADE',decision='ABSTAIN',promoted=False,
        snapshot=old['snapshot'],baseline=a,candidate=b,policy=CORE,checks=gates,parameters={k:best[k] for k in ('shift','cut')})
    dest.mkdir(exist_ok=True,parents=True)
    for name,obj in [('summary',summary),('audit',dict(summary,trials=trials,per_security=rows,details=result))]:
        (dest/(name+'.json')).write_text(json.dumps(obj,ensure_ascii=False,allow_nan=False,indent=2),encoding='utf-8')
    print('RESULT093 '+json.dumps(summary,ensure_ascii=False,allow_nan=False))
if __name__=='__main__':run(Path(sys.argv[1]),Path(sys.argv[2]))
