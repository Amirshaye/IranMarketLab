"""Explicit exploratory grid. Show all trials and all non-promotions."""
from __future__ import annotations
import numpy as np
from dataclasses import asdict
from strategy080 import Settings,variant
from universe_research import simulate


def evaluate(m,controls,start='2023',end='2026-12-29',**params):
    return simulate(m,'industry',240,start,end,core=True,overlay=controls,**params)


def scenarios():
    return {'base':{},'matched':dict(basis='matched'),
            'combined':dict(basis='matched',cost=.025,lag=1,terminal_haircut=.2)}


def grid():
    for floor in (.25,.5,.75):
        for tilt in (.15,.6,1.25):
            for stage in (.06,.15):
                yield Settings(shift=tilt,capacity=floor,scale=stage,throttle=.65)


def assess(case):
    return {k:case[k] for k in ('return','drawdown','win_rate','completed','realized_including_partial_irr',
             'profit_factor_closed','mean_exposure','sharpe_zero_rf','scale_fills')}


def choose(base,legacy,x,ctx):
    rows=[]
    for options in grid():
        model,lim=variant(base,legacy,x,ctx,options)
        trial={k:assess(evaluate(model,lim,end='2024-12-31',**kw)) for k,kw in scenarios().items()}
        scores=[np.log1p(t['return'])+1.1*t['drawdown']+.50*t['realized_including_partial_irr']/5e9
                for t in trial.values()]
        rows.append(dict(params=asdict(options),validation=trial,
                   score=float(.60*np.mean(scores)+.40*min(scores)),
                   adequate=min(v['completed'] for v in trial.values())>=30))
    eligible=[t for t in rows if t['adequate']]
    if not eligible:
        raise ValueError('No adequate development trials')
    winner=max(eligible,key=lambda a:a['score'])
    return Settings(**winner['params']),rows


def confirmed_grid():
    for scale in (.08,.20):
        for tilt in (.05,.20,.50):
            for throttle in (.4,1.):
                yield Settings(scale=scale,shift=tilt,throttle=throttle,confirmation=True,protect_trend=True)


def exploratory_grid():
    yield from grid()
    for floor in (.25,.5,.75):
        for tilt in (.15,.6,1.25):
            for risk in (False,True):
                yield Settings(scale=.10,shift=tilt,capacity=floor,adaptive_capacity=True,
                               protect_trend=True,risk_budget=risk,throttle=1.)
    yield from confirmed_grid()


def full_comparison(base,legacy,x,ctx):
    """A retrospective frontier. No unseen-period claim or automatic strategy promotion."""
    reference={k:assess(evaluate(base,legacy,**kw)) for k,kw in scenarios().items()}
    rows=[]
    for opt in exploratory_grid():
        m,l=variant(base,legacy,x,ctx,opt)
        trials={k:assess(evaluate(m,l,**kw)) for k,kw in scenarios().items()}
        # Prefer a smaller base drawdown and stronger downside path. Then maximize the
        # weakest relative wealth of the three scenarios, net of a drawdown penalty.
        permitted=(trials['base']['drawdown']>=reference['base']['drawdown']
            and trials['combined']['drawdown']>=reference['combined']['drawdown']
            and trials['combined']['return']>=reference['combined']['return'])
        score=min((1+v['return'])/(1+reference[k]['return']) for k,v in trials.items())
        score+=.5*min(t['drawdown'] for t in trials.values())
        rows.append(dict(params=asdict(opt),scenarios=trials,eligible=permitted,score=score))
    permitted=[r for r in rows if r['eligible']]
    best=max(permitted or rows,key=lambda row:row['score'])
    return Settings(**best['params']),rows
