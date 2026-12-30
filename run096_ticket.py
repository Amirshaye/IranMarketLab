"""RC18. A pooled prior-close sell ticket ceiling. No selection against replay outcomes."""
from pathlib import Path
from types import SimpleNamespace
from collections import deque
import copy,json,sys
import numpy as np
from run096_validation import (ROOT,LOCK,PRIOR,DAY,LATE_TIME,LATE_REVISION,CORE,load_report,collect,
    extension,choose,route,independent,variants,validate_lock,audit_prefix,reconcile,full,
    require,cohort,save,research_checks,evaluate,scenarios)
from run096_reserve import (PRIMARY,LOCK17,restrict,paired_audit,ledger,stress_info,original_index)
from prospective096 import independent as reviewed_forward,initial
from capacity096 import annual,read_intent

LOCK18=LOCK17+'_sell_p75_20'

def ceilings(days,ids,depth,window=20,quantile=.75):
    """Pool feasible sell tickets through signal close. The next open is never used."""
    if not 0<quantile<1 or window<1:raise ValueError('Bad rolling parameters')
    known=set(ids)
    hist=deque(maxlen=window)
    limits=[]
    started=False
    for day in days:
        if day in depth:started=True
        if not started:
            limits.append(None)
            continue
        group=[]
        for code,item in depth.get(str(day),{}).get('quotes',{}).items():
            if code not in known or 'sell' not in item:continue
            px,qty=item['sell']
            if 0<px and 0<qty and np.isfinite(px*qty) and px*qty>=CORE['min_order_irr']:
                group.append(float(px*qty))
        hist.append(group)
        history=[v for samples in hist for v in samples]
        limits.append(float(np.quantile(history,quantile)) if len(history)>=20 else 0.)
    return limits

def with_ceiling(pair,limits):
    model,parent=pair
    guard=copy.copy(parent)
    old=getattr(parent,'entry_ceiling',None)
    def ceiling(i,j):
        v=limits[i]
        previous=old(i,j) if old else None
        if v is None:return previous
        return min(previous,v) if previous is not None else v
    guard.entry_ceiling=ceiling
    return model,guard

def block_diagnostics(pair,day):
    q=evaluate(*pair,start='2025',end=day,trace=True,**scenarios()['combined'])
    return dict(wait=q['delayed_exit_sessions'],pending=q['open_exit_requests'],
                partial=q['partial_sells'],fees=q['paid_cost_irr'],orders=q['entries'])

def compare(name,pair,z,depth,day,baseline,at,actions):
    data,trace,book=full(pair,depth,day)
    data.update(paired_audit(at,trace))
    data['annual']=annual(z,at,trace)
    data['stress_info']=stress_info(pair,day)
    data['execution']=block_diagnostics(pair,day)
    data['checks']=research_checks(baseline['metrics'],data,actions)
    data['closed_trades']=ledger(z,book)
    data['book_stats']=dict(pending=book['open_exit_requests'],wait=book['delayed_exit_sessions'],
                            partial=book['partial_sells'],unique=book['traded_unique'])
    data['worst_closed_irr']=min((v['pnl'] for v in data['closed_trades']),default=None)
    print('MODEL18 '+json.dumps([name,data],allow_nan=False),flush=True)
    return data

def run(folder,dest):
    old=load_report(ROOT/'examples/market-report-v0.9.2.json')
    rc=json.loads((ROOT/'examples/comparison-096-rc15.json').read_text(encoding='utf-8'))
    require(LOCK==rc['retrospective_candidate'],'Selection changed')
    args=SimpleNamespace(sqlite=folder/'tse.sqlite',prior=folder/'prior.zip',morning=folder/'morning.zip',
        latest=folder/'latest.zip',monthly=folder/'core.db',filings=folder/'statements',workers=3,
        revision=LATE_REVISION,as_of=LATE_TIME,previous_day='2026-12-28',
        extra=folder/'day30.zip',pin=json.loads((ROOT/'rc18-pin.json').read_text()))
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
    rc17=restrict(candidate,PRIMARY,x,None)
    limits=ceilings(z.p.days,z.p.ids,depth)
    rc18=with_ceiling(rc17,limits)
    for pair in (rc17,rc18):validate_lock(model,guard,pair,old)
    # Reproduce the first record without silently writing a replacement on a later run.
    source=json.loads((ROOT/'docs/validation-096-rc18.json').read_text(encoding='utf-8'))
    require(source['snapshot']==snap and source['candidate_lock']==LOCK18,'Unexpected session or candidate')
    revision=source['commit']
    forecast=source['prospective']
    payload=dict(mode='RESEARCH_ONLY_NO_TRADE',lock=LOCK18,commit=revision,captured=forecast['captured'],
                 snapshot=snap,initial_cash_irr=CORE['capital_irr'],baseline=initial((model,guard)),
                 candidate=initial(rc18))
    read_intent(json.dumps(payload,sort_keys=True,allow_nan=False).encode(),source)
    a,at,_=full((model,guard),depth,day)
    a['stress_info']=stress_info((model,guard),day)
    recorded=json.loads((ROOT/'docs/validation-096-rc17.json').read_text(encoding='utf-8'))
    prior=compare('rc17',rc17,z,depth,day,a,at,actions)
    data=compare('rc18',rc18,z,depth,day,a,at,actions)
    require(prior==source['rc17'] and data==source['rc18'] and a==source['baseline'],
            'Historical metrics or ledger changed')
    audit=reviewed_forward(folder/'forward18',snap['as_of'],expected_lock=LOCK18,expected_commit=revision)
    data['checks']['independent_forward']=audit['accepted']
    rows,coverage=cohort(rc18,old,details,screen)
    save(dest/'per-security.json',rows)
    save(dest/'actions.json',list(events.values()))
    observed=[x for x in limits if x is not None]
    require(len(observed)>0,'No order book')
    save(dest/'ceilings.json',dict(zip(map(str,z.p.days),limits)))
    report=dict(version='0.9.6-rc18',reference='0.9.2',decision='ABSTAIN',promoted=False,
        historical_holdout_reused=True,latest_input=state,snapshot=snap,prefix=prefix,
        coverage=coverage,baseline=a,original_actions=actions,checks=data['checks'],
        candidate_lock=LOCK18,prospective=forecast,independent_evidence=audit,
        prior_reproduced=recorded['experiments'][PRIMARY]['metrics']==prior['metrics'],
        ceiling=dict(sessions=len(observed),range_irr=[min(observed),max(observed)],last=limits[-1]),
        missing_with_links=sum(bool(x['candidates']) for x in missing))
    save(dest/'rc18.json',dict(report,rc17=prior,rc18=data))
    print('REPORT18 '+json.dumps(report,allow_nan=False),flush=True)
if __name__=='__main__':run(Path(sys.argv[1]),Path(sys.argv[2]))
