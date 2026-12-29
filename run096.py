"""0.9.6: bounded entry changes, unchanged exits, paired replay and stress attribution."""
from dataclasses import replace
from collections import defaultdict
from pathlib import Path
from types import SimpleNamespace
import json
import numpy as np
from run095 import (collect,choose,route,evaluate_all,screening,per_security,CORE,
                    load_report,Control,differences,independent,Basket,view,metrics,
                    improved,EXPECTED,REVISION)
from run092 import mc100
LATE_REVISION='028fa87ace356fac40459f3f4565223845955e82'
LATE_TIME='2026-12-29T23:55:47+03:30'
from selection080 import evaluate,scenarios

def bounded(ids,secondary,span):
    if not span or len(ids)<2:return ids
    index={int(j):r for r,j in enumerate(secondary)}
    displacement=np.array([index[int(j)] for j in ids])/max(1,len(ids)-1)
    return ids[np.argsort(np.arange(len(ids))+span*displacement,kind='stable')]

def revise(model,alt,guard,span):
    ranks=[ids if guard.ctx.stress[i] or guard.base.regime[i]<0 else
           bounded(ids,alt.order['industry'][i],span)
           for i,ids in enumerate(model.order['industry'])]
    return replace(model,order={**model.order,'industry':ranks})

class Capacity(Control):
    """Apply a minimum executable fraction without reducing desired order to pass."""
    def __init__(self,parent,fraction):
        super().__init__(parent.base,parent.ctx,parent.opt)
        self.parent=parent
        self.fraction=fraction
    def floor(self,i):
        return max(self.parent.floor(i),self.fraction)
    def weight(self,i,j):
        return self.parent.weight(i,j)
    def diversify(self,i,j,held):
        return self.parent.diversify(i,j,held)

def pnl(z,t):
    out=defaultdict(float)
    for _,j,_,_,amount,_ in t['sales']:out[str(z.p.ids[j])]+=float(amount)
    for h in t['holdings']:out[str(h['ins_code'])]+=h['unrealized_irr']
    if abs(sum(out.values())-t['realized_including_partial_irr']-t['unrealized_irr'])>1:
        raise ArithmeticError('Attribution mismatch')
    return out

def attribution(z,a,b):
    left,right=pnl(z,a),pnl(z,b)
    names=dict(zip(map(str,z.p.ids),map(str,z.p.names)))
    rows=sorted([(round(right[k]-left[k],2),k,names[k]) for k in sorted(set(left)|set(right))])
    return dict(worst=rows[:5],best=rows[-5:],net=round(sum(r[0] for r in rows),2),
                changed_plans=sum(p!=q for p,q in zip(a['orders'],b['orders'])),
                lost_ids=len(set(a['per_id'])-set(b['per_id'])),
                new_ids=len(set(b['per_id'])-set(a['per_id'])))

def stress(m,g):
    kw={}
    steps={}
    for name,change in [('base',{}),('matched',dict(basis='matched')),('cost',dict(cost=.025)),
                        ('delay',dict(lag=1)),('haircut',dict(terminal_haircut=.20))]:
        kw.update(change)
        t=evaluate(m,g,trace=True,**kw)
        steps[name]=[t['return'],t['drawdown'],t['entries'],t['realized_including_partial_irr'],t['unrealized_irr']]
    return steps,t

def confirmation(model,guard,span):
    # A request delayed one session must survive a second plan. Use yesterday only.
    ranks=[]
    prev={}
    for i,ids in enumerate(model.order['industry']):
        if not i or guard.ctx.stress[i] or guard.base.regime[i]<0:
            ranks.append(ids)
        else:
            penalty=np.array([min(1.,prev.get(int(j),20)/20.) for j in ids])
            ranks.append(ids[np.argsort(np.arange(len(ids))+span*penalty,kind='stable')])
        prev={int(j):r for r,j in enumerate(ids[:20])}
    return replace(model,order={**model.order,'industry':ranks})

def continuity(model,window,penalty,guard=None):
    # Filing availability is uncertain. Only use historical observed reference gaps.
    events=(np.abs(model.factor-1)>1e-8).astype(int)
    sums=np.cumsum(events,axis=0)
    sums[window:]-=sums[:-window].copy()
    ranks=[]
    for i,ids in enumerate(model.order['industry']):
        if guard is not None and (guard.ctx.stress[i] or guard.base.regime[i]<0):
            ranks.append(ids)
            continue
        score=np.arange(len(ids))+penalty*(sums[i,ids]>0)
        ranks.append(ids[np.argsort(score,kind='stable')])
    return replace(model,order={**model.order,'industry':ranks})

def fixed_terminal(path,terminal_return,seed=909):
    # Keep the write-down at maturity, never bootstrap a liquidation as a market day.
    if not -1<terminal_return<=0:raise ValueError('Bad terminal return')
    r=np.asarray(path,float)
    rng=np.random.default_rng(seed)
    losses=deep=0
    for _ in range(10):
        starts=rng.integers(len(r),size=(10000,12))
        ix=((starts[:,:,None]+np.arange(20))%len(r)).reshape(-1,240)
        wealth=np.cumprod(1+r[ix],axis=1)
        peaks=np.maximum(1,np.maximum.accumulate(wealth,axis=1))
        wealth[:,-1]*=1+terminal_return
        losses+=int((wealth[:,-1]<1).sum())
        deep+=int(((wealth/peaks-1).min(1)<-.1).sum())
    return dict(paths=100000,loss_share=losses/100000,dd_beyond_10_share=deep/100000,terminal_return=terminal_return)

def select(models):
    trials={}
    for label,(m,g) in models.items():
        trials[label]={k:metrics(evaluate(m,g,end='2024-12-31',**kw))
                       for k,kw in scenarios().items()}
    def score(label):
        diffs=[]
        for key,t in trials[label].items():
            b=trials['baseline'][key]
            diffs.append(np.log1p(t['return'])-np.log1p(b['return'])+
                         2*(t['drawdown']-b['drawdown'])+
                         .5*(t['realized_including_partial_irr']-b['realized_including_partial_irr'])/CORE['capital_irr'])
        return float(.5*np.mean(diffs)+.5*min(diffs))
    scores={k:score(k) for k in trials}
    return max((k for k in scores if k!='baseline'),key=scores.get),scores,trials

def run(folder,dest,late=False):
    revision,stamp=(LATE_REVISION,LATE_TIME) if late else (REVISION,EXPECTED)
    old=load_report(Path(__file__).parent/'examples/market-report-v0.9.2.json')
    args=SimpleNamespace(sqlite=folder/'tse.sqlite',prior=folder/'prior.zip',morning=folder/'morning.zip',
        latest=folder/'latest.zip',monthly=folder/'core.db',filings=folder/'statements',workers=3,
        revision=revision,as_of=stamp,previous_day='2026-12-28')
    z,base,legacy,previous,lim,x,pred,cal,books,depth,*_=collect(args)
    profile,_=choose(previous,lim,x,pred)
    model,guard=route(previous,lim,x,pred,profile)
    ref,ref_trace=evaluate_all(model,guard,depth)
    if ref['path']!=old['paths']['v090'] or ref['mc']!=old['comparison']['v090']['mc'] or CORE!=old['policy']:
        raise ValueError('0.9.2 replay changed')
    snap=z.p.stats['final_snapshot']
    if not late and snap!=old['snapshot']:raise ValueError('Snapshot mismatch')
    if snap['as_of']!=stamp or snap['revision']!=revision or snap['ids']!=799 or sum(snap['counts'].values())!=799:
        raise ValueError('Unexpected coverage or timestamp')
    ret=np.where(z.trade & (np.abs(z.factor-1)<1e-8),x[:,:,0],np.nan)
    alt=independent(model,x)
    if alt.order['renewal'] is not model.order['renewal']:raise ValueError('Renewal changed')
    baseline=view(ref)
    prior=json.loads((Path(__file__).parent/'examples/comparison-095.json').read_text(encoding='utf-8'))['experiments']
    if baseline!=prior['baseline']:raise ValueError('Reference mismatch')
    models={'baseline':(model,guard)}
    for span in (0,2,4,8):
        current=revise(model,alt,guard,span)
        if current.order['renewal'] is not model.order['renewal']:raise ValueError('Changed exit')
        for fraction in (0,.75,1.):
            if span or fraction:
                models[f's{span}f{fraction}']=(current,Capacity(guard,fraction))
    for span in (2,4,8):
        models['confirm'+str(span)]=(confirmation(model,guard,span),guard)
    conservative,_,_=select(models)
    for window in (60,120,240):
        for penalty in (2,5):
            for source in ('baseline','s4f0'):
                base_m,base_g=models[source]
                models[f'{source}_gap{window}_{penalty}']=(continuity(base_m,window,penalty,guard),base_g)
    label,scores,trials=select(models)
    print('TRAIN096',label,scores,flush=True)
    safe_m,safe_g=models[conservative]
    safe_result,safe_trace=evaluate_all(safe_m,safe_g,depth)
    safe=view(safe_result)
    safe_rows=screening(safe_m)
    per_security(safe_m,safe_rows,'industry',240,core=True,overlay=safe_g)
    if len({r['ins_code'] for r in safe_rows})!=799:raise ValueError('Coverage')
    m,g=models[label]
    result,trace=evaluate_all(m,g,depth)
    if result['mc']['paths']!=100000 or result['stress']['strict']['entries']!=0:raise ValueError('Invalid replay')
    candidate=view(result)
    paired=differences(ref_trace,trace)
    stairs={};changes={};stress_mc={};fixed={}
    for name,(mo,go) in [('baseline',(model,guard)),('signal_only',(alt,guard)),('tail_only',(model,Basket(guard,ret))),
                         ('full',(alt,Basket(guard,ret))),('conservative',(safe_m,safe_g)),('candidate',(m,g))]:
        stairs[name],t=stress(mo,go)
        expected=candidate if name=='candidate' else safe if name=='conservative' else prior[name]
        if metrics(t)!=expected['combined']:raise ValueError('Stress mismatch '+name)
        if name in ('candidate','baseline','full','conservative'):
            stress_mc[name]=mc100(t['path'])
            raw=evaluate(mo,go,trace=True,basis='matched',cost=.025,lag=1)
            if raw['path'][:-1]!=t['path'][:-1]:raise ValueError('Terminal leakage')
            fixed[name]=fixed_terminal(raw['path'],(1+t['return'])/(1+raw['return'])-1)
        if name=='baseline':anchor=t
        else:changes[name]=attribution(z,anchor,t)
    print('DIAG096',json.dumps([stairs,changes],ensure_ascii=False),flush=True)
    rows=screening(m)
    per_security(m,rows,'industry',240,core=True,overlay=g)
    if len(rows)!=799 or len(set(r['ins_code'] for r in rows))!=799 or [r['ins_code'] for r in rows]!=[r['ins_code'] for r in old['per_security']]:
        raise ValueError('Universe changed')
    gates=improved(baseline,candidate)
    gates.update(mc_loss=candidate['mc']['loss_share']<=baseline['mc']['loss_share'],
                 mc_drawdown=candidate['mc']['dd_beyond_10_share']<=baseline['mc']['dd_beyond_10_share'],
                 book_realized_positive=candidate['book']['realized_including_partial_irr']>0,
                 paired_positive=paired['paired']['interval95_bp'][0]>0,independent_forward=False)
    for key in ('loss_share','dd_beyond_10_share'):
        gates['stress_'+key]=stress_mc['candidate'][key]<=stress_mc['baseline'][key]
    gates['fixed_loss']=fixed['candidate']['loss_share']<=fixed['baseline']['loss_share']
    gates['fixed_drawdown']=fixed['candidate']['dd_beyond_10_share']<=fixed['baseline']['dd_beyond_10_share']
    summary=dict(conservative=safe,conservative_label=conservative,conservative_paired=differences(ref_trace,safe_trace),
        fixed_terminal=fixed,stress_mc=stress_mc,version='0.9.6-rc4',decision='ABSTAIN',promoted=False,snapshot=snap,selected=label,
        training_scores=scores,checks=gates,baseline=baseline,candidate=candidate,paired=paired,
        stress_steps=stairs,attribution=changes,coverage=len(rows))
    dest.mkdir(exist_ok=True,parents=True)
    for name,obj in [('summary',summary),('audit',dict(summary,conservative_rows=safe_rows,per_security=rows,details=result,training=trials))]:
        (dest/(name+'.json')).write_text(json.dumps(obj,ensure_ascii=False,allow_nan=False,indent=2),encoding='utf-8')
    print('STRESS096 '+json.dumps(stress_mc))
    print('RESULT096 '+json.dumps(summary,ensure_ascii=False,allow_nan=False))
if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument('folder',type=Path)
    parser.add_argument('dest',type=Path)
    parser.add_argument('--late',action='store_true')
    args=parser.parse_args()
    run(args.folder,args.dest,args.late)
