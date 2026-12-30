"""IranMarketLab 0.6.0. Daily-bar research only. No brokerage, remote inference or orders."""
from __future__ import annotations
import argparse
from collections import Counter
from dataclasses import asdict, dataclass
import json
import math
from pathlib import Path

import numpy as np
from market_panel import Panel, SQLITE_SHA, classify, read_db, read_csv

STATUS = 'RESEARCH_ONLY_NO_TRADE'
POLICY = dict(capital_irr=5_000_000_000, max_positions=10, position_weight=.05,
              target_exposure=.50, sector_limit=2, participation=.001,
              min_prior_observed=45, stop=.06, trailing=.09, circuit=.08,
              cooldown=15, min_order_irr=5_000_000, base_order_irr=50_000_000, max_drawdown=.15)
COSTS = (.01, .015, .025)
BASE_COST = .015
YEARS = (2023, 2024, 2025, 2026)
RULES = ('quality_trend', 'pullback', 'low_vol', 'liquid_leaders', 'breadth')
HORIZONS = (20, 40)
# Exploratory extension, created after inspecting the primary results.
CORE = dict(POLICY, max_positions=20, position_weight=.025, sector_limit=3,
            circuit=.12, cooldown=20, stop=.15, trailing=.20)
CORE_GRID = ('low_vol','core_quality','core_blend')
CORE_HOLDS = (80,160,240)


def stable_log_ratio(ratio):
    """Use one binary64 scalar log path. SIMD ulps can flip rolling sums around zero."""
    a=np.asarray(ratio,dtype=np.float64)
    ok=np.isfinite(a)&(a>0)
    out=np.full(a.shape,np.nan,dtype=np.float64)
    out[ok]=np.fromiter(map(math.log,a[ok]),dtype=np.float64,count=int(ok.sum()))
    return out


def rolling_sum(x,w):
    x = np.asarray(x)
    if w<1:
        raise ValueError('bad window')
    c = np.cumsum(x,axis=0,dtype=float)
    c[w:] -= c[:-w].copy()
    return c


@dataclass
class Prepared:
    p: Panel
    trade: np.ndarray
    factor: np.ndarray
    eligible: np.ndarray
    adv: np.ndarray
    order: dict
    risk_on: np.ndarray
    risk_off: np.ndarray
    exposure: np.ndarray
    matched: np.ndarray


def prepare(p):
    """Use trailing market sessions only. Missing bars contribute zero turnover, never a fill."""
    o,h,l,c,last,ref,v = p.bars.transpose(2,0,1)
    trade = np.isfinite(o)
    previous = np.full(c.shape[1],np.nan)
    factor = np.ones_like(c)
    for i in range(len(c)):
        good = trade[i] & np.isfinite(previous)
        factor[i,good] = previous[good]/ref[i,good]
        previous[trade[i]] = c[i,trade[i]]
    # Reconciliation is strictly for accounting sensitivity. No event after i may match.
    matched = np.zeros_like(trade)
    if p.events:
        for i,j in np.argwhere(np.abs(factor-1)>1.e-8):
            k = int(np.flatnonzero(trade[:i,j])[-1])
            matched[i,j] = any(p.days[k]<=dt<=p.days[i] and raw==c[k,j] and adj==ref[i,j]
                               for dt,adj,raw in p.events.get(p.ids[j],()))
    # First listing reference prices or exceptional re-openings are not momentum signals.
    ratio = np.where(trade,c/ref,1.)
    shock = (ratio>1.30)|(ratio<.70)|(factor>10)|(factor<.5)
    r = np.clip(stable_log_ratio(ratio),-.12,.12)
    r[shock] = 0.
    observed = rolling_sum(trade,60)
    adv = rolling_sum(np.where(trade,v,0.),20)/20.
    value = rolling_sum(np.where(trade,c*v,0.),20)/20.
    eligible = ((observed>=POLICY['min_prior_observed']) & trade &
                (rolling_sum(shock,20)==0) & (adv>=1000) &
                (np.arange(len(c))[:,None]>=59))
    r5,r20,r60 = (rolling_sum(r,w) for w in (5,20,60))
    volatility = np.sqrt(np.maximum(0, rolling_sum(r*r,20)/20-(r20/20)**2))
    downside = np.sqrt(rolling_sum(np.minimum(0,r)**2,20)/20)
    # Sector identity is as-of snapshot only, no point-in-time sector history available.
    count = eligible.sum(axis=1)
    med = np.array([np.median(row[mask]) if mask.any() else np.inf
                    for row,mask in zip(value,eligible)])
    leaders = eligible & (value>=med[:,None])
    breadth = (eligible & (r20>0)).sum(axis=1)/np.maximum(1,count)
    market = np.sum(np.where(eligible,r,0),axis=1)/np.maximum(1,count)
    market5 = rolling_sum(market,5)
    market20 = rolling_sum(market,20)
    market_vol = np.sqrt(rolling_sum(market**2,20)/20)
    risk_on = (breadth>=.52) & (market20>0) & (market5>-.025)
    risk_off = (breadth<.38)|(market5<-.045)
    target = POLICY['target_exposure']*np.clip(.012/np.maximum(.001,market_vol),.35,1.)
    order = {}

    def rank(key, valid, score):
        values = np.where(valid,score,-np.inf)
        ix = np.argsort(-values,axis=1,kind='stable')
        order[key] = [row[np.isfinite(values[i,row])].astype(np.int32) for i,row in enumerate(ix)]

    trend = leaders & (r60>0) & (r20>0)
    rank('quality_trend',trend,(r60-r5+.5*r20)/(.012+volatility+downside))
    # Low turnover variants, with a small positive trend tilt. No price target.
    rank('core_quality',leaders & (r60>0),np.log1p(value)-70*downside-35*volatility)
    rank('core_blend',leaders, np.clip(r60,-.20,.20)-7*downside-4*volatility)
    rank('pullback',trend & (r<0) & (r>-.06) & (r20>.03),r20-r)
    rank('low_vol',trend,-downside-.5*volatility)
    rank('liquid_leaders',trend,np.log1p(value))
    rank('breadth',leaders, r5/(volatility+.010)+.2*r20/(downside+.01))
    rank('liquidity',eligible,value)
    # Reference from the failed v0.6 draft, on the same cleaned data and execution engine.
    rank('risk_momentum',leaders & (r60>0) & (market20[:,None]>0),r60/(volatility+.01))
    # Same trend/pullback idea as 0.5, reimplemented on the common calendar.
    b = np.sum((r>0)&trade,axis=1)/np.maximum(1,trade.sum(axis=1))
    rank('legacy_pullback',eligible & (r20>.03) & (r60>0) & (r<0) & (r>-.06)
         & (rolling_sum(b,20)[:,None]/20>.45),r20-r)
    # Leave one name out of its peer group to avoid self-confirmation in small sectors.
    peer = np.zeros_like(r20)
    support = np.zeros_like(r20,dtype=bool)
    for sector in sorted(set(p.sectors)-{'unknown',''}):
        ids = np.flatnonzero(np.array(p.sectors)==sector)
        active = eligible[:,ids]
        n = active.sum(axis=1,keepdims=True)-active.astype(int)
        values = np.where(active,np.clip(r20[:,ids],-.4,.4),0.)
        positive = (values>0).astype(int)
        peer[:,ids] = (values.sum(axis=1,keepdims=True)-values)/np.maximum(n,1)
        support[:,ids] = (n>=3)&((positive.sum(axis=1,keepdims=True)-positive)/np.maximum(n,1)>=.5)
    relative = r20-peer
    resilience = support & (peer>0) & (relative>0) & (r60>0) & (r5>-.035)
    # Risk-off entry restrictions are relaxed ONLY for strong stocks in strong industries.
    quality = np.clip(r60,-.20,.20)-7*downside-4*volatility
    rank('industry',leaders & (~risk_off[:,None] | resilience),quality+
         .25*np.clip(relative,-.10,.10)+.4*np.clip(peer,-.10,.10))
    rank('industry_filter',leaders & (~risk_off[:,None]|resilience),quality)
    return Prepared(p,trade,factor,eligible,adv,order,risk_on,risk_off,target,matched)


@dataclass
class Position:
    qty: float
    cost: float
    due: int
    mark: float
    high: float
    last_seen: int
    proceeds: float = 0.
    exit_reason: str = ''
    entered: int = -1
    initial_atr: float = 0.
    # Carried partial sales do not erase original debit, highs or review date.
    remaining_basis: float = 0.
    scale_left: float = 0.
    stage: int = 0
    residual_peak: float = 1.
    unresolved: int = 0


def summarize(path):
    r = np.asarray(path,float)
    if r.ndim!=1 or not len(r) or not np.isfinite(r).all() or np.any(r<=-1):
        raise ValueError('Invalid return series')
    curve = np.r_[1.,np.cumprod(1+r)]
    draw = curve/np.maximum.accumulate(curve)-1
    sd = r.std()
    return dict(sessions=len(r), **{'return':float(curve[-1]-1)},
                drawdown=float(draw.min()), worst_session=float(r.min()),
                sharpe_zero_rf=float(r.mean()/sd*math.sqrt(240)) if sd>1e-12 else None)


def proxy_fill(z,i,j,strict):
    if strict:
        return 'no_queue_evidence'
    if not z.trade[i,j]:
        return 'halt_or_missing'
    if z.p.bars[i,j,1]<=z.p.bars[i,j,2]:
        return 'one_price'
    if abs(z.factor[i,j]-1)>1.e-8:
        return 'reference_change'
    return ''


def minimum(z,j,policy):
    # Constant conservative scenarios by snapshot board, not a historical tariff feed.
    return policy['base_order_irr'] if z.p.boards[j]=='IFB_BASE' else policy['min_order_irr']


def plan(z,i,rule,positions,nav,cash,risk,paused,policy=None,overlay=None):
    """At close i, reserve fixed budgets without knowing next bar, sale proceeds or fills."""
    policy = POLICY if policy is None else policy
    core = policy is CORE
    if paused or (risk and ((z.risk_off[i] and rule not in ('industry','industry_filter'))
                            if core else not z.risk_on[i])):
        return []
    free = policy['max_positions']-len(positions)
    invested = sum(x.qty*x.mark for x in positions.values())
    budget = min(cash,max(0.,nav*(z.exposure[i] if risk and not core else policy['target_exposure'])-invested))
    sectors = Counter(z.p.sectors[j] for j in positions)
    names = {z.p.names[j] for j in positions}
    enhanced = getattr(overlay,'enhanced',False)
    if enhanced:
        budget=min(budget,max(0.,nav*overlay.target(i)-invested))
    choices = []
    for idx in z.order[rule][i]:
        if free<=0 or budget<policy['min_order_irr']:
            break
        j = int(idx)
        sector = z.p.sectors[j]
        if j in positions or sectors[sector]>=policy['sector_limit'] or z.p.names[j] in names:
            continue
        alloc = min(budget,nav*policy['position_weight'])
        if overlay is not None:
            alloc = min(alloc,nav*overlay.weight(i,j))
        cap = int(z.adv[i,j]*policy['participation'])
        if enhanced and alloc>0 and cap*z.p.bars[i,j,4]>=minimum(z,j,policy):
            alloc*=overlay.diversify(i,j,list(positions)+[v[0] for v in choices])
        if overlay is not None and cap*z.p.bars[i,j,4]<alloc*(overlay.floor(i) if enhanced else overlay.min_fraction):
            continue
        if min(cap*z.p.bars[i,j,4],alloc)<minimum(z,j,policy):
            continue
        choices.append((j,float(alloc),cap))
        budget -= alloc
        sectors[sector] += 1
        names.add(z.p.names[j])
        free -= 1
    # Haircuts run after selection and capacity checks. Never recycle the withheld cash today.
    trim=getattr(overlay,'entry_trim',None)
    if trim is not None:
        choices=trim_choices(choices,trim,i,z,policy)
    ceiling=getattr(overlay,'entry_ceiling',None)
    if ceiling is not None:
        choices=cap_orders(choices,ceiling,i,z,policy)
    return choices


def cap_orders(choices,ceiling,i,z,policy):
    """Only decrease completed allocations. No changes to ranking, exits or capacity checks."""
    result=[]
    for j,amount,cap in choices:
        limit=ceiling(i,j)
        if limit is None:
            result.append((j,amount,cap))
            continue
        if not math.isfinite(limit) or limit<0:
            raise ValueError('Invalid entry ceiling')
        adjusted=min(amount,float(limit))
        if adjusted>=minimum(z,j,policy):
            result.append((j,adjusted,cap))
    return result


def trim_choices(choices,trim,i,z,policy):
    result=[]
    for j,amount,cap in choices:
        scale=float(trim(i,j))
        if not math.isfinite(scale) or not 0<=scale<=1:
            raise ValueError('Entry adjustment cannot lever or create a short position')
        if amount*scale>=minimum(z,j,policy):
            result.append((j,amount*scale,cap))
    return result


def entry_pause(overlay,nav,peak):
    """Optional entry-only brake measured at the previous close."""
    threshold=getattr(overlay,'entry_drawdown',None)
    return threshold is not None and nav<=peak*(1-threshold)


def startup_scale(age,span,cut):
    if age<0 or span<1 or not 0<=cut<1:raise ValueError('Invalid startup schedule')
    return 1-cut*max(0.,1-age/span)


class EntryRecovery:
    """Independent soft peak. Never change the emergency high-water mark."""
    def __init__(self,nav,enabled):
        self.peak=nav
        self.enabled=enabled
        self.flat_since=None
        self.restarts=[]
        self.flat_pauses=0

    def blocked(self,overlay,i,nav,peak,hard,flat,cooldown):
        if hard:
            self.flat_since=None
            self.peak=nav
            return True
        self.peak=max(nav,self.peak)
        halt=entry_pause(overlay,nav,self.peak if self.enabled else peak)
        if not (halt and flat):
            self.flat_since=None
            return halt
        if self.flat_since is None:self.flat_since=i
        if self.enabled and i-self.flat_since>=cooldown:
            self.peak=nav
            self.flat_since=None
            self.restarts.append(i)
            return False
        self.flat_pauses+=1
        return True


def simulate(z,rule,hold,start,end,cost=BASE_COST,strict=False,*,risk=True,
             basis='reference',trace=False,lag=0,terminal_haircut=0.,core=False,capital=None,books=None,overlay=None,action_log=None):
    """Opening proxy. Fills depend on the observed day only as an ex-post feasibility veto."""
    if (hold<1 or not 0<=cost<.10 or basis not in ('reference','raw','matched') or
            not 0<=terminal_haircut<=1 or lag not in (0,1) or rule not in z.order):
        raise ValueError('Bad simulation parameters')
    policy = CORE if core else POLICY
    days, bars = z.p.days, z.p.bars
    ix = np.flatnonzero((days>=start)&(days<=end))
    if not len(ix):
        raise ValueError('Empty period')
    cash = nav = peak = float(policy['capital_irr'] if capital is None else capital)
    if not math.isfinite(cash) or cash<=0:
        raise ValueError('Bad capital')
    initial = cash
    brake=EntryRecovery(nav,getattr(overlay,'recover_flat',False))
    enhanced = getattr(overlay,'enhanced',False)
    if enhanced and (not core or not risk or rule!='industry' or hold!=240):
        raise ValueError('All legacy exit controls are mandatory')
    scale_fills=scale_wait=scale_requests=scale_overrides=0
    sale_pnl=scale_pnl=0.
    sale_log=[]
    half = cost/2
    positions, closed, path, exposure, audit = {}, [], [], [], []
    blocked, exits, by_id = Counter(), Counter(), Counter()
    attempts = switches = events = matched = extreme = partial = forced_wait = 0
    costs = 0.
    ledger = []
    pause_until = -1
    circuit = False
    pending = []
    def execution(i,j,side):
        if books is None:
            fail = proxy_fill(z,i,j,strict)
            if fail:
                return fail,0.,0
            return '',float(bars[i,j,0]),int(bars[i,j,6]*policy['participation'])
        if strict:
            return 'no_queue_evidence',0.,0
        if not z.trade[i,j] or abs(z.factor[i,j]-1)>1e-8:
            return 'halt_or_reference',0.,0
        obs=books.get(str(days[i]),{}).get('quotes',{}).get(z.p.ids[j])
        if obs is None:
            return 'missing_book',0.,0
        try:
            if 'stats' in books.get(str(days[i]),{}):
                if side not in obs:
                    return (obs.get('status') if isinstance(obs.get('status'),str) and obs.get('status') else 'invalid_book'),0.,0
                px,qty=map(float,obs[side])
            else:
                if obs.get('status')!='two_sided':
                    return (obs.get('status') if isinstance(obs.get('status'),str) and obs.get('status') else 'invalid_book'),0.,0
                field='ask' if side=='buy' else 'bid'
                px=float(obs[field])
                bid,ask=float(obs['bid']),float(obs['ask'])
                vol,shown=float(obs['observed_volume']),float(obs[field+'_volume'])
                if not all(map(math.isfinite,(bid,ask,vol,shown))) or not (0<bid<ask and vol>0 and shown>0):
                    return 'invalid_book',0.,0
                qty=min(shown*.10,vol*policy['participation'])
            if not (math.isfinite(px) and math.isfinite(qty) and px>0 and qty>=0):
                return 'invalid_book',0.,0
            return '',px,int(qty)
        except (ValueError,TypeError,KeyError,OverflowError,AttributeError):
            return 'invalid_book',0.,0

    for t in ix:
        i = int(t)
        prior = i-1
        if prior<0:
            path.append(0.)
            exposure.append(0.)
            continue
        if risk and not circuit and nav<=peak*(1-policy['circuit']):
            circuit = True
            pause_until = i + policy['cooldown']
            switches += 1
        if circuit and i>=pause_until and not positions:
            peak = nav
            circuit = False
        # Sell orders persist until filled, even if the market recovers.
        for j,pos in positions.items():
            if pos.exit_reason:
                continue
            equity = pos.qty*pos.mark*(1-half)+pos.proceeds
            if circuit:
                pos.exit_reason = 'circuit'
            elif risk and equity<=pos.cost*(1-policy['stop']):
                pos.exit_reason = 'loss'
            elif risk and equity<=pos.high*(1-policy['trailing']):
                pos.exit_reason = 'trailing'
            elif risk and not core and z.risk_off[prior]:
                pos.exit_reason = 'regime'
            elif risk and overlay is not None and (reason := overlay.exit(prior,j,pos,equity)):
                pos.exit_reason = reason
            elif i>=pos.due:
                # At review, renew qualifying holdings. Never sell simply to rebuy the name.
                if core and j in z.order.get('renewal',z.order[rule])[prior][:policy['max_positions']*3]:
                    pos.due = i+hold
                else:
                    pos.exit_reason = 'time' 
            if enhanced:
                if pos.exit_reason:
                    if pos.scale_left>0:
                        scale_overrides+=1
                    pos.scale_left=0.
                elif pos.scale_left<=0:
                    pos.scale_left=overlay.scale(prior,j,pos,half)
                    if pos.scale_left>0:
                        scale_requests+=1
                        pos.stage+=1
        paused = risk and brake.blocked(overlay,i,nav,peak,circuit,not positions,policy['cooldown'])
        choices = plan(z,prior,rule,positions,nav,cash,risk,paused,policy,overlay)
        if choices and getattr(overlay,'startup',None) is not None:
            factor_at_start=startup_scale(i-int(ix[0]),*overlay.startup)
            choices=trim_choices(choices,lambda day,j:factor_at_start,prior,z,policy)
        if lag:
            old, pending = pending, choices
            # Delayed requests expire if no longer in the prior close's plan.
            allowed = {j:(b,n) for j,b,n in choices}
            choices = [(j,min(b,allowed[j][0]),min(n,allowed[j][1])) for j,b,n in old if j in allowed]
        if trace:
            audit.append((str(days[i]),choices,sorted(j for j,x in positions.items() if x.exit_reason)))
        # No reserve is replenished from this morning's executions.
        for j,pos in list(positions.items()):
            factor = float(z.factor[i,j])
            if abs(factor-1)>1e-8:
                if action_log is not None:
                    action_log.append((i,j,float(pos.qty),bool(z.matched[i,j])))
                events += 1
                extreme += int(factor>10 or factor<.5)
                matched += int(z.matched[i,j])
                pos.unresolved += int(not z.matched[i,j])
                if basis=='reference' or (basis=='matched' and z.matched[i,j]):
                    # Synthetic fractional reinvestment. Never represented as issued shares.
                    pos.qty *= factor
                    pos.scale_left *= factor
            scaling=not pos.exit_reason and pos.scale_left>0
            if not pos.exit_reason and not scaling:
                continue
            why,px,available = execution(i,j,'sell')
            if why:
                if scaling:
                    scale_wait+=1
                blocked['sell_'+why] += 1
                forced_wait += 1
                continue
            cap = min(int(z.adv[prior,j]*policy['participation']),available)
            q = min(pos.qty,cap,pos.scale_left if scaling else pos.qty)
            if q<=0:
                if scaling:
                    scale_wait+=1
                blocked['sell_size'] += 1
                forced_wait += 1
                continue
            amount = float(q*px)
            costs += amount*half
            cash += amount*(1-half)
            pos.proceeds += amount*(1-half)
            sold_basis=pos.remaining_basis*(q/pos.qty)
            realized=amount*(1-half)-sold_basis
            sale_pnl+=realized
            pos.remaining_basis-=sold_basis
            if scaling:
                scale_fills+=1
                scale_pnl+=realized
                pos.scale_left=max(0.,pos.scale_left-q)
                if pos.scale_left<1e-9:
                    pos.scale_left=0.
            if trace:
                sale_log.append((str(days[i]),j,q,px,realized,'stage_'+str(pos.stage) if scaling else pos.exit_reason))
            pos.qty -= q
            if pos.qty<=1.e-10:
                closed.append(pos.proceeds/pos.cost-1)
                ledger.append((pos.entered,i,j,pos.proceeds-pos.cost,pos.exit_reason))
                exits[pos.exit_reason] += 1
                del positions[j]
            elif not scaling or pos.scale_left>0:
                partial += 1
        for j,budget,cap in choices:
            attempts += 1
            why,px,available = execution(i,j,'buy')
            if why:
                blocked['buy_'+why] += 1
                continue
            q = min(int(budget/(px*(1+half))),cap,available)
            if q*px<minimum(z,j,policy):
                blocked['buy_size'] += 1
                continue
            debit = q*px*(1+half)
            cash -= debit
            costs += q*px*half
            positions[j] = Position(q,debit,i+hold,px,debit,i,entered=i,remaining_basis=debit,
                                    initial_atr=float(overlay.atr[prior,j]) if overlay is not None else 0.)
            by_id[j] += 1
        if cash<-.0001 or len(positions)>policy['max_positions']:
            raise ArithmeticError('Budget violation')
        for j,pos in positions.items():
            if z.trade[i,j]:
                pos.mark = float(bars[i,j,4])
                pos.last_seen = i
            pos.high = max(pos.high,pos.qty*pos.mark*(1-half)+pos.proceeds)
            if enhanced and pos.remaining_basis>0:
                pos.residual_peak=max(pos.residual_peak,pos.qty*pos.mark*(1-half)/pos.remaining_basis)
        marked = sum(x.qty*x.mark*(1-half) for x in positions.values())
        nxt = cash+marked
        if i==ix[-1]:
            nxt -= marked*terminal_haircut
        path.append(nxt/nav-1)
        exposure.append(marked/(cash+marked))
        nav = nxt
        peak = max(peak,nav)
    result = dict(summarize(path),rule=rule,hold=hold,cost=cost,risk=risk,core=core,
        basis=basis,strict=strict,book_proxy=books is not None,entry_delay=lag,terminal_haircut=terminal_haircut,
        attempts=attempts,entries=sum(by_id.values()),completed=len(closed),
        win_rate=sum(v>0 for v in closed)/len(closed) if closed else None,
        average_position=float(np.mean(closed)) if closed else None,
        worst_position=min(closed) if closed else None,exits=dict(exits),
        open_positions=len(positions),open_value_fraction=exposure[-1],
        open_exit_requests=sum(bool(x.exit_reason) for x in positions.values()),
        max_end_stale_sessions=max([int(ix[-1])-x.last_seen for x in positions.values()] or [0]),
        traded_unique=len(by_id),reference_events=events,matched_events=matched,extreme_reference_events=extreme,
        max_marked_exposure=max(exposure),mean_exposure=float(np.mean(exposure)),
        blocked=dict(blocked),delayed_exit_sessions=forced_wait,partial_sells=partial,
        circuit_activations=switches,paid_cost_irr=round(costs,2),
        first_day=str(days[ix[0]]),last_day=str(days[ix[-1]]))
    if trace and getattr(overlay,'entry_drawdown',None) is not None:
        result.update(flat_entry_pauses=brake.flat_pauses,entry_restarts=[str(days[k]) for k in brake.restarts])
    wins = sum(max(0,x[3]) for x in ledger)
    losses = -sum(min(0,x[3]) for x in ledger)
    result.update(profit_factor_closed=wins/losses if losses>0 else None,
                  closed_pnl_irr=round(wins-losses,2))
    mark_pnl=sum(p.qty*p.mark*(1-half)*(1-terminal_haircut)-p.remaining_basis for p in positions.values())
    if not math.isclose(nav-initial,sale_pnl+mark_pnl,rel_tol=1e-9,abs_tol=.05):
        raise ArithmeticError('Sale and remaining lot P&L mismatch')
    result.update(realized_including_partial_irr=round(sale_pnl,2),unrealized_irr=round(mark_pnl,2),
          scale_requests=scale_requests,scale_fills=scale_fills,scale_waits=scale_wait,
          scale_pnl_irr=round(scale_pnl,2),scale_overrides=scale_overrides,
          pending_scale=sum(x.scale_left>0 for x in positions.values()))
    if trace:
        result.update(sales=sale_log,holdings=[dict(ins_code=z.p.ids[j],symbol=z.p.names[j],
          entered=str(days[v.entered]),stage=v.stage,pending=v.exit_reason,unmatched=v.unresolved,
          marked_irr=round(v.qty*v.mark*(1-half),2),remaining_basis_irr=round(v.remaining_basis,2),
          unrealized_irr=round(v.qty*v.mark*(1-half)*(1-terminal_haircut)-v.remaining_basis,2))
          for j,v in positions.items()])
        result.update(ledger=ledger,path=path,orders=audit,per_id=dict(by_id),exposure=exposure)
    return result


def paired(a,b,block=20,reps=3000):
    """Moving-block bootstrap of mean paired daily differences. Not a forecast."""
    x = np.array(a,dtype=float)-np.array(b,dtype=float)
    if len(a)!=len(b) or len(x)<block or block<1:
        raise ValueError('unaligned or insufficient series')
    rng = np.random.default_rng(606)
    n = len(x)
    starts = rng.integers(0,n,size=(reps,math.ceil(n/block)))
    indices = ((starts[:,:,None]+np.arange(block))%n).reshape(reps,-1)[:,:n]
    means = x[indices].mean(axis=1)*1e4
    return dict(block_sessions=block,replicates=reps,mean_daily_excess_bp=float(x.mean()*1e4),
                interval95_bp=np.percentile(means,[2.5,97.5]).tolist())


def screening(z):
    """All input identifiers, including IPOs with no rank, receive the same descriptive checks."""
    out = []
    for j,code in enumerate(z.p.ids):
        valid = np.flatnonzero(z.trade[:,j])
        recent = valid[z.p.days[valid]>='2023']
        row = dict(ins_code=code,symbol=z.p.names[j],board=z.p.boards[j],
                   bars=len(valid),holdout_bars=len(recent),
                   eligible_days=int(z.eligible[z.p.days>='2023',j].sum()))
        row['first'] = str(z.p.days[valid[0]]) if len(valid) else None
        row['last'] = str(z.p.days[valid[-1]]) if len(valid) else None
        # Descriptive one-session open-to-last probe on every tradable session, not a portfolio.
        a = z.p.bars[recent,j]
        ok = a[:,1]>a[:,2]
        row['single_price_days'] = int((~ok).sum())
        row['probe_days'] = int(ok.sum())
        returns = (a[ok,4]/a[ok,0])*(1-BASE_COST/2)/(1+BASE_COST/2)-1
        row['mean_probe_net'] = float(np.mean(returns)) if len(returns) else None
        row['probe_positive_fraction'] = float(np.mean(returns>0)) if len(returns) else None
        out.append(row)
    return out


def choose(z):
    """Freeze the development winner on 2016-2022. Always disclose the rejected alternatives."""
    rows = []
    for rule in RULES:
        for hold in HORIZONS:
            annual = []
            for year in range(2016,2023):
                r = simulate(z,rule,hold,f'{year}-01-01',f'{year}-12-31',.025)
                annual.append({k:r[k] for k in ('return','drawdown','completed','open_positions')} | {'year':year})
            net = np.array([a['return'] for a in annual])
            dd = np.array([a['drawdown'] for a in annual])
            # Avoid relying on one long bull market. Include bad years and small samples.
            score = np.median(np.log1p(net))+.5*np.min(net)+np.min(dd)+np.mean(dd)
            observed = min(a['completed'] for a in annual)
            rows.append(dict(rule=rule,hold=hold,score=float(score),yearly=annual,
                             worst_completed=observed,positive_years=int((net>0).sum())))
    rows.sort(key=lambda r:(r['worst_completed']>=15,r['score']),reverse=True)
    return (rows[0]['rule'],rows[0]['hold']),rows


def passive(z,start,end,cost):
    """Initial equal weight, fixed fractional units. A reference index, not an executable basket."""
    ix = np.flatnonzero((z.p.days>=start)&(z.p.days<=end))
    if not len(ix) or ix[0]==0:
        raise ValueError('Missing passive history')
    first = int(ix[0])
    mask = z.eligible[first-1]
    invest = POLICY['target_exposure']
    half = cost/2
    n = int(mask.sum())
    qty = np.zeros_like(mask,dtype=float)
    cash = 1.
    for j in np.flatnonzero(mask):
        if not proxy_fill(z,first,j,False):
            qty[j] = invest/n/(z.p.bars[first,j,0]*(1+half))
            cash -= invest/n
    mark = np.zeros(len(qty))
    nav = 1.
    path = []
    for i in ix:
        if i!=first:
            qty *= z.factor[i]
        mark[z.trade[i]] = z.p.bars[i,z.trade[i],4]
        nxt = cash+np.dot(mark,qty)*(1-half)
        path.append(float(nxt/nav-1))
        nav = nxt
    return dict(summarize(path),initial_eligible=n,initial_filled=int((qty>0).sum()),
                allocated=float(1-cash),path=path)


def per_security(z,rows,rule,hold,core=False,overlay=None):
    """Isolate each ID. No substitutions. Keep every rejection and every no-fill."""
    from dataclasses import replace
    # In each simulation only this ID may be chosen. Same liquidity, signal and budget tests.
    inside = (z.p.days>='2023') & (z.p.days<'2027')
    first = max(0,int(np.argmax(inside))-1)
    membership = np.zeros_like(z.trade)
    for i,ids in enumerate(z.order[rule]):
        membership[i,ids] = True
    blank = [()] * len(z.trade)
    for j,row in enumerate(rows):
        which = np.flatnonzero(membership[first:,j])+first
        orders = blank.copy()
        for i in which:
            orders[i] = (j,)
        single = replace(z,order={rule:orders,'renewal':z.order.get('renewal',z.order[rule])})
        sim = simulate(single,rule,hold,'2023-01-01','2026-12-31',core=core,overlay=overlay)
        output = 'core_isolated' if core else 'isolated'
        row[output] = {k:sim[k] for k in ('return','drawdown','entries','attempts','completed',
                                                    'open_positions','reference_events')}
        row[output]['status'] = ('filled_proxy' if sim['entries'] else
             'blocked_or_small' if sim['attempts'] else
             'no_valid_bars' if not row['holdout_bars'] else
             'never_eligible' if not row['eligible_days'] else 'no_entry')


def compact(sim):
    return {k:v for k,v in sim.items() if k not in ('path','per_id','orders','exposure','ledger','sales','holdings')}


def gate(report):
    return dict(status=STATUS,live_execution_enabled=False,
                prospective_validated=False,execution_validated=False,
                coverage=report.get('data',{}).get('priced_candidates'),
                concerns=report.get('concerns',[]))


def choose_core(z):
    """Exploratory. Rank by conservative return and downside in two contiguous subperiods."""
    dev = []
    for rule in CORE_GRID:
        for hold in CORE_HOLDS:
            scores = []
            windows = []
            for start,end in [('2016-01-01','2019-12-31'),('2020-01-01','2022-12-31')]:
                for delay in (0,1):
                    v = simulate(z,rule,hold,start,end,.025,core=True,lag=delay)
                    annual = (1+v['return'])**(240/v['sessions'])-1
                    scores.append(annual+v['drawdown'])
                    windows.append({k:v[k] for k in ('return','drawdown','completed','entries',
                                                    'first_day','last_day','entry_delay')})
            score = .5*min(scores)+.5*np.mean(scores)
            dev.append(dict(rule=rule,hold=hold,score=float(score),windows=windows))
    dev.sort(key=lambda s:s['score'],reverse=True)
    return (dev[0]['rule'],dev[0]['hold']),dev


def run(p):
    if p.days[0]>'2015-01-31' or p.days[-1]<'2026-01-01':
        raise ValueError('2015 warm-up through 2026 required for frozen evaluation')
    # Keep the development and holdout clocks separate. Later bars never enter choose().
    from dataclasses import replace
    def section(start,end):
        m = (p.days>=start)&(p.days<end)
        return prepare(replace(p,days=p.days[m],bars=p.bars[m]))
    training = section('2015','2023')
    (rule,hold),dev = choose(training)
    (cr,ch),second_dev = choose_core(training)
    del training
    z = section('2022','2027')
    rows = screening(z)
    nvalid = np.isfinite(p.bars[:,:,0])
    for j,row in enumerate(rows):
        valid = np.flatnonzero(nvalid[:,j])
        row['bars'] = len(valid)
        row['first'] = str(p.days[valid[0]]) if len(valid) else None
        row['last'] = str(p.days[valid[-1]]) if len(valid) else None
    start,end = '2023-01-01','2026-12-31'
    def sim(**kwargs):
        return simulate(z,rule,hold,start,end,trace=True,**kwargs)
    main = sim()
    others = {
        'same_rule_no_overlay':sim(risk=False),
        'same_regime_liquidity':simulate(z,'liquidity',hold,start,end,risk=True,trace=True),
        'liquidity':simulate(z,'liquidity',hold,start,end,risk=False,trace=True),
        'legacy_pullback_10':simulate(z,'legacy_pullback',10,start,end,risk=False,trace=True),
        'draft_risk_momentum_20':simulate(z,'risk_momentum',20,start,end,risk=False,trace=True),
        'equal_weight_fractional':passive(z,start,end,BASE_COST)
    }
    stress = {'cost_1pct':sim(cost=.01),'cost_2_5pct':sim(cost=.025),
              'matched_only':sim(basis='matched'),'raw_no_reinvestment':sim(basis='raw'),
              'delay_confirm_one_session':sim(lag=1),
              'unresolved_haircut_20pct':sim(terminal_haircut=.20),
              'combined':sim(cost=.025,lag=1,terminal_haircut=.20),
              'strict':sim(strict=True)}
    def second(**kwargs):
        return simulate(z,cr,ch,start,end,trace=True,core=True,**kwargs)
    core = second()
    core_stress = {'cost_1pct':second(cost=.01),'cost_2_5pct':second(cost=.025),
                   'matched_only':second(basis='matched'),'raw_no_reinvestment':second(basis='raw'),
                   'delay_confirm_one_session':second(lag=1),
                   'unresolved_haircut_20pct':second(terminal_haircut=.20),
                   'combined':second(cost=.025,lag=1,terminal_haircut=.20),
                   'strict':second(strict=True),'no_overlay':second(risk=False),
                   'liquidity':simulate(z,'liquidity',ch,start,end,core=True,trace=True)}
    # Static 50/50 allocation to two separately funded sleeves. Each gets half of the
    # total capital BEFORE sizing orders. No transfer, automatic rebalancing or netting.
    def balanced(total=POLICY['capital_irr'],**kwargs):
        capital = total/2
        a = sim(capital=capital,**kwargs)
        b = second(capital=capital,**kwargs)
        curve = (np.cumprod(1+np.array(a['path']))+np.cumprod(1+np.array(b['path'])))*.5
        returns = curve/np.r_[1.,curve[:-1]]-1
        timeline = z.p.days[(z.p.days>=start)&(z.p.days<=end)]
        ann = {str(year):summarize(returns[np.char.startswith(timeline,str(year))]) for year in YEARS}
        return dict(summarize(returns),path=returns.tolist(),first=compact(a),second=compact(b),
                    capital_irr=total,annual=ann,
                    distinct_ids=len(set(a['per_id'])|set(b['per_id'])),
                    entries=a['entries']+b['entries'],open_positions=a['open_positions']+b['open_positions'],
                    completed=a['completed']+b['completed'])
    mix = balanced()
    mix_stress = {k:compact(balanced(**opts)) for k,opts in {
        'cost_1pct':dict(cost=.01),'cost_2_5pct':dict(cost=.025),
        'delay_confirm_one_session':dict(lag=1),
        'matched_only':dict(basis='matched'),'raw_no_reinvestment':dict(basis='raw'),
        'combined':dict(cost=.025,lag=1,terminal_haircut=.20),'strict':dict(strict=True),
        'combined_matched':dict(cost=.025,lag=1,terminal_haircut=.20,basis='matched'),
        'combined_raw':dict(cost=.025,lag=1,terminal_haircut=.20,basis='raw'),
        'capital_1bn':dict(total=1_000_000_000),'capital_100m':dict(total=100_000_000)}.items()}
    core_pairs = {k:paired(core['path'],s['path']) for k,s in
                  {'primary':main,'liquidity':core_stress['liquidity'],
                   'no_overlay':core_stress['no_overlay'],
                   'equal_weight_fractional':others['equal_weight_fractional']}.items()}
    folds = []
    timeline = z.p.days[(z.p.days>=start)&(z.p.days<=end)]
    for year in YEARS:
        lo,hi = f'{year}-01-01',f'{year}-12-31'
        holdout = {str(c):simulate(z,rule,hold,lo,hi,c) for c in COSTS}
        fixed = simulate(z,'risk_momentum',20,lo,hi,risk=False)
        bench = simulate(z,'liquidity',hold,lo,hi,risk=True)
        test = holdout[str(BASE_COST)]
        passed = (test['return']>max(0.,bench['return']) and
                  test['drawdown']>=-POLICY['max_drawdown'] and test['completed']>=20
                  and holdout['0.025']['return']>0)
        m = (timeline>=lo)&(timeline<=hi)
        folds.append(dict(year=year,selected=[rule,hold],candidate_count=len(dev),
                          qualified_count=int(passed),holdout=holdout,fixed_reference=fixed,
                          matched_liquidity=bench,proxy_pass=passed,
                          balanced_continuous=summarize(np.asarray(mix['path'])[m]),
                          core_continuous=summarize(np.asarray(core['path'])[m]),
                          continuous=summarize(np.asarray(main['path'])[m]),
                          same_rule_no_overlay=summarize(np.asarray(others['same_rule_no_overlay']['path'])[m])))
    pairs = {k:paired(main['path'],s['path']) for k,s in others.items()}
    for j,row in enumerate(rows):
        row['portfolio_entries'] = main['per_id'].get(j,0)
        row['core_entries'] = core['per_id'].get(j,0)
    per_security(z,rows,rule,hold)
    per_security(z,rows,cr,ch,core=True)
    core_runs = [r['core_isolated'] for r in rows if r['core_isolated']['entries']]
    exploratory = dict(label='Exploratory after seeing the primary evaluation. No independent holdout.',
                       policy=CORE,development=second_dev,selected=[cr,ch],continuous=compact(core),
                       stress={k:compact(v) for k,v in core_stress.items()},paired_blocks=core_pairs,
                       isolated_outcomes=dict(Counter(r['core_isolated']['status'] for r in rows)),
                       isolated_positive=sum(x['return']>0 for x in core_runs),
                       isolated_negative=sum(x['return']<0 for x in core_runs))
    single = [r['isolated'] for r in rows if r['isolated']['entries']]
    coverage = dict(changes_in_test=int(((np.abs(z.factor-1)>1.e-8)&(z.p.days[:,None]>='2023')).sum()),
                    matched_in_test=int(z.matched[z.p.days>='2023'].sum()),
                    identifiers_evaluated=len(rows),valid_holdout=sum(r['holdout_bars']>0 for r in rows),
                    eligible=sum(r['eligible_days']>0 for r in rows),
                    probe_testable=sum(r['probe_days']>0 for r in rows),
                    probe_days=sum(r['probe_days'] for r in rows),
                    isolated_outcomes=dict(Counter(r['isolated']['status'] for r in rows)),
                    isolated_positive=sum(x['return']>0 for x in single),
                    isolated_negative=sum(x['return']<0 for x in single),
                    portfolio_traded=main['traded_unique'])
    concerns = ['Historical membership, share changes, queues, costs and settlement unverified.',
                'Retrospective research only. No prospective fills. No guaranteed profits.']
    if not all(f['proxy_pass'] for f in folds):
        concerns.append('Not all four yearly proxy tests passed.')
    if any(x['interval95_bp'][0]<=0 for x in pairs.values()):
        concerns.append('Excess returns are not robust against every comparator.')
    if main['open_positions'] or main['reference_events']:
        concerns.append('Open positions or synthetic reference adjustments remain.')
    if stress['combined']['return']<=0:
        concerns.append('Combined stress lost capital.')
    curves = {k:np.cumprod(1+np.asarray(v['path'])).tolist()
              for k,v in {'controlled':main,'exploratory':core,'balanced':mix,**others,**stress}.items()}
    combo = dict(label='Exploratory 50/50 separate books, no netting. Sector limits apply per sleeve.',
                 continuous=compact(mix),stress=mix_stress,
                 paired_blocks={k:paired(mix['path'],v['path']) for k,v in others.items()})
    if mix_stress['matched_only']['drawdown'] < -POLICY['max_drawdown']:
        concerns.append('Balanced proxy exceeds the loss threshold under matched-only adjustments.')
    if p.stats.get('sha256')==SQLITE_SHA and (len(rows)!=799 or coverage['valid_holdout']!=799):
        raise ValueError('Expected 799 individually audited histories in pinned sample')
    return dict(balanced=combo,version='0.6.0',status=STATUS,execution_validated=False,prospective_validated=False,
                data=p.stats,coverage=coverage,exploratory=exploratory,policy=POLICY,development=dev,
                selected=[rule,hold],development_years=[2016,2022],holdout_years=[2023,2026],
                continuous=compact(main),comparators={k:compact(v) for k,v in others.items()},
                stress={k:compact(v) for k,v in stress.items()},paired_blocks=pairs,
                folds=folds,strict_2026=simulate(z,rule,hold,'2026-01-01',end,strict=True),
                concerns=concerns,per_security=rows,dates=timeline.tolist(),curves=curves)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='cmd',required=True)
    d = sub.add_parser('db')
    d.add_argument('sqlite')
    d.add_argument('--sha256',default=SQLITE_SHA)
    f = sub.add_parser('csv')
    f.add_argument('files',nargs='+')
    g = sub.add_parser('gate')
    g.add_argument('report')
    for command in (d,f):
        command.add_argument('--out',type=Path)
    args = parser.parse_args()
    if args.cmd=='gate':
        print(json.dumps(gate(json.loads(Path(args.report).read_text(encoding='utf-8'))),indent=2))
        return
    p = read_db(args.sqlite,sha=args.sha256) if args.cmd=='db' else read_csv(args.files)
    report = run(p)
    s = json.dumps(report,allow_nan=False,ensure_ascii=False,sort_keys=True,indent=2)
    if args.out:
        args.out.write_text(s+'\n',encoding='utf-8')
    else:
        print(s)


if __name__=='__main__':
    main()
