"""Run 0.9 research on pinned public files. No API credentials, no live orders."""
import argparse, json, hashlib, shutil
from pathlib import Path
from dataclasses import asdict,replace
from collections import Counter
import numpy as np
from archive import digest
from monitor070 import tape,instant,news_and_macro
from data070 import build
from depth080 import extract
from snapshot080 import append_close,official_screen
from paper080 import read_day,PROFILE
from review080 import load_report
from run070 import PINNED
from ensemble070 import features,walk
from adaptive070 import prepare_variant,queue_model
from fundamental080 import fundamentals
from warning080 import walk_warning
from strategy080 import context,variant
from strategy090 import features090,walk090,route,Profile,HORIZONS
from selection080 import evaluate,scenarios,assess
from universe_research import prepare,screening,per_security,compact,STATUS,CORE
from evaluation070 import monte_carlo
from run080 import differences
from actions080 import audit_actions

REVISION='40597294d9d5fff6e3d7ed16176583710ae8706d'
DAY='2026-12-29'
EXPECTED='2026-12-29T19:20:29+03:30'

def legacy_report_path():
    root=Path(__file__).resolve().parent
    for p in (root/'examples/market-report-v0.8.0.json',root.parent/'references/market-report-v0.8.0.json'):
        if p.is_file():return p
    raise FileNotFoundError('The verified 0.8 reference report is missing')

def collect(args,*,extend=None):
    legacy_report=load_report(legacy_report_path())
    raw,timestamp,revision=tape(args.latest)
    if revision!=args.revision or timestamp!=args.as_of: raise ValueError('Unexpected public snapshot')
    p,rates,books,details=build(args.sqlite,args.prior,args.morning,args.workers,refresh=True)
    depth=extract(args.morning,p,args.workers)
    valid,first,second=read_day(args.latest,legacy_report,raw,timestamp)
    day=timestamp[:10]
    books[day]=first;depth[day]=second
    p,rates=append_close(p,rates,books,details,args.latest,expected_day=day,previous_day=args.previous_day)
    latest=args.latest
    if extend is not None:
        p,rates,latest=extend(p,rates,books,depth,details,legacy_report)
    screen=official_screen(p,depth,latest)
    z=prepare(p);x=features(z,rates);prob,folds=walk(z,x)
    q,qm=queue_model(z,x,books);flags,declines,warnings=walk_warning(z,x)
    quality,weak,fstats,frows=fundamentals(p,depth,args.monthly,args.filings)
    base,legacy=prepare_variant(z,x,prob,q,**PINNED)
    prior=evaluate(base,legacy,trace=True,end=str(p.days[-1]))
    ctx=context(z,x,rates,quality,weak,prior['ledger'],legacy.regime)
    ctx.stress=np.minimum(ctx.stress,flags)
    old,lim=variant(base,legacy,x,ctx,PROFILE)
    xx=features090(z,x,rates,ctx,q)
    pred,calibration=walk090(z,xx)
    return z,base,legacy,old,lim,xx,pred,calibration,books,depth,details,screen,fstats,frows,q

def choose(old,lim,x,pred):
    # Fixed grid and selection solely before 2025. All 2025-26 already inspected
    # in past releases, so these are chronological retrospective tests.
    trials=[]
    for tilt in (0.,25.,50.,100.):
        for brake in (0.,.25,.5):
            profile=Profile(tilt,brake)
            m,l=route(old,lim,x,pred,profile)
            metrics={k:assess(evaluate(m,l,end='2024-12-31',**kw)) for k,kw in scenarios().items()}
            objective=min(np.log1p(v['return'])+1.5*v['drawdown'] for v in metrics.values())
            trials.append(dict(profile=asdict(profile),development=metrics,score=float(objective)))
    chosen=max(trials,key=lambda p:p['score'])
    return Profile(**chosen['profile']),trials

def mc100(path):
    # 10 batches from one reproducible RNG stream; each path is 240 sessions with circular 20-day blocks.
    r=np.asarray(path,float);rng=np.random.default_rng(909)
    if r.ndim!=1 or len(r)<20 or np.any(~np.isfinite(r)) or np.min(r)<=-1:raise ValueError('Bad path')
    ret=[];dd=[]
    for i in range(10):
        starts=rng.integers(len(r),size=(10000,12))
        ix=((starts[:,:,None]+np.arange(20))%len(r)).reshape(-1,240)
        wealth=np.cumprod(1+r[ix],axis=1)
        ret.extend(wealth[:,-1]-1)
        dd.extend((wealth/np.maximum(np.maximum.accumulate(wealth,axis=1),1)-1).min(1))
    return dict(paths=len(ret),horizon=240,block=20,seed=909,
                return_p05_p50_p95=np.percentile(ret,[5,50,95]).tolist(),
                drawdown_p05_p50_p95=np.percentile(dd,[5,50,95]).tolist(),
                loss_share=float(np.mean(np.asarray(ret)<0)),
                dd_beyond_10_share=float(np.mean(np.asarray(dd)<-.1)))

def evaluate_all(m,l,depth):
    full=evaluate(m,l,trace=True)
    stress={k:evaluate(m,l,**kw) for k,kw in scenarios().items() if k!='base'}
    stress.update(raw=evaluate(m,l,basis='raw'),two_snapshots=evaluate(m,l,books=depth,start=min(depth)),
                  strict=evaluate(m,l,books=depth,start=min(depth),strict=True))
    holdout={k:evaluate(m,l,start='2025-01-01',**kw) for k,kw in scenarios().items()}
    assert not stress['strict']['entries']
    return dict(continuous=compact(full),stress=stress,holdout=holdout,mc=mc100(full['path']),path=full['path']),full

def v(a):return float(a) if np.isfinite(a) else None

def main(args):
    z,base,legacy,old,lim,x,pred,cal,books,depth,d,screen,fstats,frows,q=collect(args)
    profile,trials=choose(old,lim,x,pred)
    new,guard=route(old,lim,x,pred,profile)
    res={};traces={}
    for key,m,l in [('v070',base,legacy),('v080',old,lim),('v090',new,guard)]:
        res[key],traces[key]=evaluate_all(m,l,depth)
    rows=screening(new)
    for label,m,l in [('v070',base,legacy),('v080',old,lim),('v090',new,guard)]:
        per_security(m,rows,'industry',240,core=True,overlay=l)
        for row in rows:row[label]=row.pop('core_isolated')
    assert len({r['ins_code'] for r in rows})==799
    for j,row in enumerate(rows):
        row.update(d[row['ins_code']]);row['snapshot']=screen[j];row['fundamental']=frows[j]
        row['forecast']={str(h):dict(zip(('probability_net_positive','conditional_mean','p10','p90'),
            [v(a) if row['refresh_state']=='priced' else None for a in pred[h][-1,j]])) for h in HORIZONS}
        row['patterns']=dict(early_trend=bool(x[-1,j,17]),rejection=bool(x[-1,j,18]),recovery=bool(x[-1,j,19]),
           flow_divergence=v(x[-1,j,20]),unusual_retail_size=bool(x[-1,j,21])) if row['refresh_state']=='priced' else None
        row['queue']=[v(a) for a in q[-1,j]] if row['refresh_state']=='priced' else None
        for key in res:row[key+'_entries']=traces[key]['per_id'].get(j,0)
    # Explicit distinction: only priced rows have a new trade; stale is not automatically a halt.
    for row in rows:
        row['freshness_reason']={'priced':'same_session_trade','older_day':'no_same_session_trade_status_unconfirmed','future':'future_timestamp','invalid_trade':'invalid_trade'}.get(row['refresh_state'],'unknown')
    mask,actions=audit_actions(z,args.latest,depth,args.terms)
    # Strictly separate original-document evidence from reference-price accounting.
    action_summary={k:v for k,v in actions.items() if k!='rows'}
    def view(a):
        return {k:a[k] for k in ('return','drawdown','win_rate','completed','open_positions','realized_including_partial_irr','unrealized_irr')}
    summaries={k:dict(base=view(a['continuous']),combined=view(a['stress']['combined']),holdout={w:view(b) for w,b in a['holdout'].items()},
        strict_book=view(a['stress']['two_snapshots']),mc=a['mc']) for k,a in res.items()}
    comparator=differences(traces['v080'],traces['v090'])
    old_hold=res['v080']['holdout'];new_hold=res['v090']['holdout']
    gates=dict(holdout_gain=new_hold['base']['return']>old_hold['base']['return'],
        holdout_risk=new_hold['base']['drawdown']>=old_hold['base']['drawdown'],
        stress_gain=new_hold['combined']['return']>old_hold['combined']['return'],
        stress_risk=new_hold['combined']['drawdown']>=old_hold['combined']['drawdown'],
        paired_positive=comparator['paired']['interval95_bp'][0]>0,
        book_positive=res['v090']['stress']['two_snapshots']['closed_pnl_irr']>0,
        independent_forward=False,original_action_complete=actions['monetary_documents']==actions['events'])
    summary=dict(version='0.9.2',status=STATUS,snapshot=z.p.stats['final_snapshot'],sessions=res['v090']['continuous']['sessions'],
        profile=asdict(profile),comparison=summaries,checks=gates,selected_for_use='v080',promoted=False,
        historical_holdout_reused=True,coverage={k:dict(Counter(r[k]['status'] for r in rows)) for k in res},
        original_actions=action_summary)
    report=dict(summary,dates=z.p.days[z.p.days>='2023-01-01'].tolist(),per_security=rows,paths={k:a['path'] for k,a in res.items()},
        details=res,selection=trials,calibration=cal,source_sha256=digest(args.latest),
        fundamentals=fstats,paired=comparator,policy=CORE,live_execution_enabled=False,
        input_sha256={k:digest(getattr(args,k)) for k in ('sqlite','prior','morning','latest','monthly')})
    from review090 import check
    check(json.loads(json.dumps(report,ensure_ascii=False,allow_nan=False)))
    args.output.mkdir(parents=True,exist_ok=True)
    for name,value in [('summary.json',summary),('market-report-v0.9.2.json',report),('action-audit-v0.9.2.json',actions)]:
        (args.output/name).write_text(json.dumps(value,ensure_ascii=False,allow_nan=False,indent=2),encoding='utf-8')
    print(json.dumps(summary,ensure_ascii=False))

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('sqlite','prior','morning','latest','monthly','output'):p.add_argument(name,type=Path)
    p.add_argument('--filings',type=Path,required=True)
    p.add_argument('--terms',type=Path)
    p.add_argument('--revision',default=REVISION)
    p.add_argument('--as-of',default=EXPECTED)
    p.add_argument('--previous-day',default='2026-12-28')
    p.add_argument('--workers',type=int,default=3)
    main(p.parse_args())
