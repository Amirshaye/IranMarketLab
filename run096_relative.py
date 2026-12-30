"""RC19, development-only selection and locked assessment against all prior controls."""
from pathlib import Path
from types import SimpleNamespace
import json,sys
from run096_validation import (ROOT,LOCK,PRIOR,DAY,LATE_TIME,LATE_REVISION,CORE,load_report,collect,
    extension,choose,route,independent,variants,validate_lock,audit_prefix,reconcile,full,
    require,cohort,save)
from run096_reserve import PRIMARY,restrict,stress_info,original_index
from run096_ticket import LOCK18,ceilings,with_ceiling,compare
from learning096 import walk,alternatives,score,select
from prospective096 import independent as reviewed_forward,initial
from capacity096 import read_intent

def validate(parent,pair):
    model,g=pair
    require(g is parent[1] and model.order['renewal'] is parent[0].order['renewal']
            and model.factor is parent[0].factor,'Risk, renewal or accounting changed')
    rows=parent[0].order['industry']
    require(len(rows)==len(model.order['industry']),'Calendar changed')
    for original,new in zip(rows,model.order['industry']):
        require(len(set(new))==len(new) and set(new)<=set(original),'Entry universe expanded')

def run(folder,dest):
    old=load_report(ROOT/'examples/market-report-v0.9.2.json')
    rc=json.loads((ROOT/'examples/comparison-096-rc15.json').read_text(encoding='utf-8'))
    require(LOCK==rc['retrospective_candidate'],'Selection changed')
    args=SimpleNamespace(sqlite=folder/'tse.sqlite',prior=folder/'prior.zip',morning=folder/'morning.zip',
        latest=folder/'latest.zip',monthly=folder/'core.db',filings=folder/'statements',workers=3,
        revision=LATE_REVISION,as_of=LATE_TIME,previous_day='2026-12-28',
        extra=folder/'day30.zip',pin=json.loads((ROOT/'rc19-pin.json').read_text()))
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
    forecasts,folds=walk(z,x)
    trials=alternatives(rc18,forecasts)
    for pair in trials.values():
        validate_lock(model,guard,pair,old)
        validate(rc18,pair)
    development={k:score(v,z.p.days) for k,v in trials.items()}
    incumbent=score(rc18,z.p.days)
    choice=select(development)
    winner=trials[choice]
    print('SELECTION19',choice,{k:v['score'] for k,v in development.items()},incumbent['score'],flush=True)
    lock=LOCK18+'_relative_20_60_'+choice
    source=json.loads((ROOT/'docs/validation-096-rc19.json').read_text(encoding='utf-8'))
    require(source['snapshot']==snap and source['candidate_lock']==lock and source['primary']==choice,
            'Unexpected session or model')
    revision=source['commit']
    intent=source['prospective']
    payload=dict(mode='RESEARCH_ONLY_NO_TRADE',lock=lock,commit=revision,captured=intent['captured'],
                 snapshot=snap,initial_cash_irr=CORE['capital_irr'],baseline=initial((model,guard)),
                 candidate=initial(winner))
    read_intent(json.dumps(payload,sort_keys=True,allow_nan=False).encode(),source)
    baseline,at,_=full((model,guard),depth,day)
    baseline['stress_info']=stress_info((model,guard),day)
    old_report=json.loads((ROOT/'docs/validation-096-rc18.json').read_text(encoding='utf-8'))
    reports={};sources={}
    for name,pair in {'rc17':rc17,'rc18':rc18,**trials}.items():
        report=compare(name,pair,z,depth,day,baseline,at,actions)
        reports[name]=report
        if name in ('rc17','rc18'):sources[name]=report==old_report[name]
    require(reports==source['experiments'] and baseline==source['baseline'] and folds==source['folds'],
            'Historical model, ledger or fold changed')
    require(actions==source['original_actions'],'Document evidence changed')
    require({k:v['score'] for k,v in development.items()}==source['development'],'Development score changed')
    audit=reviewed_forward(folder/'forward19',snap['as_of'],expected_lock=lock,expected_commit=revision)
    reports[choice]['checks']['independent_forward']=audit['accepted']
    rows,coverage=cohort(winner,old,details,screen)
    save(dest/'per-security.json',rows)
    save(dest/'actions.json',list(events.values()))
    save(dest/'selection.json',dict(incumbent=incumbent,development=development))
    summary=dict(version='0.9.6-rc19',reference='0.9.2',decision='ABSTAIN',promoted=False,
        historical_holdout_reused=True,latest_input=state,snapshot=snap,prefix=prefix,folds=folds,
        coverage=coverage,baseline=baseline,original_actions=actions,checks=reports[choice]['checks'],
        candidate_lock=lock,prospective=intent,independent_evidence=audit,primary=choice,
        prior_reproduced=sources,development={k:v['score'] for k,v in development.items()},
        incumbent_score=incumbent['score'],missing_with_links=sum(bool(row['candidates']) for row in missing))
    save(dest/'rc19.json',dict(summary,experiments=reports))
    print('REPORT19 '+json.dumps(summary,allow_nan=False),flush=True)
if __name__=='__main__':run(Path(sys.argv[1]),Path(sys.argv[2]))
