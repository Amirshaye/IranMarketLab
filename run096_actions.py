"""RC9 audit runner. Use --terms only for manually reviewed Codal HTML pairs."""
from run096_start import (Path,SimpleNamespace,replace,np,json,Counter,collect,choose,route,
    evaluate_all,screening,per_security,CORE,load_report,independent,view,metrics,LATE_REVISION,
    LATE_TIME,evaluate,scenarios,revise,continuity,Capacity,fixed_terminal,setup,mc100,scan,
    windows,aggregate)
from reconciliation096 import reconcile,held_events
import argparse
from issuer096 import alternate_cases

def replay(m,g,start,events):
    log=[]
    t=evaluate(m,g,start=start,action_log=log,trace=True,**scenarios()['combined'])
    if len(log)!=t['reference_events']:raise ValueError('Missing action record')
    raw=evaluate(m,g,start=start,basis='matched',lag=1,cost=.025,trace=True)
    if raw['path'][:-1]!=t['path'][:-1]:raise ValueError('Terminal charge leaked into execution')
    fixed=fixed_terminal(raw['path'],(1+t['return'])/(1+raw['return'])-1)
    ledger=held_events(log,events)
    unresolved=[x for x in ledger if not x['synthetic_reinvestment']]
    return dict(flat_pauses=t['flat_entry_pauses'],resumed=t['entry_restarts'],result=metrics(t),events=len(log),unmatched=len(unresolved),circuits=t['circuit_activations'],
        largest_unmatched=sorted(unresolved,key=lambda x:-abs(x['price_gap_irr']))[:4],
        claims=sum('reviewed_claim' in x for x in ledger),stress_mc=fixed),ledger


def sensitivity(p,model,ledger,events,original):
    """Reset exactly one accounting flag at a time. Never feed rankings or parameter choice."""
    by_key={(str(e['ins_code']),e['on']):(i,j,e) for (i,j),e in events.items()}
    m,g=setup(p,model,'2025',('brake',0))
    result=[]
    for x in ledger:
        if x['synthetic_reinvestment']:continue
        i,j,event=by_key[x['code'],x['day']]
        changed=m.matched.copy()
        changed[i,j]=True
        t=evaluate(replace(m,matched=changed),g,start='2025',**scenarios()['combined'])
        result.append(dict(symbol=x['symbol'],day=x['day'],code=x['code'],raw=event['raw'],
            reference=event['reference'],static_share_ratio=event['share_count_ratio'],
            notices=event['notices'],return_delta=t['return']-original['return'],
            drawdown_delta=t['drawdown']-original['drawdown'],circuits=t['circuit_activations']))
    return sorted(result,key=lambda r:-abs(r['return_delta']))

def run(folder,dest,terms=None):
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
    rc4=continuity(revise(model,alt,guard,4),120,5,guard)
    pair=(rc4,Capacity(guard,0))
    if rc4.order['renewal'] is not model.order['renewal']:raise ValueError('Renewal changed')
    saved=json.loads((Path(__file__).parent/'examples/cold-start-096.json').read_text(encoding='utf-8'))
    if saved['snapshot']!=snap:raise ValueError('Must use RC7 snapshot')
    events,chain,shares,stats=reconcile(z,args,depth,terms)
    support=np.zeros_like(z.matched)
    ratio=rc4.factor.copy()
    supported=[]
    for (i,j),e in events.items():
        if e['share_evidence'] and not (z.matched[i,j] or chain[i,j]):
            support[i,j]=True
            ratio[i,j]=e['share_count_ratio']
            supported.append(e)
    print('SUPPORTED8 '+json.dumps(supported,ensure_ascii=False))
    modes={'rc7':z.matched,'rc8':z.matched|chain,'share_sensitivity':z.matched|chain|shares,'static_sensitivity':z.matched|chain|support,
           'all_reference_sensitivity':np.ones_like(z.matched,dtype=bool)}
    records=json.loads((Path(__file__).parent/'examples/capital-sources-096.json').read_text(encoding='utf-8'))
    linked,alternate=alternate_cases(replace(rc4,matched=modes['rc8']),events,records)
    modes.update({k:v[0] for k,v in alternate.items()})
    print('COVERAGE9',stats,flush=True)
    audit={};cases={};summary={}
    for name,mask in modes.items():
        factors=alternate[name][1] if name in alternate else ratio if name=='static_sensitivity' else rc4.factor
        p=(replace(rc4,matched=mask,factor=factors),pair[1])
        cases[name]={};audit[name]={};summary[name]={}
        for start,k in [('2023','combined'),('2025','temporal_stress')]:
            m,g=setup(p,model,start,('brake',0))
            case,ledger=replay(m,g,start,events)
            if name=='rc7' and case['result']!=saved['models']['rc7'][k]:raise ValueError('Original replay differs')
            cases[name][start]=case
            audit[name][start]=ledger
            v=case['result']
            summary[name][start]=[v['return'],v['drawdown'],case['events'],case['unmatched'],case['stress_mc']['loss_share']]
        if name in ('rc8','issuer','press','combined'):
            fixed_name=name+'_recovery'
            cases[fixed_name]={};audit[fixed_name]={};summary[fixed_name]={}
            for start in ('2023','2025'):
                m,g=setup(p,model,start,('brake',0))
                g.recover_flat=True
                case,ledger=replay(m,g,start,events)
                cases[fixed_name][start]=case
                audit[fixed_name][start]=ledger
                v=case['result']
                summary[fixed_name][start]=[v['return'],v['drawdown'],case['flat_pauses'],case['resumed'],case['stress_mc']['loss_share']]
            print('PAIR9 '+json.dumps([name,cases[name],cases[fixed_name]],ensure_ascii=False))
    m=replace(rc4,matched=modes['rc8'])
    p=m,pair[1]
    saved8=json.loads((Path(__file__).parent/'examples/reconciliation-096.json').read_text(encoding='utf-8'))
    for year in ('2023','2025'):
        if cases['rc8'][year]['result']!=saved8['stress']['rc8'][year]['result']:raise ValueError('RC8 changed')
    isolated=sensitivity(p,model,audit['rc8']['2025'],events,cases['rc8']['2025']['result'])
    if len(isolated)!=cases['rc8']['2025']['unmatched']:raise ValueError('Incomplete sensitivity')
    print('SENSITIVITY8 '+json.dumps(isolated,ensure_ascii=False))
    normal,g=setup(p,model,'2023',('brake',0))
    g.recover_flat=True
    t=evaluate(normal,g,trace=True)
    mc=mc100(t['path'])
    if mc!=saved['models']['rc7']['mc'] or metrics(t)!=saved['models']['rc7']['base']:
        raise ValueError('Unchanged reference accounting regressed')
    strict=evaluate(*setup(p,model,min(depth),('brake',0)),books=depth,start=min(depth),strict=True)
    if strict['entries']:raise ValueError('Strict fill')
    restarts={}
    for h in (120,240):
        rows=scan(p,model,('recovery',0),windows(z.p.days,'2025','2026-12-29',h))
        restarts[h]=aggregate(rows)
        audit[str(h)]=rows
    rows=screening(normal)
    per_security(normal,rows,'industry',240,core=True,overlay=g)
    if len(set(r['ins_code'] for r in rows))!=799 or [r['ins_code'] for r in rows]!=[r['ins_code'] for r in old['per_security']]:
        raise ValueError('Universe changed')
    states=dict(Counter(r['core_isolated']['status'] for r in rows))
    result=dict(retrospective=linked,static_sensitivity_events=supported,single_event_sensitivity=isolated,version='0.9.6-rc9',snapshot=snap,decision='ABSTAIN',promoted=False,
        events=stats,universe=states,stress=cases,normal=metrics(t),mc=mc,restarts=restarts)
    dest.mkdir(exist_ok=True,parents=True)
    for name,obj in [('summary',result),('audit',dict(result,events_detail=list(events.values()),per_security=rows,ledgers=audit))]:
        (dest/(name+'.json')).write_text(json.dumps(obj,ensure_ascii=False,allow_nan=False,indent=2),encoding='utf-8')
    print('RESTART9 '+json.dumps(restarts))
    print('RESULT098 '+json.dumps(dict(events=stats,cases=summary,universe=states,
          alternate=linked),ensure_ascii=False))

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('inputs',type=Path)
    parser.add_argument('results',type=Path)
    parser.add_argument('--terms',type=Path)
    a=parser.parse_args()
    run(a.inputs,a.results,a.terms)
