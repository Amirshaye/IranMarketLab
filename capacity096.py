"""Audit of the frozen pre-outcome intent and a separate historical exit-capacity test."""
import copy,json
from pathlib import Path
import numpy as np
from review090 import require,unique_pairs,reject_constant
from prospective096 import digest,recent,instant,initial
from universe_research import CORE,minimum
from run096_validation import full,validate_lock,save,cohort,research_checks,differences

def read_intent(raw,registered):
    require(digest(raw)==registered['prospective']['sha256'],'Paper record changed')
    signal=json.loads(raw,object_pairs_hook=unique_pairs,parse_constant=reject_constant)
    require(signal['mode']=='RESEARCH_ONLY_NO_TRADE' and signal['lock']==registered['candidate_lock']
            and signal['commit']==registered['commit'] and signal['snapshot']==registered['snapshot']
            and signal['captured']==registered['prospective']['captured']
            and recent(signal['snapshot']['as_of'],instant(signal['captured']))
            and signal['initial_cash_irr']==CORE['capital_irr'],'Unbound or late intent')
    for key in ('baseline','candidate'):
        entries=signal[key]
        require(len(entries)==registered['prospective'][key] and
                len({row[0] for row in entries})==len(entries)<=CORE['max_positions']
                and sum(row[1] for row in entries)<=CORE['capital_irr']*CORE['target_exposure']+.01,
                'Bad count or aggregate budget')
        for code,amount,qty in entries:
            require(code.isdigit() and 0<amount<=CORE['capital_irr']*CORE['position_weight']+.01
                    and type(qty) is int and qty>0,'Invalid paper entry')
    return signal

def capacity(days,ids,depth):
    """Mean executable sell value over up to 20 available sessions. Include zero fills."""
    table=np.full((len(days),len(ids)),np.nan)
    lookup={code:j for j,code in enumerate(ids)}
    hist=[]
    first=min(depth)
    for i,day in enumerate(days):
        if day<first:continue
        row=np.zeros(len(ids))
        for code,item in depth.get(str(day),{}).get('quotes',{}).items():
            if code not in lookup or 'sell' not in item:continue
            px,qty=item['sell']
            if 0<px and 0<qty and np.isfinite(px*qty):row[lookup[code]]=px*qty
        hist.append(row)
        if len(hist)>20:hist.pop(0)
        table[i]=np.mean(hist,axis=0)
    return table

def exit_test(pair,depth):
    model,parent=pair
    lim=copy.copy(parent)
    avg=capacity(model.p.days,model.p.ids,depth)
    def trim(i,j):
        previous=parent.entry_trim(i,j)
        if np.isnan(avg[i,j]):return previous
        # Reject when even a minimum ticket could not be unwound in three mean sessions.
        # Avoid redistributing cash or giving any credit for unobserved priority.
        return previous if 3*avg[i,j]>=minimum(model,j,CORE) else 0.
    lim.entry_trim=trim
    return model,lim

def annual(z,a,b):
    dates=z.p.days[z.p.days>='2023']
    x,y=np.array(a['path']),np.array(b['path'])
    require(len(x)==len(y)==len(dates),'Inconsistent comparison window')
    scaled=y-x
    for i in range(60,len(x)):
        va,vb=x[i-60:i].std(),y[i-60:i].std()
        if min(va,vb)>1e-9:scaled[i]=min(va,vb)*(y[i]/vb-x[i]/va)
    mean=differences(a,b)['paired']['mean_daily_excess_bp']
    require(abs(mean-scaled.mean()*1e4)<1.e-9,'Paired estimator differs')
    return {str(year):dict(days=int(mask.sum()),mean_bp=float(scaled[mask].mean()*1e4))
            for year in range(2023,2027)
            if (mask:=np.char.startswith(np.asarray(dates,dtype=str),str(year))).any()}

def supplement(dest,folder,z,base,selected,old,details,screen,depth,day,actions,a,at,bt):
    registered=json.loads(Path('docs/validation-096-rc17.json').read_text(encoding='utf-8'))
    # Recompute the digest of the original research inputs. Do not write a new signal.
    replay=dict(mode='RESEARCH_ONLY_NO_TRADE',lock=registered['candidate_lock'],commit=registered['commit'],
                captured=registered['prospective']['captured'],snapshot=z.p.stats['final_snapshot'],
                initial_cash_irr=CORE['capital_irr'],baseline=initial(base),candidate=initial(selected))
    read_intent(json.dumps(replay,sort_keys=True,allow_nan=False).encode(),registered)
    source=folder/'proof'/('intent-'+day+'.json')
    if source.is_file():read_intent(source.read_bytes(),registered)
    rival=exit_test(selected,depth)
    validate_lock(*base,rival,old)
    data,trace,book=full(rival,depth,day)
    data['paired']=differences(at,trace)['paired']
    data['checks']=research_checks(a['metrics'],data,actions)
    rows,data['coverage']=cohort(rival,old,details,screen)
    save(dest/'exit-capacity-799.json',rows)
    info=dict(registered_plan_reproduced=True,original_file_supplied=source.is_file(),verified_fills=0,annual_paired_bp=annual(z,at,bt),
              research_only=True,capacity=data)
    save(dest/'capacity.json',info)
    print('CAPACITY17 '+json.dumps(info,allow_nan=False),flush=True)
