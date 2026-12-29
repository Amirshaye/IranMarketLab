"""v0.5 capital-constrained swing research. No orders; OHLC proxy is never verified execution."""
from __future__ import annotations
import argparse, collections, hashlib, json, math, statistics
from pathlib import Path
import quant_model as q
import market_engine as me

POLICY={'capital_irr':100_000_000,'max_position':.20,'max_exposure':.40,'participation':.001,'max_positions':2,'stress_costs':[.01,.015,.025],'minimum_completed':20,'maximum_drawdown':.12}
RULES=('trend_pullback','trend','reversal','breakout','relative_strength','rotation','passive')
HOLD=(3,5,10,20)
def score(rule,x):
    r1,r2,r5,r10,r20,r50,vol5,vol20,vr,rg,cl,lv,gap,st,breadth,m,b20,m20,rel,disp,n=x
    # Fixed, interpretable rules; no threshold fitted using 2026.
    if rule=='passive': return 0.
    if rule=='trend_pullback': return r20-r1 if r20>.03 and r50>0 and -.06<r1<0 and b20>.45 else None
    if rule=='trend': return r20 if r20>.04 and r50>0 and m20>0 else None
    if rule=='reversal': return -r5 if r5<-.05 and r20>-.20 and r1>0 and cl>0 else None
    if rule=='breakout': return r10 if r5>.02 and r20>.04 and vr>0 and cl>.3 and b20>.5 else None
    if rule=='relative_strength': return r20+rel if r20>0 and rel>0 and b20>.50 else None
    if rule=='rotation': return r50 if r50>0 and m20>.02 and r1>0 else None
    raise ValueError('unknown rule')

def prepare(files):
    rows,latest,prov,_=me.panel(files)
    # Features must be available independently of observed future targets. Recompute from all
    # bars (panel() filters outcome rows with zero target volume, which would leak availability).
    series={Path(f).name.split('.')[0]:q.load(f)[0] for f in files}
    days=sorted({str(b[0]) for s in series.values() for b in s if b[5]>0})
    daybars=collections.defaultdict(dict); prior={}; features=collections.defaultdict(dict); discontinuities=set()
    for symbol,bars in series.items():
        for i,b in enumerate(bars):
            d=str(b[0]); daybars[d][symbol]=b
            if i:
                prior[d,symbol]=bars[i-1]
                if abs(b[6]/bars[i-1][4]-1)>.02:discontinuities.add((d,symbol))
    hist=[];mean=[]
    for d in days:
        rs=[q.clip(b[4]/b[6]-1,-.5,.5) for b in daybars[d].values() if b[5]>0]
        breadth=sum(r>0 for r in rs)/len(rs);m=q.avg(rs);hist.append(breadth);mean.append(m)
        features[d]['_panel']=[breadth,m,q.avg(hist[-20:]),sum(mean[-20:]),statistics.pstdev(rs),math.log1p(len(rs))]
    for symbol,bars in series.items():
        for r in q.features(bars,include_last=True):
            d=r['feature_date']
            if d not in features or daybars[d][symbol][5]<=0:continue
            b,m,b20,m20,disp,n=features[d]['_panel'];x=r['x']
            features[d][symbol]=x+[b,m,b20,m20,x[0]-m,disp,n]
    return days,daybars,features,prior,discontinuities,prov

def simulate(prepared,rule,hold,start,end,cost,strict=False):
    if hold<1 or not 0<=cost<.1:raise ValueError('invalid simulation settings')
    days,bars,features,prior,breaks,_=prepared
    window=[i for i,d in enumerate(days) if start<=d<=end]
    if not window:raise ValueError('empty window')
    cap=POLICY['capital_irr'];cash=float(cap);positions={};peak=cap;nav=cap;path=[];closed=[];blocked=collections.Counter();orders=0;bad=set();maxexp=0.;invested_days=0
    # Split assumed all-in round-trip cost equally; separate fee and 0.1% slippage per side.
    slip=min(.001,cost/2); fee=cost/2-slip
    def fill(d,s,side):
        b=bars[d].get(s);p=prior.get((d,s))
        if not b or not p or b[5]<=0:return None,'halt_or_missing'
        if strict:return None,'queue_evidence_unavailable'
        if b[2]<=b[3]:return None,'one_price_session'
        if (d,s) in breaks:return None,'reference_discontinuity'
        px=b[1]*(1+slip if side=='buy' else 1-slip)
        if not b[3]<=px<=b[2]:return None,'slippage_outside_range'
        # Previous session participation cap; not a claim of actual available size.
        return (px,int(p[5]*POLICY['participation'])),''
    for i in window:
        d=days[i];pd=days[i-1] if i else None
        # Determine sell orders from age only, before reading current session.
        for s,pos in list(positions.items()):
            if (d,s) in breaks:bad.add((d,s))
            if i<pos['due']:continue
            orders+=1;res,why=fill(d,s,'sell')
            if not res:blocked['sell_'+why]+=1;continue
            px,limit=res
            qty=min(pos['qty'],limit)
            if qty<=0:blocked['sell_size']+=1;continue
            proceeds=qty*px*(1-fee);cash+=proceeds
            pos['qty']-=qty;pos['proceeds']+=proceeds
            if not pos['qty']:
                closed.append(pos['proceeds']/pos['cost']-1);del positions[s]
        # Cash and exposure budget use prior marked NAV (conservative, no current close).
        # Buy only based on preceding market session feature; no stale suspended signal.
        if pd and i+hold<=window[-1]:
            candidates=[]
            for s,x in features.get(pd,{}).items():
                if s=='_panel' or s in positions:continue
                v=score(rule,x)
                if v is not None:candidates.append((v,s))
            # Order selection fixed before current bar; do not replace unfilled orders.
            slots=max(0,POLICY['max_positions']-len(positions))
            reserved=sum(p['qty']*p['mark'] for p in positions.values())
            for _,s in sorted(candidates,key=lambda x:(-x[0],x[1]))[:slots]:
                budget=min(cash,nav*POLICY['max_position'],max(0,nav*POLICY['max_exposure']-reserved))
                if budget<=0:continue
                orders+=1;res,why=fill(d,s,'buy')
                if not res:blocked['buy_'+why]+=1;continue
                px,limit=res;qty=min(int(budget/(px*(1+fee))),limit)
                if not qty:blocked['buy_size']+=1;continue
                spent=qty*px*(1+fee);cash-=spent;reserved+=spent
                positions[s]={'qty':qty,'cost':spent,'proceeds':0.,'due':i+hold,'mark':px}
        for s,pos in positions.items():
            b=bars[d].get(s)
            if b and b[5]>0:pos['mark']=b[7]
            if (d,s) in breaks:bad.add((d,s))
        value=sum(p['qty']*p['mark']*(1-cost/2) for p in positions.values())
        nav=cash+value;peak=max(peak,nav);path.append(nav)
        maxexp=max(maxexp,value/nav if nav else 0);invested_days+=int(value>0)
    dd=0;hi=cap;rets=[];prev=cap
    for v in path:
        hi=max(hi,v);dd=min(dd,v/hi-1);rets.append(v/prev-1);prev=v
    sd=statistics.pstdev(rets) if len(rets)>1 else 0
    return {'return':nav/cap-1,'drawdown':dd,'sessions':len(path),'completed_positions':len(closed),'win_rate':sum(x>0 for x in closed)/len(closed) if closed else None,'mean_closed_return':q.avg(closed) if closed else None,'sharpe_zero_rf':q.avg(rets)/sd*math.sqrt(250) if sd else None,'attempts':orders,'blocked':dict(blocked),'unresolved_reference_events':len(bad),'open_positions':len(positions),'max_marked_exposure':maxexp,'invested_sessions':invested_days,'cost_assumption':cost,'strict':strict,'execution_evidence':'unverified OHLC proxy; strict mode refuses unknown fills'}

def qualifies(v,baseline):
    # Reject tiny lucky samples, negative net returns, drawdown and unresolved accounting.
    return (v['completed_positions']>=POLICY['minimum_completed'] and v['return']>0 and
            v['drawdown']>=-POLICY['maximum_drawdown'] and not v['unresolved_reference_events'] and
            not v['open_positions'] and v['return']>baseline['return'] and v['sharpe_zero_rf'] is not None)

def evaluate(files):
    p=prepare(files)
    # Fixed candidate family; 2 validation years independently required. Selection is only from prior years.
    folds=[]
    for year in (2023,2024,2025,2026):
        vals=(year-2,year-1);valid=[];reports={}
        for rule in RULES[:-1]:
            for h in HOLD:
                results=[];ok=True
                for y in vals:
                    a,b=f'{y}-01-01',f'{y}-12-31'
                    base=simulate(p,'passive',h,a,b,.015)
                    normal=simulate(p,rule,h,a,b,.015);stress=simulate(p,rule,h,a,b,.025)
                    ok &= qualifies(normal,base) and qualifies(stress,simulate(p,'passive',h,a,b,.025))
                    results.append({'year':y,'base':base,'normal':normal,'stress':stress})
                reports[f'{rule}:{h}']=results
                if ok:valid.append((min(r['stress']['return'] for r in results),rule,h))
        chosen=max(valid) if valid else None
        a,b=f'{year}-01-01',f'{year}-12-31'
        best=(chosen[1],chosen[2]) if chosen else None
        holdout={str(c):simulate(p,*best,a,b,c) for c in POLICY['stress_costs']} if best else None
        # Predeclared reference rule (not selected using test performance).
        reference=simulate(p,'trend_pullback',10,a,b,.015)
        reference_passive=simulate(p,'passive',10,a,b,.015)
        folds.append({'year':year,'validation_years':vals,'candidate_count':len(reports),'qualified_count':len(valid),'chosen':best,'test':holdout,'reference_diagnostic':reference,'passive_diagnostic':reference_passive,'validation':reports})
    recent={rule:simulate(p,rule,10,'2026-09-29','2026-12-27',.015) for rule in RULES}
    strict=simulate(p,'passive',10,'2026-09-29','2026-12-27',.015,strict=True)
    return {'method':'New retrospective swing research, known 2026 data. Each fold selects solely from 2 earlier complete years; not a fresh blind evaluation. Cash if none qualifies. Costs are sensitivity scenarios, not verified tariffs.','policy':POLICY,'data':p[-1],'folds':folds,'recent_fixed_horizon_diagnostic':recent,'strict_recent':strict,'deployment':{'status':'RESEARCH_ONLY_NO_TRADE','execution_validated':False,'prospective_validated':False,'reason':'No historical queue/fill or corporate-action ledger, limited selected universe, and no prospective paper validation. Even positive proxy is not approval.'}}

def gate(report):
    # Deliberately fail closed: JSON claims are not independently validated fills.
    return {'status':'RESEARCH_ONLY_NO_TRADE','live_execution_enabled':False,'research_report_present':isinstance(report,dict),'reason':'This release has no verified execution dataset or prospective validation. No order placement or actionable buy/sell signal.'}

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);s=p.add_subparsers(dest='cmd',required=True)
    r=s.add_parser('evaluate');r.add_argument('files',nargs='+')
    g=s.add_parser('gate');g.add_argument('report')
    a=p.parse_args();obj=evaluate(a.files) if a.cmd=='evaluate' else gate(json.loads(Path(a.report).read_text(encoding='utf-8-sig')))
    print(json.dumps(obj,indent=2,allow_nan=False))
