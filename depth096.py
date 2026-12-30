"""RC19c. Per-instrument sell budget and rolling book diagnostics. Research only."""
from collections import deque
from copy import copy
import json
from pathlib import Path
import math
import numpy as np
from selection080 import evaluate,scenarios
from run096_validation import CORE,require,save,validate_lock,full,cohort
from run096_reserve import stress_info
from run096_ticket import compare

def capacities(days,ids,books,limits):
    """Maximum five mean observed sessions, per issuer. No future prices or queue priority.
    Use the last 20 panel dates including the decision close. Missing depth contributes zero.
    A single exceptional print contributes at most 1/4 of its session's pooled ticket.
    """
    index={str(code):j for j,code in enumerate(ids)}
    require(len(index)==len(ids) and len(days)==len(limits) and len(books)>0,'Bad inputs')
    values=np.full((len(days),len(ids)),np.nan)
    window=deque(maxlen=20)
    first=min(books)
    for i,dt in enumerate(days):
        if i and dt<=days[i-1]:raise ValueError('Unordered sessions')
        if dt<first:continue
        cap=limits[i]
        require(cap is not None and math.isfinite(cap) and cap>=0,'Invalid market cap')
        observed=np.zeros(len(ids))
        for code,q in books.get(str(dt),{}).get('quotes',{}).items():
            if code not in index or 'sell' not in q:continue
            px,qty=q['sell']
            if px>0 and qty>=1 and math.isfinite(px*qty):
                observed[index[code]]=min(cap,px*int(qty))
        window.append(observed)
        if len(window)==20:
            values[i]=np.minimum(cap,np.sum(window,axis=0)/4.)
    return values

def limited(pair,values):
    """Cap amounts after the previous plan. Do not backfill a rejected order."""
    m,parent=pair
    guard=copy(parent)
    require(values.shape==m.adv.shape,'Capacity table not aligned')
    def limit(i,j):
        old=parent.entry_ceiling(i,j)
        v=values[i,j]
        if np.isnan(v):return old
        require(np.isfinite(v) and v>=0,'Negative or infinite liquidity')
        return float(v) if old is None else min(old,float(v))
    guard.entry_ceiling=limit
    return m,guard

def windows(dates):
    require(dates==sorted(set(dates)) and len(dates)>=45,'Short or duplicate book calendar')
    return [(d,dates[i+n-1],n) for n in (30,45) for i,d in enumerate(dates[:len(dates)-n+1])]

def summary(q):
    r=q['return']
    share=q['open_value_fraction']
    require(-1<r and 0<=share<=1 and math.isfinite(r),'Invalid NAV')
    require(abs(CORE['capital_irr']*r-q['realized_including_partial_irr']-q['unrealized_irr'])<.05,
            'Unmatched realized plus open P&L')
    return dict(gain=r,drawdown=q['drawdown'],closed=q['completed'],net=q['closed_pnl_irr'],
                open=q['open_positions'],weight=share,fees=q['paid_cost_irr'],
                partial_net=q['realized_including_partial_irr'],unrealized=q['unrealized_irr'],
                wait=q['delayed_exit_sessions'],pending=q['open_exit_requests'],
                exposure=q['mean_exposure'],entries=q['entries'])

def terminal(row,rate):
    require(0<=rate<=1,'Invalid terminal shock')
    return (1+row['gain'])*(1-rate*row['weight'])-1

def distribution(rows):
    require(len(rows)>0,'No windows')
    return dict(n=len(rows),positive=sum(r['gain']>0 for r in rows),
                median=float(np.median([r['gain'] for r in rows])),
                worst=min(r['gain'] for r in rows),worst_dd=min(r['drawdown'] for r in rows),
                closed_positive=sum(r['net']>0 for r in rows),
                closed_negative=sum(r['net']<0 for r in rows),
                no_closures=sum(r['closed']==0 for r in rows),
                no_entries=sum(r['entries']==0 for r in rows))

def compare_windows(left,right):
    require(len(left)==len(right)>0,'Unpaired windows')
    require(all((a['start'],a['end'])==(b['start'],b['end']) for a,b in zip(left,right)),
            'Unaligned windows')
    return {k:dict(higher=sum(b[k]-a[k]>1.e-10 for a,b in zip(left,right)),
                   lower=sum(a[k]-b[k]>1.e-10 for a,b in zip(left,right)))
            for k in ('gain','drawdown','net')}

def audit_books(pairs,dates,depth,dest,official):
    """Fixed lengths avoid tying all endpoints to a single close. Overlapping, never independent."""
    settings={'ordinary':{},'stress':scenarios()['combined']}
    result={}
    detailed={}
    for name,pair in pairs.items():
        rows={}
        sections={}
        def replay(start,end,kwargs):
            q=evaluate(*pair,start=start,end=end,books=depth,**kwargs)
            require(q['first_day']==start and q['last_day']==end,'Truncated book interval')
            return summary(q)
        for case,params in settings.items():
            row=replay(dates[0],dates[-1],params)
            if case=='ordinary':
                require(row['gain']==official[name]['metrics']['book']['return'] and
                        row['net']==official[name]['closed_book_irr'],'Book replay differs')
                row['haircuts']={str(p):terminal(row,p/100) for p in (5,10,20)}
                row['break_even_cut']=row['gain']/((1+row['gain'])*row['weight']) if row['weight'] else None
            else:
                raw=replay(dates[0],dates[-1],dict(params,terminal_haircut=0.))
                require(abs(row['gain']-terminal(raw,.2))<1e-10,'Terminal haircut applied incorrectly')
                row['without_terminal']=raw['gain']
            sections[case]=row
            for a,b,n in windows(dates):
                bucket=case+str(n)
                rows.setdefault(bucket,[]).append(dict(start=a,end=b,**replay(a,b,params)))
        detailed[name]=rows
        result[name]=dict(full=sections,rolling={k:distribution(v) for k,v in rows.items()})
        if name!='rc18':
            result[name]['vs_rc18']={k:compare_windows(detailed['rc18'][k],v) for k,v in rows.items()}
    save(dest/'book-windows.json',detailed)
    return result

def extra(z,model,guard,old,rc18,winner,limits,depth,day,details,screen,actions,snap,state,folds,prefix,dest,mask,events):
    values=capacities(z.p.days,z.p.ids,depth,limits)
    trial=limited(winner,values)
    validate_lock(model,guard,trial,old)
    require(trial[0] is winner[0],'Rank changed')
    dates=[str(d) for d in z.p.days if min(depth)<=d<=day]
    base=(model,guard)
    baseline,at,_=full(base,depth,day)
    baseline['stress_info']=stress_info(base,day)
    pairs={'rc18':rc18,'liquidity_tail':winner,'exit_budget':trial}
    reports={}
    for name,pair in pairs.items():
        reports[name]=compare(name,pair,z,depth,day,baseline,at,actions)
    rows,coverage=cohort(trial,old,details,screen)
    save(dest/'per-security.json',rows)
    audit=audit_books({**pairs,'baseline':base},dates,depth,dest,dict(baseline=baseline,**reports))
    oldreport=json.loads((Path(__file__).parent/'docs/validation-096-rc19b.json').read_text(encoding='utf-8'))
    same={k:reports[k]==oldreport['experiments'][k] for k in ('rc18','liquidity_tail')}
    same['baseline']=baseline==oldreport['baseline']
    info=dict(version='0.9.6-rc19c',reference='0.9.2',primary='exit_budget',
              decision='ABSTAIN',promoted=False,post_hoc=True,historical_holdout_reused=True,
              prospective=dict(status='historical_replay_only',verified_fills=0),
              independent_evidence=dict(accepted=False,verified_fills=0,reason='no_independent_audit'),
              latest_input=state,snapshot=snap,prefix=prefix,folds=folds,coverage=coverage,
              baseline=baseline,original_actions=actions,checks=reports['exit_budget']['checks'],
              active_sessions=sum(mask),per_instrument_sessions=int(np.isfinite(values).any(axis=1).sum()),
              book_dates=[dates[0],dates[-1]],book_sessions=len(dates),overlapping=True,
              prior_reproduced=same,book_audit=audit)
    save(dest/'rc19c.json',dict(info,experiments=reports))
    from explain096 import explain
    explain({**pairs,'baseline':base},dict(baseline=baseline,**reports),audit,events,depth,day,dest)
    print('AUDIT19C '+json.dumps(info,allow_nan=False),flush=True)
