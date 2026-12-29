"""Separate cost-aware *diagnostic* open-to-last research; default cash when evidence is weak."""
import argparse,json,math
from pathlib import Path
import market_engine as me

def run(files,cost=.005,train_end='2023-12-31',val_end='2025-12-31'):
    if not 0<=cost<.05:raise ValueError('Hypothetical cost must be in [0,.05)')
    rows,_,prov,_=me.panel(files);rows=[r for r in rows if r['date']>='2017-01-01' and r['proxy_return'] is not None]
    # Distinct target from direction-of-official-close; it is still not actual executable P&L.
    rows=[dict(r,y=int((1+r['proxy_return'])*(1-cost)>1)) for r in rows]
    tr=[r for r in rows if r['date']<=train_end];va=[r for r in rows if r['feature_date']>train_end and r['date']<=val_end];te=[r for r in rows if r['feature_date']>val_end]
    if min(len(tr),len(va),len(te))<100:raise ValueError('Insufficient chronological data')
    x,y=me.matrix(tr);a=me.logit(x,y);b=me.boost(x,y);models={'logit':a,'boost':b,'ensemble':{'type':'ensemble','weights':[.5,.5],'models':[a,b]}}
    best=None;report={}
    for name,m in models.items():
        pp=me.predict(m,va)
        for t in (.5,.55,.6,.65,.7):
            v=me.proxy(va,pp,t,cost);report[f'{name}@{t}']=v
            # Predefined safety gate: select only positive validation P&L and <=20% proxy max drawdown.
            if v['selected']>=50 and v['hypothetical_return']>0 and v['max_drawdown']>=-.20 and v['annualized_sharpe_zero_rf'] is not None:
                rank=(v['annualized_sharpe_zero_rf'],v['hypothetical_return'])
                if best is None or rank>best[0]:best=(rank,name,t)
    if best:name,t=best[1:];m=models[name]
    else:name,t,m='cash',.5,{'type':'constant','value':0.}
    pp=me.predict(m,te);fresh=[i for i,r in enumerate(te) if r['date']>'2026-09-28' and r['feature_date']>='2026-09-28']
    return {'method':'Exploratory cost-aware objective designed after observing direction-model execution proxy weakness; train through 2023, validate 2024-2025 only, choose threshold on validation, evaluate 2026; no independent prospective evidence.','cost':cost,'train':len(tr),'validation':len(va),'test':len(te),'selected':name,'threshold':t,'validation_candidates':report,'holdout_proxy':me.proxy(te,pp,t,cost),'recent_proxy':me.proxy([te[i] for i in fresh],[pp[i] for i in fresh],t,cost) if fresh else None,'warning':'Proxy ignores queues and actual fills, fees are hypothetical. Cash means no acceptable validation model, not an investment recommendation. No trade strategy approved.'}
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('files',nargs='+');p.add_argument('--cost',type=float,default=.005);a=p.parse_args();print(json.dumps(run(a.files,a.cost),indent=2,allow_nan=False))
