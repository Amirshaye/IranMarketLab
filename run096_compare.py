"""RC15. Side-by-side controls with identical adjustments, dates, fees and order timing."""
from pathlib import Path
from dataclasses import replace
from collections import Counter
import json,sys
import numpy as np
from run096_start import (SimpleNamespace,LATE_REVISION,LATE_TIME,load_report,collect,
    choose,route,evaluate_all,CORE,view,independent,continuity,revise,Capacity,
    setup,metrics,evaluate,scenarios,windows,aggregate,fixed_terminal,mc100,screening,
    per_security,differences,score)
from reconciliation096 import reconcile
from issuer096 import alternate_cases

def controls(guard,x):
    # All inputs are known by the prior close. No future membership or adjusted outcome.
    stressed=(guard.ctx.stress>0)|(guard.base.regime<0)
    vol=np.nan_to_num(x[:,:,5],nan=.04)
    downside=np.nan_to_num(x[:,:,4],nan=.025)
    accelerated=np.nan_to_num(x[:,:,1]-.25*x[:,:,2])
    return dict(
        volatility=np.clip(.035/np.maximum(vol,.001),.75,1.),
        downside=np.clip(.018/np.maximum(downside,.001),.75,1.),
        stretched=np.where((accelerated>.04)|(x[:,:,2]>.20),.85,1.),
        warning=np.broadcast_to(np.where(stressed,.85,1.)[:,None],vol.shape),
        overlap=np.where(((vol>.035).astype(int)+(downside>.018)+(accelerated>.04)+stressed[:,None])>=2,.80,1.),
        rejection=np.where((x[:,:,7]<.35)&(x[:,:,6]>1.5),.8,1.))

def restricted(model,revised,active):
    if len(active)!=len(model.order['industry']):raise ValueError('Misaligned sessions')
    return replace(model,order={**model.order,'industry':[
        ranks if active[i] else model.order['industry'][i]
        for i,ranks in enumerate(revised.order['industry'])]})

def gap_cost(factors,window,threshold,fade):
    # Log-distance handles increases and decreases symmetrically. No centered windows.
    last=np.full(factors.shape[1],-window,dtype=np.int32)
    result=np.zeros_like(factors,dtype=np.float32)
    for i,f in enumerate(factors):
        hit=(f>1+threshold)|(f<1/(1+threshold))
        last[hit]=i
        age=i-last
        result[i]=np.maximum(0.,1-age/window) if fade else age<window
    return result

def penalize(m,guard,cost,strength):
    ranks=[]
    for i,ids in enumerate(m.order['industry']):
        if guard.ctx.stress[i] or guard.base.regime[i]<0:
            ranks.append(ids)
            continue
        scores=np.arange(len(ids))+strength*cost[i,ids]
        ranks.append(ids[np.argsort(scores,kind='stable')])
    return replace(m,order={**m.order,'industry':ranks})

def variants(model,guard,alt,x):
    limited=revise(model,alt,guard,4)
    previous=continuity(limited,120,5,guard)
    _,g=setup((previous,Capacity(guard,0)),model,'2023',('recovery',0))
    result={'baseline':(model,guard),'rc9':(previous,g)}
    # Retrospective tests on startup concentration. No event or calendar overrides.
    for window,threshold in ((60,.05),(120,.10)):
        cost=gap_cost(model.factor,window,threshold,True)
        m=penalize(limited,guard,cost,5)
        prefix=f'w{window}_g{int(100*threshold)}'
        result[prefix]=(m,guard)
        result[prefix+'_brake']=(m,g)
        for span in (5,20):
            for cut in (.05,.10,.20):
                for use_pause in (False,True):
                    lim=Capacity(guard,0)
                    if use_pause:
                        lim.entry_drawdown=CORE['circuit']*2/3
                        lim.recover_flat=True
                    lim.startup=(span,cut)
                    key=f'{prefix}_days{span}_cut{int(100*cut)}_pause{int(use_pause)}'
                    result[key]=(m,lim)
    if not all(m.order['renewal'] is model.order['renewal'] and m.factor is model.factor
               for m,_ in result.values()):raise ValueError('Exit or accounting change')
    return result

def panel(pair,spans):
    rows=[]
    for start,end in spans:
        r=dict(start=start,end=end)
        for k,kw in [('normal',{}),('stress',scenarios()['combined'])]:
            v=evaluate(*pair,start=start,end=end,**kw)
            r[k]=[v['return'],v['drawdown'],v['circuit_activations'],v['entries']]
        rows.append(r)
    return rows

def sections(pair):
    results={}
    for start in ('2023','2025'):
        for k,kw in [('normal',{}),('stress',scenarios()['combined'])]:
            v=evaluate(*pair,start=start,**kw)
            results[start+'_'+k]=[v['return'],v['drawdown'],v['realized_including_partial_irr']]
    return results

def beats(ref,new):
    return {k:new[k][0]>v[0] and new[k][1]>=v[1] for k,v in ref.items()}

def evidence_panel(pair,events,archived,records):
    m,g=pair
    adjusted=replace(m,matched=archived)
    linked,alternate=alternate_cases(adjusted,events,records)
    scenarios_by_source={'chain':(archived,m.factor),**alternate}
    return {key:sections((replace(m,matched=mask,factor=factors),g))
            for key,(mask,factors) in scenarios_by_source.items()}

def full_test(pair,depth,ref):
    m,g=pair
    result,t=evaluate_all(m,g,depth)
    a=view(result)
    if a['mc']['paths']!=100000 or result['stress']['strict']['entries']:raise ValueError('Replay failed')
    stress={}
    for start in ('2023','2025'):
        raw=evaluate(m,g,start=start,trace=True,basis='matched',lag=1,cost=.025)
        end=a['combined' if start=='2023' else 'temporal_stress']['return']
        shock=min(0.,(1+end)/(1+raw['return'])-1)
        if abs(.2*raw['open_value_fraction']+shock)>1e-8:raise ValueError('Liquidation cost mismatch')
        stress[start]=fixed_terminal(raw['path'],shock)
    return dict(metrics=a,mc_stress=stress,paired=differences(ref,t)['paired'],
        closed_book_irr=result['stress']['two_snapshots']['closed_pnl_irr'],
        strict_entries=result['stress']['strict']['entries'])

def research_checks(base,data,coverage):
    m=data['metrics']
    return dict(holdout_gain=m['temporal']['return']>base['temporal']['return'],
        holdout_risk=m['temporal']['drawdown']>=base['temporal']['drawdown'],
        stress_gain=m['temporal_stress']['return']>base['temporal_stress']['return'],
        stress_risk=m['temporal_stress']['drawdown']>=base['temporal_stress']['drawdown'],
        paired_positive=data['paired']['interval95_bp'][0]>0,
        book_positive=data['closed_book_irr']>0,independent_forward=False,
        original_action_complete=coverage['events']>0 and coverage['documented']==coverage['events'])

def run(folder,dest):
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
    if snap['as_of']!=stamp or snap['revision']!=revision or snap['ids']!=799 or sum(snap['counts'].values())!=799:
        raise ValueError('Unexpected coverage or timestamp')
    alt=independent(model,x)
    if alt.order['renewal'] is not model.order['renewal']:raise ValueError('Renewal changed')
    baseline=view(ref)
    prior=json.loads((Path(__file__).parent/'examples/comparison-095.json').read_text(encoding='utf-8'))['experiments']
    if baseline!=prior['baseline']:raise ValueError('Reference mismatch')
    events,chain,_,coverage=reconcile(z,args,depth)
    records=json.loads((Path(__file__).parent/'examples/capital-sources-096.json').read_text(encoding='utf-8'))
    models=variants(model,guard,alt,x)
    train=windows(z.p.days,'2023','2024-12-31',120,40)+windows(z.p.days,'2023','2024-12-31',240,40)
    development={name:panel(pair,train) for name,pair in models.items()}
    scores={name:score(rows,development['baseline']) for name,rows in development.items()}
    selected=max((k for k in scores if k not in ('baseline','rc9')),key=scores.get)
    print('SELECT10',selected,scores,flush=True)
    daily={name:sections(pair) for name,pair in models.items()}
    checks={k:beats(daily['baseline'],v) for k,v in daily.items()}
    print('PANEL10 '+json.dumps(daily),flush=True)
    # Full-period winners are explicitly exploratory and are never substituted for selection.
    finalists=list(dict.fromkeys(['baseline','rc9',selected,'w120_g10','w60_g5']+[k for k,passed in checks.items() if all(passed.values())]))
    summary={};details={};evidence={}
    for name in finalists:
        pair=models[name]
        data=full_test(pair,depth,ref_trace)
        data['research_checks']=research_checks(baseline,data,coverage)
        if name=='baseline' and data['metrics']!=baseline:raise ValueError('Baseline mismatch')
        evidence[name]=evidence_panel(pair,events,z.matched|chain,records)
        data['windows']={}
        details[name]={}
        for h in (120,240):
            rows=panel(pair,windows(z.p.days,'2025','2026-12-29',h))
            details[name][h]=rows
            v=aggregate(rows)
            for k in ('normal','stress'):
                v[k]['joint_wins']=sum(a[k][0]>b[k][0] and a[k][1]>=b[k][1]
                    for a,b in zip(rows,details['baseline'][h]))
            data['windows'][h]=v
        if name!='baseline':
            rows=screening(pair[0])
            per_security(pair[0],rows,'industry',240,core=True,overlay=pair[1])
            if len(set(r['ins_code'] for r in rows))!=799 or [r['ins_code'] for r in rows]!=[r['ins_code'] for r in old['per_security']]:
                raise ValueError('Universe changed')
            data['coverage']=dict(Counter(r['core_isolated']['status'] for r in rows))
            details[name]['per_security']=rows
        summary[name]=data
        print('MODEL10 '+json.dumps([name,data,evidence[name]],allow_nan=False),flush=True)
    report=dict(version='0.9.6-rc15',snapshot=snap,decision='ABSTAIN',promoted=False,
        reference_version='0.9.2',original_actions=coverage,development_scores=scores,selected=selected,main=daily,criteria=checks,models=summary,alternative=evidence)
    dest.mkdir(exist_ok=True,parents=True)
    for name,obj in [('summary',report),('audit',dict(report,detail=details,development=development))]:
        (dest/(name+'.json')).write_text(json.dumps(obj,ensure_ascii=False,allow_nan=False,indent=2),encoding='utf-8')
    print('SUMMARY10 '+json.dumps([scores,selected,checks]))

if __name__=='__main__':run(Path(sys.argv[1]),Path(sys.argv[2]))
