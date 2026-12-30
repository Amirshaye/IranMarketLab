"""RC17: test smaller orders without reallocating the reserve or changing exits."""
from pathlib import Path
from types import SimpleNamespace
import copy,json,sys,os
import numpy as np
from run096_validation import (ROOT,LOCK,PRIOR,DAY,LATE_TIME,LATE_REVISION,CORE,load_report,collect,
    extension,choose,route,independent,variants,validate_lock,audit_prefix,reconcile,full,
    differences,require,cohort,save,research_checks,evaluate,scenarios)
from prospective096 import independent as reviewed_forward,freeze,LOCK_COMMIT
from probe096 import probe
from evidence import notices

PRIMARY='reserve_per_order'
NAMES=(PRIMARY,'liquid_exit','downside','gap','confirmation')
LOCK17=LOCK+'_'+PRIMARY+'_95'

def sell_history(days,ids,depth):
    """Previous 20 observed exchange sessions through the current signal close.
    Missing depth within coverage never counts as evidence of liquidity."""
    out=np.full((len(days),len(ids)),np.nan,np.float32)
    lookup={code:j for j,code in enumerate(ids)}
    hist=[]
    for i,day in enumerate(days):
        if day<min(depth):continue
        row=np.zeros(len(ids),np.float32)
        for code,q in depth.get(str(day),{}).get('quotes',{}).items():
            if code not in lookup:continue
            px,qty=q.get('sell',(0,0))
            if np.isfinite(px) and np.isfinite(qty) and px>0 and qty>0:
                row[lookup[code]]=1
        hist.append(row)
        if len(hist)>20:hist.pop(0)
        if len(hist)>=5:out[i]=np.mean(hist,axis=0)
    return out

def scale(name,x,sell,i,j):
    if name not in NAMES:raise ValueError('Unknown experiment')
    reserve=.95
    if name=='liquid_exit' and np.isfinite(sell[i,j]):
        if sell[i,j]==0:return 0.
        return reserve*min(1.,sell[i,j]/.10)
    if name=='downside':
        risk=x[i,j,4]
        if not np.isfinite(risk):return 0.
        return reserve*min(1.,.015/max(.001,float(risk)))
    if name=='gap' and x[i,j,5]>.03:return reserve*.5
    if name=='confirmation' and (x[i,j,7]<.5 or x[i,j,6]>2.):return reserve*.5
    return reserve

def restrict(pair,name,x,sell):
    model,g=pair
    lim=copy.copy(g)
    parent=getattr(g,'entry_trim',None)
    def trim(i,j):
        prior=parent(i,j) if parent else 1.
        require(0<=prior<=1,'Existing entry trim invalid')
        return prior*scale(name,x,sell,i,j)
    lim.entry_trim=trim
    return model,lim

def paired_audit(at,bt):
    d=differences(at,bt)
    return dict(paired=d['paired'],unscaled=d['unscaled'])

def ledger(z,book):
    return [dict(code=str(z.p.ids[j]),start=str(z.p.days[i]),end=str(z.p.days[k]),
                 sessions=int(k-i+1),pnl=round(float(net),2),reason=reason)
            for i,k,j,net,reason in book['ledger']]

def stress_info(pair,day):
    q=evaluate(*pair,start='2025',end=day,basis='matched',lag=1,cost=.025,trace=True)
    equity=np.r_[1.,np.cumprod(1+np.asarray(q['path']))]
    previous=equity[-1]/max(equity)-1
    fraction=q['open_value_fraction']
    return dict(without_terminal=q['drawdown'],end_vs_peak=previous,open_fraction=fraction,
                end_stress_vs_peak=(1+previous)*(1-.20*fraction)-1)

def original_index(events,path):
    index={}
    for name,group in notices(path).items():
        for v in group:index[str(v['tracing'])]=dict(v,symbol=name)
    missing=[]
    for e in events.values():
        if e['terms']:continue
        links=[index[str(n)] for n in e['notices'] if str(n) in index]
        missing.append(dict(ins_code=e['ins_code'],symbol=e['symbol'],on=e['on'],
            previous=e['previous'],candidates=links,source_status=e['status']))
    return missing

def run(folder,dest):
    old=load_report(ROOT/'examples/market-report-v0.9.2.json')
    rc=json.loads((ROOT/'examples/comparison-096-rc15.json').read_text(encoding='utf-8'))
    require(LOCK==rc['retrospective_candidate'],'Selection changed')
    args=SimpleNamespace(sqlite=folder/'tse.sqlite',prior=folder/'prior.zip',morning=folder/'morning.zip',
        latest=folder/'latest.zip',monthly=folder/'core.db',filings=folder/'statements',workers=3,
        revision=LATE_REVISION,as_of=LATE_TIME,previous_day='2026-12-28',
        extra=folder/'day30.zip',pin=json.loads((ROOT/'validation096-pin.json').read_text()))
    state={}
    z,_,_,previous,lim,x,pred,_,_,depth,details,screen,*_=collect(args,extend=extension(args,state))
    day=str(z.p.days[-1])
    require(day==(DAY if state['post_close'] else PRIOR),'Unverified session')
    if state['post_close']:args.latest=args.extra
    profile,_=choose(previous,lim,x,pred)
    model,guard=route(previous,lim,x,pred,profile)
    candidate=variants(model,guard,independent(model,x),x)[LOCK]
    validate_lock(model,guard,candidate,old)
    prefix=dict(v092=audit_prefix((model,guard),rc['finalists']['baseline'],old['paths']['v090']),
                candidate=audit_prefix(candidate,rc['finalists'][LOCK]))
    print('PREFIX',prefix,state,flush=True)
    events,_,_,actions=reconcile(z,args,depth,folder/'terms' if (folder/'terms').is_dir() else None)
    require(day==DAY and all(all(v.values()) for v in prefix.values()),'Prefix failed')
    snap=z.p.stats['final_snapshot']
    dest.mkdir(exist_ok=True,parents=True)
    missing=original_index(events,args.latest)
    require(len(missing)+actions['documented']==actions['events'],'Bad document reconciliation')
    save(dest/'document-gaps.json',missing)
    signals=sell_history(z.p.days,z.p.ids,depth)
    selected=restrict(candidate,PRIMARY,x,signals)
    validate_lock(model,guard,selected,old)
    revision=os.environ.get('GITHUB_SHA','')
    forecast=dict(status='no_immutable_build_reference',verified_fills=0)
    if len(revision)==40 and all(c in '0123456789abcdef' for c in revision):
        forecast=freeze(dest,snap,(model,guard),selected,lock=LOCK17,commit=revision)
    targets=list(dict.fromkeys(str(v['tracing']) for e in reversed(missing) for v in e['candidates']))[:3]
    originals=probe(folder,targets,source=args.latest)
    print('ORIGINAL17 '+json.dumps(originals),flush=True)
    a,at,_=full((model,guard),depth,day)
    a['stress_info']=stress_info((model,guard),day)
    sell=signals
    experiments={}
    for name in ('rc16',)+NAMES:
        pair=candidate if name=='rc16' else restrict(candidate,name,x,sell)
        validate_lock(model,guard,pair,old)
        data,trace,book=full(pair,depth,day)
        data.update(paired_audit(at,trace))
        data['stress_info']=stress_info(pair,day)
        data['checks']=research_checks(a['metrics'],data,actions)
        if name in ('rc16',PRIMARY):
            key=LOCK if name=='rc16' else LOCK17
            audit=reviewed_forward(folder/('forward' if name=='rc16' else 'forward17'),snap['as_of'],expected_lock=key,expected_commit=LOCK_COMMIT if name=='rc16' else revision)
            data['independent_evidence']=audit
            data['checks']['independent_forward']=audit['accepted']
            data['closed_trades']=ledger(z,book)
            if name==PRIMARY:
                rows,coverage=cohort(pair,old,details,screen)
                save(dest/'per-security.json',rows)
        experiments[name]=data
        print('TRIAL17 '+json.dumps([name,data],allow_nan=False),flush=True)
    save(dest/'actions.json',list(events.values()))
    report=dict(version='0.9.6-rc17',reference='0.9.2',decision='ABSTAIN',promoted=False,
        historical_holdout_reused=True,primary=PRIMARY,latest_input=state,snapshot=snap,prefix=prefix,
        coverage=coverage,baseline=a,original_actions=actions,checks=experiments[PRIMARY]['checks'],
        candidate_lock=LOCK17,prospective=forecast,original_probe=originals,missing_with_links=sum(bool(x['candidates']) for x in missing))
    save(dest/'rc17.json',dict(report,experiments=experiments))
    print('REPORT17 '+json.dumps(report,allow_nan=False),flush=True)
if __name__=='__main__':run(Path(sys.argv[1]),Path(sys.argv[2]))
