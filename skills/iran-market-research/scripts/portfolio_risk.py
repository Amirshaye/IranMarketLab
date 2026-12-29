"""Read-only portfolio scenario and concentration risk; no brokerage access."""
from __future__ import annotations
import argparse,json,math,statistics
from pathlib import Path
from datetime import date
import quant_model as q

def evaluate(weights,files,as_of,stress=None,lookback=60):
    if lookback<20 or lookback>1000:raise ValueError('Lookback 20..1000')
    weights={k:float(v) for k,v in weights.items()}
    if not weights or any(not math.isfinite(w) or w<0 for w in weights.values()) or sum(weights.values())>1+1e-8:raise ValueError('Use nonnegative exposure weights, total <=1; no leverage')
    returns={};ages={}
    cutoff=date.fromisoformat(as_of)
    for f in files:
        s=Path(f).name.split('.')[0]
        if s not in weights or weights[s]==0:continue
        rows,_=q.load(f);rows=[r for r in rows if r[0]<=cutoff and r[5]>0]
        if not rows:continue
        returns[s]={d.isoformat():c/ref-1 for d,o,h,l,c,v,ref,last in rows};ages[s]=(cutoff-rows[-1][0]).days
    missing=[s for s,w in weights.items() if w>0 and s not in returns]
    if missing or not returns or any(a>7 for a in ages.values()):return {'status':'unavailable','missing_symbols':missing,'age_days':ages,'warning':'Require aligned fresh reference returns.'}
    dates=sorted(set.intersection(*(set(r) for r in returns.values())))[-lookback:]
    if len(dates)<20:return {'status':'unavailable','common_sessions':len(dates),'warning':'Insufficient aligned sessions'}
    rp=[sum(weights[s]*returns[s][d] for s in returns) for d in dates];peak=1.;eq=1.;dd=0
    for r in rp:eq*=1+r;peak=max(peak,eq);dd=min(dd,eq/peak-1)
    corr={};syms=sorted(returns)
    for i,a in enumerate(syms):
        for b in syms[i+1:]:
            try:r=statistics.correlation([returns[a][d] for d in dates],[returns[b][d] for d in dates])
            except statistics.StatisticsError:r=None
            corr[f'{a}:{b}']=r
    scenarios={}
    for name,shock in (stress or {}).items():
        if not set(shock).issubset(weights):raise ValueError('Unknown scenario symbol')
        vals={k:float(v) for k,v in shock.items()}
        if any(not math.isfinite(v) or v< -1 for v in vals.values()):raise ValueError('Invalid scenario shock')
        scenarios[name]=sum(weights[s]*v for s,v in vals.items())
    return {'status':'historical_risk_proxy','as_of':as_of,'common_sessions':len(dates),'first':dates[0],'last':dates[-1],'cash_weight':max(0,1-sum(weights.values())),'largest_weight':max(weights.values()),'concentration_hhi':sum(w*w for w in weights.values()),'daily_volatility':statistics.pstdev(rp),'historical_max_drawdown':dd,'correlation':corr,'stress_scenarios':scenarios,'warning':'Not an executable strategy; fixed hypothetical weights, reference-price returns, no fees or liquidity and corporate-action verification.'}

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('weights');p.add_argument('files',nargs='+');p.add_argument('--as-of',required=True);p.add_argument('--stress');a=p.parse_args();print(json.dumps(evaluate(json.loads(Path(a.weights).read_text(encoding='utf-8-sig')),a.files,a.as_of,json.loads(Path(a.stress).read_text(encoding='utf-8-sig')) if a.stress else None),indent=2,allow_nan=False))
if __name__=='__main__':main()
