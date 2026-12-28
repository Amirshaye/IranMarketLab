"""Cross-sectional, read-only full-universe equity research. NumPy required. Never places orders."""
from __future__ import annotations
import argparse, collections, csv, hashlib, json, math, re, statistics
from contextlib import closing
from pathlib import Path
import numpy as np
import archive
from datetime import date

COMPRESSED_SHA='b3dd903c31670ac2d74ab3e4899a7aa67da56868c77115987fbd823a80ba80fd'
SQLITE_SHA='5baf6e5341248bfde6a0e1b6d92fc1c6dd8e54d40602121886096003566d9e16'
SOURCE='https://github.com/ghodsizadeh/tehran-stocks/releases/tag/data-latest'
RULES=('momentum','risk_momentum','pullback','relative_strength','defensive','liquidity')
HORIZONS=(10,20)
COSTS=(.01,.015,.025)
POLICY=dict(capital_irr=100_000_000,max_positions=8,position_weight=.075,target_exposure=.60,sector_limit=2,volume_participation=.001,min_prior_observed=45,min_liquid_fraction=.5,min_completed=30,max_drawdown=.18)
# Archive metadata is a latest snapshot, not historical identity. Explicit type code or conservative
# common-equity ISIN/flow heuristic; all rejected classes counted, never claim complete listing universe.
def classify(ins):
    c,s,n,isin,iid,flow,sector=ins
    a=str(isin or '').strip().upper();b=str(iid or '').strip().upper()
    if not str(c).isdecimal():return 'invalid_code'
    if a.startswith(('IRT','IRB','IRO9')) or b.startswith(('IRT','IRB','IRO9')):return 'other_instrument'
    if not a.startswith(('IRO1','IRO5')):return 'unknown_equity_identity'
    if b and (not b.startswith(('IRO1','IRO5')) or a!=b):return 'ambiguous_instrument_or_right'
    if not b:return 'missing_instrument_id'
    if re.search(r'حق\s*تقدم|^ح\s*[.٫]|صندوق|اوراق|اختیار معامله',str(n).strip()):return 'excluded_name'
    if flow is not None and str(flow) not in ('1','2','4','5','19','0'):return 'other_market'
    return 'equity_candidate'

def read_db(path,start='2019-01-01',end='2026-12-15',sha=None):
    if sha and archive.digest(path)!=sha:raise ValueError('SQLite SHA mismatch')
    with closing(archive.connect(path)) as db:
        if db.execute('PRAGMA quick_check').fetchone()[0]!='ok':raise ValueError('SQLite integrity failed')
        sc=archive.schema(db)
        required={'ins_code','symbol','name','isin','instrument_id','flow','sector_code'}
        if not required<=set(sc.get('instruments',[])):raise ValueError('Instrument metadata schema missing')
        meta=list(db.execute('SELECT ins_code,symbol,name,isin,instrument_id,flow,sector_code FROM instruments'))
        cls=collections.Counter(classify(r) for r in meta)
        accepted={str(r[0]):str(r[6] or 'UNKNOWN') for r in meta if classify(r)=='equity_candidate'}
        if not accepted:raise ValueError('No unambiguous equity candidates')
        mp=archive.map_columns(sc['daily_prices']); cols=['code','date','open','high','low','close','last','prev_close','volume']
        # Source DATE schema ISO confirmed by SQL type/source; date range enforced.
        query='SELECT '+','.join(archive.identifier(mp[k]) for k in cols)+' FROM daily_prices WHERE '+archive.identifier(mp['date'])+' BETWEEN ? AND ? ORDER BY '+archive.identifier(mp['date'])
        d={};syms=sorted(accepted);ii={s:i for i,s in enumerate(syms)};seen=set();invalid=0;mixed=0;count=0
        # Store per-date NumPy arrays, avoid millions of Python tuples in memory.
        for code,dt,o,h,l,c,last,ref,v in db.execute(query,(start,end)):
            k=str(code)
            if k not in ii:mixed+=1;continue
            try:
                dt=archive.iso(dt);a=np.array([o,h,l,c,last,ref,v],dtype=float)
                if not np.isfinite(a).all() or min(a[:6])<=0 or v<0 or l>h or not l<=o<=h or not l<=last<=h:raise ValueError()
            except (TypeError,ValueError):invalid+=1;continue
            if dt not in d:d[dt]=np.full((len(syms),7),np.nan,dtype=np.float32)
            j=ii[k]
            if np.isfinite(d[dt][j,0]):invalid+=1;continue
            d[dt][j]=a;count+=1;seen.add(k)
        stats={'source':SOURCE,'sha256':sha or archive.digest(path),'archive_instruments':len(meta),'classification':dict(cls),'accepted_candidates':len(accepted),'priced_candidates':len(seen),'valid_rows_in_window':count,'invalid_rows_in_window':invalid,'excluded_other_rows_in_window':mixed,'scope':'latest metadata, heuristic ordinary-equity candidates; not verified complete historical listings'}
        if 'price_adjustments' in sc:stats['archive_adjustment_records']=db.execute('SELECT count(*) FROM price_adjustments').fetchone()[0]
        if 'share_changes' in sc:stats['archive_share_change_records']=db.execute('SELECT count(*) FROM share_changes').fetchone()[0]
    return finalize(d,syms,[accepted[s] for s in syms],stats)

def read_csv(files):
    import quant_model as q
    syms=[Path(f).name.split('.')[0] for f in files];d={};n=0;invalid=0
    if len(set(syms))!=len(syms):raise ValueError('duplicates')
    for j,f in enumerate(files):
        rows,bad=q.load(f);invalid+=bad
        for dt,o,h,l,c,v,ref,last in rows:
            if dt.year<2019:continue
            if not l<=last<=h:invalid+=1;continue
            day=str(dt)
            if day not in d:d[day]=np.full((len(syms),7),np.nan,dtype=np.float32)
            d[day][j]=[o,h,l,c,last,ref,v];n+=1
    return finalize(d,syms,['UNVERIFIED']*len(syms),{'source':'five share fallback','priced_candidates':len(syms),'valid_rows_in_window':n,'invalid_rows_in_window':invalid,'scope':'NOT full-market','sha256_inputs':{Path(f).name:archive.digest(f) for f in files}})

def rolling_sum(v,w):
    c=np.vstack([np.zeros((1,v.shape[1])),np.cumsum(v,axis=0,dtype=np.float64)])
    return c[1:]-c[np.maximum(0,np.arange(1,len(c))-w)]
def finalize(d,symbols,sectors,stats):
    if not d:raise ValueError('No valid rows')
    days=sorted(d);a=np.stack([d[k] for k in days]);o,h,l,c,last,ref,v=a.transpose(2,0,1)
    traded=np.isfinite(o)&(v>0);market=traded.any(axis=1)
    days=np.array(days)[market];a=a[market];o,h,l,c,last,ref,v=a.transpose(2,0,1);traded=traded[market]
    rr=np.where(traded,np.clip(c/ref-1,-.5,.5),0.)
    liquidity=np.where(traded,c*v,0.)
    ret5=rolling_sum(rr,5);ret20=rolling_sum(rr,20);ret60=rolling_sum(rr,60)
    vol20=np.sqrt(np.maximum(0,rolling_sum(rr**2,20)/20-(ret20/20)**2))
    liquid=rolling_sum(liquidity,20)/20
    obs=rolling_sum(traded.astype(float),60)
    # Point-in-time cross-section only; relative strength vs broad observed return not official index.
    breadth=np.sum((rr>0)&traded,axis=1)/np.maximum(1,traded.sum(axis=1))
    mean=rr.sum(axis=1)/np.maximum(1,traded.sum(axis=1))
    regime=np.convolve(mean,np.ones(20),mode='full')[:len(days)]
    scores={'momentum':ret60,'risk_momentum':ret60/(vol20+.01),'pullback':ret60-ret5,'relative_strength':ret20+ret60*.5,'defensive':ret20/(vol20+.01),'liquidity':np.log1p(liquid)}
    order={}
    for rule,x in scores.items():
        valid=(obs>=POLICY['min_prior_observed'])&traded&(liquid>0)
        if rule!='liquidity':
            # Liquidity threshold based on same-day known cross-section and bullish regime.
            # Median calculated only among observed positive-volume records.
            med=np.array([np.median(row[row>0]) if np.any(row>0) else math.inf for row in liquid])
            valid &= (liquid>=med[:,None])&(ret60>0)&(regime[:,None]>0)
            if rule=='pullback':valid &= (ret5<0)&(ret20>0)
            if rule=='defensive':valid &= (ret20>0)
        values=np.where(valid,x,-np.inf)
        ix=np.argsort(-values,axis=1,kind='stable')
        order[rule]=[row[np.isfinite(values[i,row])].astype(np.int32) for i,row in enumerate(ix)]
    # Reference discontinuity vs most recent available official close, only observed at session.
    breaks=np.zeros(traded.shape,dtype=bool);prev=np.full(len(symbols),np.nan)
    for i in range(len(days)):
        breaks[i]=traded[i]&np.isfinite(prev)&(np.abs(ref[i]/prev-1)>.02)
        prev=np.where(traded[i],c[i],prev)
    stats.update({'actual_first_day':str(days[0]),'actual_last_day':str(days[-1]),'sessions':len(days),'median_traded_per_day':float(np.median(traded.sum(axis=1))),'max_traded_per_day':int(traded.sum(axis=1).max()),'traded_unique':int(traded.any(axis=0).sum()),'yearly_traded_unique':{str(y):int(traded[np.char.startswith(days,str(y))].any(axis=0).sum()) for y in range(int(days[0][:4]),int(days[-1][:4])+1)}})
    return days,a,traded,breaks,order,symbols,sectors,stats

def simulate(p,rule,hold,start,end,cost,strict=False):
    days,a,traded,breaks,order,syms,sectors,_=p
    indices=np.flatnonzero((days>=start)&(days<=end));cap=POLICY['capital_irr'];cash=float(cap);nav=float(cap);positions={};rets=[];peak=nav;dd=0;closed=[];blocked=collections.Counter();events=set();traded_codes=set();max_exposure=0.;invested=0
    if not len(indices):raise ValueError('empty period')
    slip=min(.001,cost/2);fee=cost/2-slip
    def fill(i,j,side):
        if not traded[i,j] or i==0 or not traded[i-1,j]:return None,'halt_missing_or_prior'
        if strict:return None,'queue_unknown'
        o,h,l,c,last,ref,v=a[i,j]
        if h<=l:return None,'one_price'
        if breaks[i,j]:return None,'reference_change'
        px=float(o)*(1+slip if side=='buy' else 1-slip)
        if not l<=px<=h:return None,'slippage_outside_range'
        return (px,int(float(a[i-1,j,6])*POLICY['volume_participation'])),''
    for i in indices:
        i=int(i)
        for j,pos in list(positions.items()):
            if breaks[i,j]:events.add((i,j))
            if i<pos['due']:continue
            f,why=fill(i,j,'sell')
            if f is None:blocked['sell_'+why]+=1;continue
            px,limit=f;qty=min(pos['qty'],limit)
            if not qty:blocked['sell_size']+=1;continue
            proceeds=qty*px*(1-fee);cash+=proceeds;pos['qty']-=qty;pos['proceeds']+=proceeds
            if not pos['qty']:closed.append(pos['proceeds']/pos['cost']-1);del positions[j]
        if i>0 and i+hold<=indices[-1]:
            slots=POLICY['max_positions']-len(positions)
            sector_counts=collections.Counter(sectors[j] for j in positions)
            candidates=[]
            for jj in order[rule][i-1]:
                j=int(jj)
                if j in positions or sector_counts[sectors[j]]>=POLICY['sector_limit']:continue
                if len(candidates)>=slots:break
                candidates.append(j);sector_counts[sectors[j]]+=1
            reserved=sum(x['qty']*x['mark'] for x in positions.values())
            for j in candidates:
                budget=min(cash,nav*POLICY['position_weight'],max(0.,nav*POLICY['target_exposure']-reserved))
                f,why=fill(i,j,'buy')
                if f is None:blocked['buy_'+why]+=1;continue
                px,limit=f;qty=min(int(budget/(px*(1+fee))),limit)
                if qty<=0:blocked['buy_size']+=1;continue
                spent=qty*px*(1+fee);cash-=spent;reserved+=spent;positions[j]=dict(qty=qty,cost=spent,proceeds=0.,due=i+hold,mark=px);traded_codes.add(j)
        for j,pos in positions.items():
            if traded[i,j]:pos['mark']=float(a[i,j,4])
            if breaks[i,j]:events.add((i,j))
        marked=sum(x['qty']*x['mark']*(1-cost/2) for x in positions.values())
        nxt=cash+marked;rets.append(nxt/nav-1);nav=nxt;peak=max(peak,nav);dd=min(dd,nav/peak-1);max_exposure=max(max_exposure,marked/nav);invested+=bool(marked)
    sd=statistics.pstdev(rets)
    return {'return':nav/cap-1,'drawdown':dd,'sessions':len(indices),'completed':len(closed),'win_rate':sum(r>0 for r in closed)/len(closed) if closed else None,'sharpe_zero_rf':statistics.mean(rets)/sd*math.sqrt(250) if sd else None,'traded_unique':len(traded_codes),'open_positions':len(positions),'reference_events':len(events),'max_marked_exposure':max_exposure,'invested_sessions':invested,'blocked':dict(blocked),'cost':cost,'strict':strict,'warning':'Raw-price, unverified queue/fee/settlement/corporate-action proxy; no actual fills or total-return claim.'}
def qualify(v,b):
    return v['completed']>=POLICY['min_completed'] and v['return']>max(0,b['return']) and v['drawdown']>=-POLICY['max_drawdown'] and v['reference_events']==0 and v['open_positions']==0
def run(p):
    folds=[]
    for year in (2023,2024,2025,2026):
        prior=(year-2,year-1);candidates=[];valid=[]
        for hold in HORIZONS:
            comparisons={(y,c):simulate(p,'liquidity',hold,f'{y}-01-01',f'{y}-12-31',c) for y in prior for c in (.015,.025)}
            for rule in RULES[:-1]:
                result=[{'year':y,'cost':c,'stats':simulate(p,rule,hold,f'{y}-01-01',f'{y}-12-31',c),'benchmark':comparisons[y,c]} for y in prior for c in (.015,.025)]
                ok=all(qualify(x['stats'],x['benchmark']) for x in result)
                candidates.append({'rule':rule,'hold':hold,'qualified':ok,'validation':result})
                if ok:valid.append((min(x['stats']['return'] for x in result),rule,hold))
        chosen=max(valid) if valid else None
        a,b=f'{year}-01-01',f'{year}-12-31'
        test={str(c):simulate(p,chosen[1],chosen[2],a,b,c) for c in COSTS} if chosen else None
        folds.append({'year':year,'validation_years':prior,'candidate_count':len(candidates),'qualified_count':len(valid),'selected':chosen[1:] if chosen else None,'holdout':test,'fixed_reference':simulate(p,'risk_momentum',20,a,b,.015),'matched_liquidity':simulate(p,'liquidity',20,a,b,.015),'candidates':candidates})
    recent={r:simulate(p,r,20,'2026-01-01','2026-12-31',.015) for r in RULES}
    strict=simulate(p,'liquidity',20,'2026-01-01','2026-12-31',.015,strict=True)
    return {'method':'Point-in-time broad cross-sectional ranking. Four retrospective yearly folds; each selects from two earlier years only. Same universe, matched liquidity benchmark; no assumed fills in strict mode.','data':p[-1],'policy':POLICY,'folds':folds,'fixed_2026_diagnostics':recent,'strict_2026':strict,'status':'RESEARCH_ONLY_NO_TRADE','execution_validated':False,'prospective_validated':False,'warnings':['Archive classification heuristic, latest metadata may cause survivorship/classification bias.','Raw prices omit corporate-action accounting, no verified portfolio execution, inflation or dividends.','No complete official market membership ledger, no guaranteed stable profits.','Heldout diagnostics not independent prospective outcomes.']}

def main():
    p=argparse.ArgumentParser(description=__doc__);s=p.add_subparsers(dest='cmd',required=True)
    d=s.add_parser('db');d.add_argument('sqlite');d.add_argument('--sha256',default=SQLITE_SHA)
    f=s.add_parser('csv');f.add_argument('files',nargs='+')
    a=p.parse_args();result=run(read_db(a.sqlite,sha=a.sha256) if a.cmd=='db' else read_csv(a.files));print(json.dumps(result,indent=2,allow_nan=False))
if __name__=='__main__':main()

