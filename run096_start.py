"""0.9.6 RC5. Compare actual cold starts on equal horizons. Never route orders."""
from collections import Counter
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
import json,sys
import numpy as np
from run096 import (collect,choose,route,evaluate_all,screening,per_security,CORE,
    load_report,differences,independent,view,metrics,improved,LATE_REVISION,LATE_TIME,
    evaluate,scenarios,revise,continuity,Capacity,fixed_terminal,attribution,mc100)
from universe_research import summarize

class Ramp(Capacity):
    """Limit entry budget from the preceding close. No forced deleveraging."""
    def __init__(self,parent,first,sessions):
        super().__init__(parent,0.)
        self.first=first
        self.sessions=sessions
    def target(self,i):
        ceiling=self.parent.target(i)
        if not self.sessions:return ceiling
        fraction=min(1.,max(0.,(i-self.first+2)/self.sessions))
        return min(ceiling,CORE['target_exposure']*fraction)

def setup(pair,anchor,start,rule):
    m,g=pair
    first=int(np.searchsorted(m.p.days,start))
    ramp,warm=rule
    if warm:
        ranks=m.order['industry'].copy()
        lo=max(0,first-1)
        ranks[lo:lo+warm]=anchor.order['industry'][lo:lo+warm]
        m=replace(m,order={**m.order,'industry':ranks})
    return m,Ramp(g,first,ramp)

def windows(days,start,end,horizon,stride=20):
    if horizon<=0 or stride<=0:raise ValueError('Bad window')
    inside=days[(days>=start)&(days<=end)]
    return [(str(inside[i]),str(inside[i+horizon-1])) for i in range(0,len(inside)-horizon+1,stride)]

def scan(pair,anchor,rule,spans):
    rows=[]
    for a,b in spans:
        m,g=setup(pair,anchor,a,rule)
        row=dict(start=a,end=b)
        for k,kw in [('normal',{}),('stress',scenarios()['combined'])]:
            t=evaluate(m,g,start=a,end=b,**kw)
            row[k]=[t['return'],t['drawdown'],t['circuit_activations'],t['entries']]
        rows.append(row)
    return rows

def aggregate(rows):
    if not rows:raise ValueError('No windows')
    out={}
    for key in ('normal','stress'):
        r,d,c,n=np.array([x[key] for x in rows]).T
        out[key]=dict(count=len(rows),median=float(np.median(r)),p10=float(np.percentile(r,10)),
            worst=float(min(r)),worst_dd=float(min(d)),median_dd=float(np.median(d)),
            losses=int(sum(r<0)),circuits=int(sum(c>0)))
    return out

def score(rows,ref):
    # Fixed weights and pairing by start. No 2025 or 2026 observations in selection.
    if [(x['start'],x['end']) for x in rows]!=[(x['start'],x['end']) for x in ref]:
        raise ValueError('Unpaired windows')
    delta=[]
    for a,b in zip(rows,ref):
        delta.append(sum(w*(np.log1p(a[k][0])-np.log1p(b[k][0])+1.5*(a[k][1]-b[k][1]))
                     for k,w in [('normal',.4),('stress',.6)]))
    return float(.5*np.mean(delta)+.5*np.percentile(delta,25))

def experiment(pair,anchor,rule,depth):
    m,g=setup(pair,anchor,'2023',rule)
    # Re-anchor every restart including the two book snapshots.
    result,trace=evaluate_all(m,g,depth)
    for key,kw in scenarios().items():
        result['holdout'][key]=evaluate(*setup(pair,anchor,'2025',rule),start='2025',**kw)
    for strict,k in [(True,'strict'),(False,'two_snapshots')]:
        result['stress'][k]=evaluate(*setup(pair,anchor,min(depth),rule),books=depth,start=min(depth),strict=strict)
    if result['stress']['strict']['entries'] or result['mc']['paths']!=100000:raise ValueError('Replay failed')
    return view(result),trace

def episode(pair,anchor,rule,start):
    m,g=setup(pair,anchor,start,rule)
    t=evaluate(m,g,start=start,trace=True,**scenarios()['combined'])
    days=m.p.days[m.p.days>=start]
    first=int(np.searchsorted(m.p.days,start))
    early=[v for v in t['ledger'] if v[0]<first+20]
    nav=np.r_[1.,np.cumprod(1+np.array(t['path']))]
    low=int(np.argmin(nav/np.maximum.accumulate(nav)))
    high=int(np.argmax(nav[:low+1]))
    def date(i):return str(days[i-1]) if i else 'initial'
    return t,dict(peak=date(high),trough=date(low),circuit=t['circuit_activations'],
        closed_first20=len(early),pnl_first20_closed=round(sum(float(x[3]) for x in early),2),
        closed_all=round(sum(float(x[3]) for x in t['ledger']),2),
        exits=t['exits'],exposure_first20=float(np.mean(t['exposure'][:20])),
        matched=t['matched_events'],events=t['reference_events'])

def compare(rows,base):
    score(rows,base)
    return {k:dict(higher=sum(a[k][0]>b[k][0] for a,b in zip(rows,base)),
                   lower_dd=sum(a[k][1]>b[k][1] for a,b in zip(rows,base)),
                   joint=sum(a[k][0]>b[k][0] and a[k][1]>=b[k][1] for a,b in zip(rows,base)))
            for k in ('normal','stress')}

def run(folder,dest,late=True):
    revision,stamp=(LATE_REVISION,LATE_TIME)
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
    rc4=continuity(revise(model,alt,guard,4),120,5,guard)
    pair=(rc4,Capacity(guard,0))
    if rc4.order['renewal'] is not model.order['renewal']:raise ValueError('Renewal changed')
    train=windows(z.p.days,'2023','2024-12-31',120)+windows(z.p.days,'2023','2024-12-31',240)
    rules=[(5,0),(10,0),(20,0),(0,20),(10,20),(20,20)]
    base_train=scan(pair,model,(0,0),train)
    training={rule:scan(pair,model,rule,train) for rule in rules}
    scores={rule:score(rows,base_train) for rule,rows in training.items()}
    rule=max(scores,key=scores.get)
    print('TRAIN_START',rule,scores,flush=True)
    groups={'baseline':((model,guard),(0,0)),'rc4':(pair,(0,0)),'rc5':(pair,rule)}
    summaries={};episodes={};details={};fixed={};carry={};deltas={};restart={}
    old4=json.loads((Path(__file__).parent/'examples/comparison-096.json').read_text(encoding='utf-8'))
    for key,(p,opt) in groups.items():
        if key=='baseline':v,trace=baseline,ref_trace
        else:v,trace=experiment(p,model,opt,depth)
        if key=='rc4' and v!=old4['candidate']:raise ValueError('RC4 mismatch')
        summaries[key]=v
        whole,_=episode(p,model,opt,'2023')
        cold,episodes[key]=episode(p,model,opt,'2025')
        if metrics(cold)!=v['temporal_stress'] or metrics(whole)!=v['combined']:raise ValueError('Episode changed')
        # Same interval, inherited positions vs an empty account.
        tail=whole['path'][-len(cold['path']):]
        c=summarize(tail)
        carry[key]=[c['return'],c['drawdown']]
        if key=='baseline':anchor=cold
        else:deltas[key]=attribution(z,anchor,cold)
        raw=evaluate(*setup(p,model,'2023',opt),trace=True,basis='matched',cost=.025,lag=1)
        if raw['path'][:-1]!=whole['path'][:-1]:raise ValueError('Terminal leakage')
        fixed[key]=fixed_terminal(raw['path'],(1+whole['return'])/(1+raw['return'])-1)
        details[key]={};restart[key]={}
        for h in (120,240):
            spans=windows(z.p.days,'2025','2026-12-29',h)
            rows=scan(p,model,opt,spans)
            details[key][h]=rows
            restart[key][h]=aggregate(rows)
            restart[key][h]['paired']=compare(rows,details['baseline'][h])
        if key=='rc5':paired=differences(ref_trace,trace)
    print('COLD_START',json.dumps(restart),flush=True)
    m,g=setup(pair,model,'2023',rule)
    rows=screening(m)
    per_security(m,rows,'industry',240,core=True,overlay=g)
    if len(set(r['ins_code'] for r in rows))!=799 or [r['ins_code'] for r in rows]!=[r['ins_code'] for r in old['per_security']]:
        raise ValueError('Universe mismatch')
    statuses=dict(Counter(r['core_isolated']['status'] for r in rows))
    gates=improved(baseline,summaries['rc5'])
    gates.update(positive_training=scores[rule]>0,paired_positive=paired['paired']['interval95_bp'][0]>0,
        mc_loss=v['mc']['loss_share']<=baseline['mc']['loss_share'],
        fixed_loss=fixed['rc5']['loss_share']<=fixed['baseline']['loss_share'],
        book_realized_positive=v['book']['realized_including_partial_irr']>0,independent_forward=False)
    for h in (120,240):
        for k in ('normal','stress'):
            a,b=restart['baseline'][h][k],restart['rc5'][h][k]
            gates[f'{k}_{h}']=b['median']>a['median'] and b['p10']>=a['p10'] and b['worst_dd']>=a['worst_dd']
    summary=dict(version='0.9.6-rc5',decision='ABSTAIN',promoted=False,snapshot=snap,
        rule=rule,training_scores={str(k):v for k,v in scores.items()},checks=gates,
        models=summaries,coverage=statuses,paired=paired['paired'],carry=carry,episodes=episodes,
        fixed=fixed,restarts=restart,delta=deltas)
    dest.mkdir(exist_ok=True,parents=True)
    for name,obj in [('summary',summary),('audit',dict(summary,per_security=rows,windows=details,
            training={str(k):v for k,v in training.items()},control_train=base_train))]:
        (dest/(name+'.json')).write_text(json.dumps(obj,ensure_ascii=False,allow_nan=False,indent=2),encoding='utf-8')
    print('START096 '+json.dumps(summary,allow_nan=False,ensure_ascii=False))

if __name__=='__main__':run(Path(sys.argv[1]),Path(sys.argv[2]))
