"""Paired validation with a frozen entry policy. No routing of orders."""
from collections import Counter
from datetime import datetime
import hashlib,json,sys
from pathlib import Path
from types import SimpleNamespace
import numpy as np
from monitor070 import instant,read_tape,tape
from snapshot080 import append_close
from paper080 import read_day
from run096_compare import (CORE, LATE_TIME, LATE_REVISION, collect, choose, route, load_report,
    variants, independent, evaluate, scenarios, differences, metrics, mc100, fixed_terminal,
    per_security, screening, research_checks, reconcile)
from review090 import check_result,require
from evidence import ZONE

from downside096 import challenger
from prospective096 import LOCK,independent as reviewed_forward
from run096 import Capacity

class Reserve(Capacity):
    """Separate sensitivity only. Reduce the ceiling on new allocations."""
    def target(self,i):
        return min(.45,super().target(i))

ROOT=Path(__file__).parent
DAY='2026-12-30'
PRIOR=LATE_TIME[:10]

def universe(ids,reference):
    require(len(ids)==len(set(ids))==799 and list(ids)==list(reference),'Missing, duplicated or reordered universe')

def snapshot_gate(stamp,revision,pin,now):
    dt=instant(stamp)
    require((revision,stamp)==tuple(pin) and dt.date().isoformat()==DAY and dt<=now,
            'Wrong snapshot, day or clock')
    return dt.hour>=14

def extension(args,state):
    def append(p,rates,books,depth,details,legacy):
        raw,ts,rev=tape(args.extra)
        post=snapshot_gate(ts,rev,args.pin,datetime.now(ZONE))
        ids=dict(zip(p.ids,p.names))
        universe(sorted(ids),sorted(r['ins_code'] for r in legacy['per_security']))
        _,quotes=read_tape(raw,ts,ids)
        state.update(as_of=ts,revision=rev,ids=len(quotes),post_close=post,
                     sha256_csv=hashlib.sha256(raw).hexdigest(),
                     quote_status=dict(Counter(v['status'] for v in quotes.values())))
        valid,first,second=read_day(args.extra,legacy,raw,ts)
        state['morning']=second['stats']
        state['same_session_rows']=len(valid)
        if not post:
            return p,rates,args.latest
        books[DAY]=first
        depth[DAY]=second
        p,rates=append_close(p,rates,books,details,args.extra,expected_day=DAY,previous_day=PRIOR)
        snap=p.stats['final_snapshot']
        require(len(valid)==snap['counts']['priced'] and snap['ids']==799 and
                sum(snap['counts'].values())==799 and snap['sha256_csv']==state['sha256_csv'],'Mismatched bars')
        return p,rates,args.extra
    return append

def book_attribution(result):
    by_reason={}
    for _,_,_,net,reason in result['ledger']:
        by_reason[reason]=by_reason.get(reason,0.)+float(net)
    require(len(result['ledger'])==result['completed'] and
            abs(sum(by_reason.values())-result['closed_pnl_irr'])<=.01,'Closed ledger mismatch')
    return {reason:round(value,2) for reason,value in by_reason.items()}

def full(pair,depth,day):
    def sim(start='2023',**kw):
        result=evaluate(*pair,start=start,end=day,**kw)
        check_result(result,CORE['capital_irr'])
        require(result['last_day']==day,'Scenario truncated before latest valid close')
        return result
    t=sim(trace=True)
    b=sim(**scenarios()['combined'])
    book=sim(start=min(depth),books=depth,trace=True)
    strict=sim(start=min(depth),books=depth,strict=True)
    v=dict(base=metrics(t),combined=metrics(b),temporal=metrics(sim(start='2025')),
           temporal_stress=metrics(sim(start='2025',**scenarios()['combined'])),
           book=metrics(book),mc=mc100(t['path']))
    require(not strict['entries'] and v['mc']['paths']==100000,'Strict fills or wrong simulation count')
    stress={}
    for start,key in [('2023','combined'),('2025','temporal_stress')]:
        raw=sim(start=start,trace=True,basis='matched',lag=1,cost=.025)
        shock=min(0.,(1+v[key]['return'])/(1+raw['return'])-1)
        require(abs(.2*raw['open_value_fraction']+shock)<1e-8,'Stress mismatch')
        stress[start]=fixed_terminal(raw['path'],shock)
    return dict(metrics=v,closed_book_irr=book['closed_pnl_irr'],book_exits=book['exits'],
                book_by_reason_irr=book_attribution(book),book_period=[book['first_day'],book['last_day']],
                strict_entries=strict['entries'],mc_stress=stress,sessions=t['sessions']),t,book

def validate_lock(model,guard,candidate,old):
    m,g=candidate
    require(CORE==old['policy'] and g.parent is guard and m.factor is model.factor and
            m.order['renewal'] is model.order['renewal'] and type(g).exit is type(guard).exit and
            type(g).scale is type(guard).scale and g.startup==(20,.20) and abs(g.entry_drawdown-.08)<1e-12
            and g.recover_flat,'Exit, risk or candidate policy changed')

def audit_prefix(pair,expected,ref=None):
    t=evaluate(*pair,end=PRIOR,trace=True)
    check=dict(metrics=metrics(t)==expected['metrics']['base'],mc=mc100(t['path'])==expected['metrics']['mc'])
    if ref is not None:check['path']=t['path']==ref
    return check

def cohort(pair,old,details,screen):
    rows=screening(pair[0])
    universe([r['ins_code'] for r in rows],[r['ins_code'] for r in old['per_security']])
    per_security(pair[0],rows,'industry',240,core=True,overlay=pair[1])
    for row,snapshot in zip(rows,screen):
        row.update(details[row['ins_code']])
        row['snapshot']=snapshot
    return rows,dict(Counter(r['core_isolated']['status'] for r in rows))

def save(path,data):
    def scalar(x):
        if isinstance(x,np.generic):return x.item()
        raise TypeError(type(x).__name__)
    path.write_text(json.dumps(data,ensure_ascii=False,allow_nan=False,indent=2,default=scalar),encoding='utf-8')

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
    a,at,ab=full((model,guard),depth,day)
    b,bt,bb=full(candidate,depth,day)
    b['paired']=differences(at,bt)['paired']
    checks=research_checks(a['metrics'],b,actions)
    snap=z.p.stats['final_snapshot']
    audit=reviewed_forward(folder/'forward',snap['as_of'])
    checks['independent_forward']=audit['accepted']
    other=challenger(candidate,pred)
    validate_lock(model,guard,other,old)
    trial,trial_trace,_=full(other,depth,day)
    trial['paired']=differences(at,trial_trace)['paired']
    trial['checks']=research_checks(a['metrics'],trial,actions)
    trial['status']='separate_research_no_substitution'
    rows,coverage=cohort(candidate,old,details,screen)
    verified=all(all(c.values()) for c in prefix.values())
    dest.mkdir(exist_ok=True,parents=True)
    require(verified,'Historical prefix changed')
    # Keep the original close-time intent. Never replace a same-day forecast.
    frozen=json.loads((ROOT/'docs/close-096-1400.json').read_text(encoding='utf-8'))
    require(frozen['entry_lock']==LOCK and frozen['snapshot']['as_of'][:10]==day and
            frozen['prospective']['status']=='local_paper_intent_only','Unexpected prior intent')
    forecast=dict(frozen['prospective'],original_run=frozen['run'],as_of=frozen['snapshot']['as_of'])
    reserve=Reserve(guard,0)
    for key in ('entry_drawdown','startup','recover_flat'):
        setattr(reserve,key,getattr(candidate[1],key))
    rival=(candidate[0],reserve)
    validate_lock(model,guard,rival,old)
    extra,ex_trace,_=full(rival,depth,day)
    extra['paired']=differences(at,ex_trace)['paired']
    extra['checks']=research_checks(a['metrics'],extra,actions)
    extra['status']='post_hoc_reserve_sensitivity_only'
    save(dest/'reserve.json',extra)
    print('RESERVE16 '+json.dumps(extra,allow_nan=False),flush=True)
    report=dict(version='0.9.6-rc16',entry_lock=LOCK,reference='0.9.2',decision='ABSTAIN',promoted=False,
        historical_holdout_reused=True,latest_input=state,snapshot=z.p.stats['final_snapshot'],prefix=prefix,
        coverage=coverage,baseline=a,candidate=b,original_actions=actions,checks=checks,
        downside_experiment=trial,
        eligibility=verified and state['post_close'] and all(checks.values()),
        independent_evidence=audit,prospective=forecast)
    save(dest/'validation.json',report)
    save(dest/'universe.json',rows)
    save(dest/'actions.json',list(events.values()))
    save(dest/'probe_input.json',dict(snapshot=snap,per_security=[
        dict(symbol=r['symbol'],refresh_state=r['refresh_state']) for r in rows if r['refresh_state']=='priced'][:3]))
    save(dest/'book.json',dict(reference=ab['sales'],candidate=bb['sales'],closed=bb['ledger'],days=z.p.days.tolist(),ids=list(z.p.ids)))
    print('EXPERIMENT16 '+json.dumps(trial,allow_nan=False),flush=True)
    print('FINAL16 '+json.dumps({k:v for k,v in report.items() if k!='downside_experiment'},allow_nan=False),flush=True)
if __name__=='__main__':run(Path(sys.argv[1]),Path(sys.argv[2]))
