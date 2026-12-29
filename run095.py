"""0.9.5 research candidate. Adjust new entries only. Never route broker orders."""
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
import json, sys
import numpy as np
from run092 import collect, choose, route, evaluate_all, EXPECTED, REVISION
from universe_research import screening, per_security, CORE
from review090 import load_report

from strategy080 import Control
from run080 import differences

def percentile(values):
    """Cross-sectional mid-ranks. Missing observations receive neutral credit."""
    out=np.full(len(values),.5)
    valid=np.flatnonzero(np.isfinite(values))
    if len(valid)>1:
        _,idx,n=np.unique(values[valid],return_inverse=True,return_counts=True)
        out[valid]=(np.cumsum(n)-.5*n)[idx]/len(valid)
    return out

def independent(z,x):
    """Fresh signal: skip recent reversal, reward sector strength and downside resilience."""
    ranks=[]
    for i,ids in enumerate(z.order['industry']):
        a=x[i,ids]
        # Inputs 1/2/3: 5,20,60-session returns, 4: downside, 8: peers.
        strength=percentile(a[:,3]-a[:,1])
        relative=percentile(a[:,2]-a[:,8])
        defense=percentile(-a[:,4])
        persistence=percentile(a[:,8])
        tradability=percentile(z.adv[i,ids]*z.p.bars[i,ids,4])
        score=.30*strength+.15*relative+.25*defense+.15*persistence+.15*tradability
        ranks.append(ids[np.argsort(-score,kind='stable')])
    return replace(z,order={**z.order,'industry':ranks})

def tail_factor(ret,i,j,held):
    if not held:return 1.
    window=ret[max(0,i-119):i+1]
    peers=window[:,held]
    n=np.isfinite(peers).sum(1)
    proxy=np.nansum(peers,axis=1)/np.maximum(n,1)
    current=window[:,j]
    ok=(n*2>=len(held)) & np.isfinite(current)
    if ok.sum()<60:return .8
    losses=proxy[ok]; asset=current[ok]
    bottom=np.argsort(losses,kind='stable')[:max(6,len(losses)//10)]
    risk=-losses[bottom].mean()
    if risk<.005:return 1.
    # No leverage or forced sale. Penalize joint tail loss above the peer basket.
    excess=-asset[bottom].mean()/risk-1.
    return float(np.clip(1.-.4*max(0.,excess),.4,1.))

class Basket(Control):
    def __init__(self,parent,ret):
        super().__init__(parent.base,parent.ctx,parent.opt)
        self.ret=ret
        self.parent=parent
    def weight(self,i,j):
        return self.parent.weight(i,j)
    def diversify(self,i,j,held):
        return min(self.parent.diversify(i,j,held),tail_factor(self.ret,i,j,held))

def view(a):
    return dict(base=metrics(a['continuous']),combined=metrics(a['stress']['combined']),
        temporal=metrics(a['holdout']['base']),temporal_stress=metrics(a['holdout']['combined']),
        book=metrics(a['stress']['two_snapshots']),mc=a['mc'])

def improved(a,b):
    return {k:b[k]['return']>a[k]['return'] and b[k]['drawdown']>=a[k]['drawdown']
            for k in ('base','combined','temporal','temporal_stress')}

def metrics(result):
    return {k:result[k] for k in ('return','drawdown','completed','open_positions','win_rate','realized_including_partial_irr','unrealized_irr')}

LATE_REVISION='91b0ee1fbc82793c9ad67a1253dd761290d2df1a'
LATE_TIME='2026-12-29T23:03:07+03:30'

def run(folder,dest,late=False):
    revision,stamp=(LATE_REVISION,LATE_TIME) if late else (REVISION,EXPECTED)
    old=load_report(Path(__file__).parent/'examples/market-report-v0.9.2.json')
    args=SimpleNamespace(sqlite=folder/'tse.sqlite',prior=folder/'prior.zip',morning=folder/'morning.zip',
        latest=folder/'latest.zip',monthly=folder/'core.db',filings=folder/'statements',workers=3,
        revision=revision,as_of=stamp,previous_day='2026-12-28')
    z,base,legacy,previous,lim,x,pred,cal,books,depth,*_=collect(args)
    profile,_=choose(previous,lim,x,pred)
    model,guard=route(previous,lim,x,pred,profile)
    ref,ref_trace=evaluate_all(model,guard,depth)
    if ref['path']!=old['paths']['v090'] or ref['mc']!=old['comparison']['v090']['mc'] or CORE!=old['policy']:
        raise ValueError('0.9.2 replay changed')
    snap=z.p.stats['final_snapshot']
    if not late and snap!=old['snapshot']:raise ValueError('Snapshot mismatch')
    if snap['as_of']!=stamp or snap['revision']!=revision or snap['ids']!=799 or sum(snap['counts'].values())!=799:
        raise ValueError('Unexpected coverage or timestamp')
    ret=np.where(z.trade & (np.abs(z.factor-1)<1e-8),x[:,:,0],np.nan)
    alt=independent(model,x)
    if alt.order['renewal'] is not model.order['renewal']:raise ValueError('Renewal changed')
    experiments={'baseline':view(ref)}
    audits={}
    # Predeclared primary: the full strategy. Other runs isolate each component.
    for name,m,g in [('tail_only',model,Basket(guard,ret)),('signal_only',alt,guard),('full',alt,Basket(guard,ret))]:
        result,trace=evaluate_all(m,g,depth)
        if result['mc']['paths']!=100000 or result['stress']['strict']['entries']!=0:raise ValueError('Invalid replay')
        experiments[name]=view(result)
        audits[name]=result
        print('EXPERIMENT',name,json.dumps(experiments[name],allow_nan=False),flush=True)
    paired=differences(ref_trace,trace)
    rows=screening(m)
    per_security(m,rows,'industry',240,core=True,overlay=g)
    if len(rows)!=799 or [x['ins_code'] for x in rows]!=[x['ins_code'] for x in old['per_security']]:
        raise ValueError('Universe changed')
    gates=improved(experiments['baseline'],experiments['full'])
    gates.update(book_realized_positive=experiments['full']['book']['realized_including_partial_irr']>0,
                 paired_positive=paired['paired']['interval95_bp'][0]>0,independent_forward=False)
    summary=dict(version='0.9.5-rc1',status='RESEARCH_ONLY_NO_TRADE',decision='ABSTAIN',promoted=False,
        snapshot=snap,experiments=experiments,policy=CORE,checks=gates,paired=paired)
    dest.mkdir(exist_ok=True,parents=True)
    for name,obj in [('summary',summary),('audit',dict(summary,per_security=rows,details=audits))]:
        (dest/(name+'.json')).write_text(json.dumps(obj,ensure_ascii=False,allow_nan=False,indent=2),encoding='utf-8')
    lines=['# آزمون ۰٫۹٫۵','',snap['as_of'],'','|شاخص|۰٫۹٫۲|فقط کنترل ریسک|فقط انتخاب سهم|هر دو|','|---|---:|---:|---:|---:|']
    for case,label in [('base','پایه'),('combined','فشار ترکیبی'),('temporal','دورهٔ زمانی'),('temporal_stress','فشار دورهٔ زمانی'),('book','دفتر سفارش')]:
        for key,title in [('return','بازده'),('drawdown','افت')]:
            lines.append('|'+title+' '+label+'|'+'|'.join(f'{v[case][key]:.2%}' for v in experiments.values())+'|')
        lines.append('|محقق‌شده با فروش جزئی (ریال) '+label+'|'+'|'.join(f"{v[case]['realized_including_partial_irr']:,.0f}" for v in experiments.values())+'|')
    lines+=['','دادهٔ تاریخی ثابت است. '+str(snap['counts']['priced'])+' شناسه از ۷۹۹ شناسه قیمت همان روز داشتند. نتایج شامل سود باز هستند. معاملات واقعی تأیید نشده‌اند. برای هر مدل ۱۰۰ هزار مسیر ۲۴۰ جلسه‌ای از بلوک‌های ۲۰ جلسه‌ای با بذر ۹۰۹ بازنمونه‌گیری شد. دوره‌های زمانی قبلاً دیده شده‌اند.','', 'آزمون اصلی ترکیب هر دو تغییر است. دو آزمایش دیگر فقط برای جداسازی اثرها هستند.','',str(gates)]
    (dest/'report-fa.md').write_text('\\n'.join(lines),encoding='utf-8')
    print('RESULT095 '+json.dumps(summary,ensure_ascii=False,allow_nan=False))
if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument('folder',type=Path)
    parser.add_argument('dest',type=Path)
    parser.add_argument('--late',action='store_true')
    args=parser.parse_args()
    run(args.folder,args.dest,args.late)
