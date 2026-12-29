"""Validated read-only market observations, source evidence, and price-limit/flow diagnostics."""
from __future__ import annotations
import argparse, json, math, statistics
from datetime import datetime,date,timezone,timedelta
from pathlib import Path
from urllib.parse import urlparse
import live_data as live

def finite(v):
    if isinstance(v,bool):raise ValueError('Boolean is not numeric')
    x=float(v)
    if not math.isfinite(x):raise ValueError('Nonfinite value')
    return x

def timestamp(v):
    d=datetime.fromisoformat(v.replace('Z','+00:00'))
    if d.tzinfo is None:raise ValueError('Timestamp must include timezone offset')
    return d

def url(v):
    p=urlparse(v)
    if p.scheme!='https' or not p.hostname or p.username or p.password:raise ValueError('Require public HTTPS source URL')
    return v

def snapshot(payload,as_of):
    cutoff=timestamp(as_of);obs=timestamp(payload['observed_at']);source=url(payload['source']);
    if obs>cutoff:raise ValueError('Future snapshot')
    if type(payload.get('coverage_complete')) is not bool:raise ValueError('Coverage completeness must be explicit')
    result=[];seen=set();invalid=[]
    for r in payload['rows']:
        name=live.normalize(r['symbol'])
        if not name or name in seen:raise ValueError('Duplicate/empty ticker')
        seen.add(name)
        try:
            change=finite(r['change_pct']);
            if not -100<=change<=10000:raise ValueError('Invalid percent change')
            result.append({'symbol':name,'change_pct':change})
        except (ValueError,TypeError,KeyError) as e:invalid.append({'symbol':name,'reason':str(e)})
    if not result:raise ValueError('No valid rows')
    vals=[r['change_pct'] for r in result];age=(cutoff-obs).total_seconds()/60
    return {'as_of':as_of,'source':source,'observed_at':payload['observed_at'],'age_minutes':age,'data_status':'stale' if age>30 else 'observed; may be incomplete session','coverage_complete':payload['coverage_complete'],'count':len(vals),'up':sum(v>0 for v in vals),'down':sum(v<0 for v in vals),'unchanged':sum(v==0 for v in vals),'breadth':sum(v>0 for v in vals)/len(vals),'median_change_pct':statistics.median(vals),'invalid':invalid,'ranked_by_observed_change':sorted(result,key=lambda r:r['change_pct'],reverse=True),'warning':'Observed price change is not a forecast or signal. Coverage may be partial, not representative of the official market.'}

def flow(row):
    def v(k):
        if row.get(k) is None:return None
        x=finite(row[k]);
        if x<0:raise ValueError('Negative flow value')
        return x
    def pair(b,s,bc,sc):
        a,z=v(b),v(s);n,m=v(bc),v(sc)
        net=a-z if a is not None and z is not None else None
        buy=a/n if a is not None and n else None;sell=z/m if z is not None and m else None
        return {'net':net,'per_buyer':buy,'per_seller':sell,'power_ratio':buy/sell if buy is not None and sell else None}
    return {'money_irr':pair('real_buy_value','real_sell_value','real_buy_count','real_sell_count'),'shares':pair('real_buy_volume','real_sell_volume','real_buy_count','real_sell_count'),'warning':'Volume flow is not monetary flow; missing values stay null.'}

def microstructure(row):
    if type(row.get('halted')) is not bool:halt=None
    else:halt=row['halted']
    def optional(k):return finite(row[k]) if row.get(k) is not None else None
    high=optional('limit_up');low=optional('limit_down');bid=optional('best_bid');ask=optional('best_ask');bv=optional('bid_volume');av=optional('ask_volume');base=optional('base_volume');traded=optional('volume')
    if high is not None and low is not None and high<low:raise ValueError('Invalid daily limits')
    if any(x is not None and x<0 for x in (high,low,bid,ask,bv,av,base,traded)):raise ValueError('Negative market quantity')
    return {'halted':halt,'at_up_limit_bid':bid==high if bid is not None and high is not None else None,'at_down_limit_ask':ask==low if ask is not None and low is not None else None,'bid_ask_imbalance':(bv-av)/(bv+av) if bv is not None and av is not None and bv+av else None,'base_volume_ratio':traded/base if traded is not None and base else None,'execution':'unverified; do not assume fills from snapshot','warning':'Current top of book is not historical queue position; rules vary by instrument and date.'}

def evidence(records,as_of):
    cutoff=timestamp(as_of);accepted=[];rejected=[]
    for i,r in enumerate(records):
        try:
            p=timestamp(r['published_at']);s=timestamp(r['observed_at']);url(r['source']);
            if not p<=s<=cutoff:raise ValueError('Future or invalid publication/observation time')
            if r['kind'] not in ('fx','commodity','rates','inflation','policy','news','sector'):raise ValueError('Unsupported evidence category')
            if 'value' in r:
                finite(r['value']);
                if not r.get('unit') or not r.get('basis'):raise ValueError('Explicit unit/basis required')
            accepted.append(r)
        except (KeyError,ValueError,TypeError) as e:rejected.append({'index':i,'reason':str(e)})
    return {'as_of':as_of,'accepted':accepted,'rejected':rejected,'warning':'Evidence registry, not automatic causal NLP or policy prediction; host must verify and cite original sources.'}

def compare_snapshots(first,second,as_of):
    a=snapshot(first,as_of);b=snapshot(second,as_of)
    x={r['symbol']:r['change_pct'] for r in a['ranked_by_observed_change']};y={r['symbol']:r['change_pct'] for r in b['ranked_by_observed_change']};common=sorted(set(x)&set(y))
    if not common:raise ValueError('No common symbols')
    diffs=[abs(x[k]-y[k]) for k in common]
    return {'as_of':as_of,'source_a':a['source'],'source_b':b['source'],'observed_a':a['observed_at'],'observed_b':b['observed_at'],'common_symbols':len(common),'matching_signs':sum((x[k]>0)==(y[k]>0) and (x[k]<0)==(y[k]<0) for k in common),'mean_abs_difference_percentage_points':sum(diffs)/len(diffs),'max_abs_difference_percentage_points':max(diffs),'warning':'Different observation times; only compare equivalent field semantics; not evidence of provider error or forecast accuracy.'}

def main():
    p=argparse.ArgumentParser(description=__doc__);s=p.add_subparsers(dest='cmd',required=True)
    for n in ('snapshot','evidence','flow','microstructure'):
        a=s.add_parser(n);a.add_argument('json');
        if n in ('snapshot','evidence'):a.add_argument('--as-of',required=True)
    a=p.parse_args();obj=json.loads(Path(a.json).read_text(encoding='utf-8-sig'));call=globals()[a.cmd];result=call(obj,a.as_of) if a.cmd in ('snapshot','evidence') else call(obj);print(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False))
if __name__=='__main__':main()
