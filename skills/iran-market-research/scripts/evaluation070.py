"""Replayed markets, size-matched comparator, path uncertainty and immutable constraints."""
import numpy as np
from collections import Counter
from universe_research import (simulate,compact,CORE,paired,summarize,screening,
                               per_security,passive,STATUS)
from adaptive070 import prepare_variant

START='2023-01-01'
END='2026-12-28'


def monte_carlo(path,paths=10000,horizon=240,block=20):
    r=np.asarray(path,float)
    if r.ndim!=1 or not np.isfinite(r).all() or len(r)<block or min(block,horizon,paths)<1 or min(r)<=-1:
        raise ValueError('Invalid resampling specification')
    rng=np.random.default_rng(701)
    starts=rng.integers(len(r),size=(paths,(horizon+block-1)//block))
    ids=((starts[:,:,None]+np.arange(block))%len(r)).reshape(paths,-1)[:,:horizon]
    wealth=np.cumprod(1+r[ids],axis=1)
    peaks=np.maximum(np.maximum.accumulate(wealth,axis=1),1.)
    dd=(wealth/peaks-1).min(axis=1)
    return dict(paths=paths,horizon=horizon,block=block,seed=701,
        return_p05_p50_p95=np.percentile(wealth[:,-1]-1,[5,50,95]).tolist(),
        drawdown_p05_p50_p95=np.percentile(dd,[5,50,95]).tolist(),
        loss_share=float(np.mean(wealth[:,-1]<1)),dd_beyond_10_share=float(np.mean(dd<-.10)))


def evidence_gate(current,interval,forward_sessions=0,verified_closes=0):
    checks=dict(drawdown=current['drawdown']>-.10,profit_factor=(current['profit_factor_closed'] or 0)>1.5,
                sharpe=(current['sharpe_zero_rf'] or 0)>1.5,beats_matched_lower_bound=interval[0]>0,
                forward_sessions=forward_sessions>=60,verified_closes=verified_closes>=100)
    return dict(checks=checks,observed_forward_sessions=forward_sessions,verified_closes=verified_closes,
                live_execution_enabled=False,status=STATUS,prospective_validated=False)


def replay(z,x,prob,queue,books,options,details):
    new,limits=prepare_variant(z,x,prob,queue,**options)
    def run(model,overlay=None,start=START,end=END,**kw):
        return simulate(model,'industry',240,start,end,core=True,overlay=overlay,**kw)
    a=run(z,trace=True)
    b=run(new,limits,trace=True)
    mask=(z.p.days>=START)&(z.p.days<=END)
    dates=z.p.days[mask]
    assert len(a['path'])==len(b['path'])==len(dates)
    compared={}
    for name,model,overlay,r in [('v060',z,None,a),('v070',new,limits,b)]:
        tests={}
        for k,w in dict(raw=dict(basis='raw'),matched=dict(basis='matched'),delay=dict(lag=1),
              high_cost=dict(cost=.025),terminal_discount=dict(terminal_haircut=.2),
              combined=dict(basis='matched',cost=.025,lag=1,terminal_haircut=.2),
              book=dict(books=books,start=min(books)),strict_book=dict(books=books,start=min(books),strict=True),
              cold_2025_26=dict(start='2025-01-01')).items():
            tests[k]=run(model,overlay,**w)
        path=np.asarray(r['path'])
        compared[name]=dict(continuous=compact(r),stress=tests,
            annual={str(y):summarize(path[np.char.startswith(dates,str(y))]) for y in range(2023,2027)},
            tail_seven=summarize(path[dates>'2026-12-15']),
            monte_carlo=monte_carlo(path))
    # Match the 0.6 daily volatility with trailing observations only. Never lever up.
    # Scale both paths to the smaller realized vol through t-1; cash earns zero.
    aa=np.asarray(a['path'])
    bb=np.asarray(b['path'])
    sa=np.ones_like(aa)
    sb=np.ones_like(bb)
    for i in range(60,len(aa)):
        va,vb=aa[i-60:i].std(),bb[i-60:i].std()
        if min(va,vb)>1e-9:
            sa[i],sb[i]=min(va,vb)/va,min(va,vb)/vb
    pair=paired(bb*sb,aa*sa,reps=10000)
    compared['volatility_matched']=dict(v060=summarize(aa*sa),v070=summarize(bb*sb),paired=pair,
             note='Diagnostic cash scaling, prior 60 sessions only, no leverage or rebalancing charges.')
    compared['paired']=paired(bb,aa,reps=10000)
    basket=passive(z,START,END,.015)
    compared['passive']=compact(basket)
    compared['paired_vs_passive']=paired(bb,basket['path'],reps=10000)
    ablation={}
    for flag in ('model','rotation','flow','guard','sizing','protection','min_fraction'):
        alt,other=prepare_variant(z,x,prob,queue,**{**options,flag:0. if flag=='min_fraction' else False})
        ablation['without_'+flag]=run(alt,other)
    rows=screening(new)
    per_security(new,rows,'industry',240,core=True,overlay=limits)
    for j,row in enumerate(rows):
        row.update(details[row['ins_code']])
        row['v070_entries']=b['per_id'].get(j,0)
        row['v060_entries']=a['per_id'].get(j,0)
        row['v070_isolated']=row.pop('core_isolated')
    assert len({r['ins_code'] for r in rows})==len(new.p.ids)
    counts=dict(Counter(r['v070_isolated']['status'] for r in rows))
    return dict(comparison=compared,cash_reserve=reserve_scenario(new,limits),ablations=ablation,per_security=rows,isolated=counts,
                gate=evidence_gate(b,pair['interval95_bp']),policy=CORE,selected=options)


def reserve_scenario(z,limits):
    """Separate cash reserve, no transfers. Respect the smaller sleeve's actual order sizes."""
    weight=1/3
    out={}
    for k,kw in dict(base={},raw={'basis':'raw'},matched={'basis':'matched'},
                     combined=dict(cost=.025,basis='matched',lag=1,terminal_haircut=.20)).items():
        sim=simulate(z,'industry',240,START,END,capital=weight*CORE['capital_irr'],core=True,
                     trace=True,overlay=limits,**kw)
        curve=(1-weight)+weight*np.r_[1.,np.cumprod(1+np.asarray(sim['path']))]
        out[k]=dict(summarize(curve[1:]/curve[:-1]-1),completed=sim['completed'],
                    paid_cost_irr=sim['paid_cost_irr'],sleeve_fraction=weight)
    return out
