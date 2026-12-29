"""IranMarketLab 0.8 research. Deterministic, local, read-only market inputs."""
from __future__ import annotations
import argparse
from collections import Counter
from dataclasses import asdict,replace
import json
from pathlib import Path
import numpy as np
from actions080 import audit_actions
from adaptive070 import prepare_variant,queue_model
from data070 import build,pinned,END_DIGEST,NEW_DIGEST,CLOSE_SHA
from depth080 import extract,capture_day
from ensemble070 import features,walk
from evaluation070 import monte_carlo,evidence_gate
from evidence import day_data
from fundamental080 import fundamentals
from run070 import PINNED
from selection080 import evaluate,full_comparison,choose,assess,scenarios
from snapshot080 import append_close,official_screen
from strategy080 import context,variant,alert_check,Settings
from universe_research import CORE,STATUS,prepare,screening,per_security,paired,compact,summarize,passive
from warning080 import walk_warning

DAY='2026-12-29'
BEGIN='2023-01-01'


def collect(sqlite,prior,morning,close,monthly,filings=None,workers=3,*,extend=None):
    if not 1<=workers<=8 or not pinned(close,END_DIGEST):
        raise ValueError('Unexpected final archive or worker count')
    p,rates,b,d=build(sqlite,prior,morning,workers,refresh=True)
    depth=extract(morning,p,workers)
    args=(close,DAY,set(p.ids))
    b[DAY]=day_data(args)[1]
    depth[DAY]=capture_day((*args,{}))[1]
    p,rates=append_close(p,rates,b,d,close)
    screen=official_screen(p,depth,close)
    if extend is not None:
        p,rates=extend(p,rates,b,depth)
    z=prepare(p)
    x=features(z,rates)
    prob,folds=walk(z,x,extend_last=extend is not None)
    q,qm=queue_model(z,x,b)
    flags,declines,stats=walk_warning(z,x)
    quality,weak,fstats,frows=fundamentals(p,depth,monthly,filings)
    base,legacy=prepare_variant(z,x,prob,q,**PINNED)
    prior_run=evaluate(base,legacy,trace=True,end=str(p.days[-1]))
    ctx=context(z,x,rates,quality,weak,prior_run['ledger'],legacy.regime)
    ctx.stress=np.minimum(ctx.stress,flags)
    return dict(z=z,x=x,b=b,d=d,depth=depth,screen=screen,base=base,legacy=legacy,
          ctx=ctx,folds=folds,qm=qm,stats=stats,declines=declines,prob=prob,q=q,
          fstats=fstats,frows=frows,close=close)


def mc(path,block=20,n=50000):
    # Same deterministic stream as the 0.7 study, one batch per scenario.
    return monte_carlo(path,paths=n,horizon=240,block=block)


def cash_sleeve(m,l,weight=1/3):
    out={}
    for name,kw in scenarios().items():
        r=evaluate(m,l,capital=weight*CORE['capital_irr'],trace=True,**kw)
        nav=(1-weight)+weight*np.r_[1,np.cumprod(1+np.array(r['path']))]
        out[name]=dict(summarize(nav[1:]/nav[:-1]-1),closed=r['completed'],weight=weight)
    return out


def strategy_report(m,l,b,depth,mask,second):
    a=evaluate(m,l,trace=True)
    dates=m.p.days[m.p.days>=BEGIN]
    assert len(a['path'])==len(dates) and str(dates[-1])==DAY
    tests={}
    for k,v in dict(matched={'basis':'matched'},combined=scenarios()['combined'],raw={'basis':'raw'},
          one_day_late={'lag':1},cost_2_5={'cost':.025},terminal_loss={'terminal_haircut':.20},
          cold_start={'start':'2025-01-01'},book={'books':b,'start':min(b)},
          two_snapshots={'books':depth,'start':min(depth)},
          strict={'books':depth,'start':min(depth),'strict':True}).items():
        tests[k]=evaluate(m,l,**v)
    tests['document_or_archive']=evaluate(replace(m,matched=m.matched|mask),l,basis='matched')
    tests['share_sensitivity']=evaluate(replace(m,matched=m.matched|mask|second),l,basis='matched')
    annual={str(y):summarize(np.array(a['path'])[np.char.startswith(dates,str(y))]) for y in range(2023,2027)}
    return dict(continuous=compact(a),holdings=a['holdings'],annual=annual,stress=tests,
          mc=mc(a['path']),cash_sleeve=cash_sleeve(m,l),last_day=a['path'][-1]),a


def differences(a,b):
    # Volatility matching uses through t-1 only. Both paths may de-risk but cannot lever up.
    aa=np.array(a['path']);bb=np.array(b['path'])
    sa=np.ones_like(aa);sb=sa.copy()
    for i in range(60,len(aa)):
        va,vb=aa[i-60:i].std(),bb[i-60:i].std()
        if min(va,vb)>1e-9:
            sa[i]=min(va,vb)/va
            sb[i]=min(va,vb)/vb
    return dict(prior=summarize(aa*sa),candidate=summarize(bb*sb),paired=paired(bb*sb,aa*sa,reps=10000),
                 unscaled=paired(bb,aa,reps=10000))


def compile_report(z,x,b,d,depth,screen,base,legacy,ctx,folds,qm,stats,declines,prob,q,fstats,
                   frows,close,*,terms=None,selected=None,development=None):
    def val(x):
        return float(x) if np.isfinite(x) else None
    if development is None:
        development=choose(base,legacy,x,ctx)
    old_choice,dev=development
    if selected is None:
        selected=full_comparison(base,legacy,x,ctx)
    opt,trials=selected
    m,l=variant(base,legacy,x,ctx,opt)
    stats['both']=alert_check(z.p.days,ctx.stress,ctx.market)
    mask,events=audit_actions(z,close,depth,terms)
    second=np.zeros_like(mask)
    per=Counter()
    unconfirmed=Counter()
    daymap={v:i for i,v in enumerate(z.p.days)}
    ids={code:j for j,code in enumerate(z.p.ids)}
    for item in events['rows']:
        code=item['ins_code']
        per[code]+=1
        if item['status'] in ('notice_only','unresolved'):
            unconfirmed[code]+=1
        if item['share_evidence']:
            second[daymap[item['on']],ids[code]]=True
    prior,a=strategy_report(base,legacy,b,depth,mask,second)
    current,v=strategy_report(m,l,b,depth,mask,second)
    compare=differences(a,v)
    control,params=variant(base,legacy,x,ctx,old_choice)
    earlier={k:assess(evaluate(control,params,**w)) for k,w in scenarios().items()}
    rows=screening(m)
    per_security(m,rows,'industry',240,core=True,overlay=l)
    # Repeat per-ID comparison using the same frozen universe, date range and costs.
    old=screening(base)
    per_security(base,old,'industry',240,core=True,overlay=legacy)
    ranks={int(j):k+1 for k,j in enumerate(m.order['industry'][-1])}
    for j,row in enumerate(rows):
        code=row['ins_code']
        row.update(d[code])
        row.update(prior_isolated=old[j]['core_isolated'],candidate_isolated=row.pop('core_isolated'),
              entries=v['per_id'].get(j,0),prior_entries=a['per_id'].get(j,0),
              snapshot=screen[j],fundamental=frows[j],events=per[code],unverified=unconfirmed[code],
              sector=z.p.sectors[j],peer_flow=val(ctx.inflow[-1,j]),rank=ranks.get(j),
              prior_loss_penalty=val(ctx.penalty[-1,j]),queue_buy=val(q[-1,j,0]),queue_sell=val(q[-1,j,1]),
              p20=val(prob[-1,j]),risk_budget_ceiling=l.weight(-1,j) if j in ranks else 0.)
    isolated=dict(Counter(r['candidate_isolated']['status'] for r in rows))
    assert len({r['ins_code'] for r in rows})==sum(isolated.values())==799
    assert sum(r['entries'] for r in rows)==v['entries']
    ablations={}
    for name,kw in dict(no_stage=dict(scale=0),no_correlation=dict(correlation=False),
          no_routing=dict(routing=False),no_learning=dict(learn=False),no_warning=dict(warning=False),
          no_rotation=dict(rotation=False),no_fundamentals=dict(fundamental=False)).items():
        alt,lim=variant(base,legacy,x,ctx,replace(opt,**kw))
        ablations[name]=assess(evaluate(alt,lim))
    gate=evidence_gate(v,compare['paired']['interval95_bp'])
    gate['checks'].update(positive_book_closed=current['stress']['two_snapshots']['closed_pnl_irr']>0,
         stress_limit=current['stress']['combined']['drawdown']>-.12,
         original_actions_complete=events['monetary_documents']==events['events'])
    gate.update(promoted=False,live_execution_enabled=False)
    signals=dict(regime={-1:'down',0:'neutral',1:'up'}[int(legacy.regime[-1])],
         level=int(ctx.stress[-1]),decline_score=val(declines[-1]),warnings=stats,
         outcomes=ctx.failures)
    result=dict(version='0.8.0',status=STATUS,data=z.p.stats,execution_validated=False,
       prospective_validated=False,policy=CORE,gate=gate,comparison=dict(v070=prior,v080=current,
       risk_matched=compare,passive=compact(passive(z,BEGIN,DAY,.015))),
       dates=z.p.days[z.p.days>=BEGIN].tolist(),paths=dict(v070=a['path'],v080=v['path']),
       isolated=isolated,per_security=rows,signals=signals,fundamentals=fstats,queue=qm,
       action_audit={k:v for k,v in events.items() if k!='rows'},books={day:val['stats'] for day,val in depth.items()},
       close_inputs=dict(through_28=CLOSE_SHA,refresh=NEW_DIGEST,through_29=END_DIGEST),
       selection=dict(profile=asdict(opt),retrospective=True,variants=trials,
           development_2023_24=dev,development_choice=asdict(old_choice),development_choice_replay=earlier),
       ensemble=folds,ablations=ablations)
    return result,events


def write(out,report,events):
    out=Path(out)
    out.mkdir(exist_ok=True,parents=True)
    for name,doc in [('market-report-v0.8.0.json',report),('action-audit-v0.8.0.json',events)]:
        (out/name).write_text(json.dumps(doc,ensure_ascii=False,allow_nan=False,sort_keys=True,
                                       separators=(',',':'))+'\n',encoding='utf-8')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('sqlite','prior','morning','close','monthly','output'):
        p.add_argument(name,type=Path)
    p.add_argument('--filings',type=Path)
    p.add_argument('--terms',type=Path)
    p.add_argument('--workers',type=int,default=3)
    args=p.parse_args()
    data=collect(args.sqlite,args.prior,args.morning,args.close,args.monthly,args.filings,args.workers)
    report,events=compile_report(**data,terms=args.terms)
    write(args.output,report,events)
    print(json.dumps(dict(gate=report['gate'],isolated=report['isolated'])))
