"""0.9.4 research candidate. Adjust new entries only. Never route broker orders."""
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
import json, math, sys
import numpy as np
from run092 import collect, choose, route, evaluate_all, EXPECTED, REVISION
from selection080 import evaluate, scenarios
from universe_research import rolling_sum, screening, per_security, CORE
from review090 import load_report
from strategy090 import Guard

def consensus(current,previous,legacy,n,blend,persistence):
    """Only rerank currently eligible names. Past absence is a penalty, never an entry."""
    if blend not in (0.,.5,1.) or persistence not in (0.,.25,.5):
        raise ValueError('Invalid profile')
    orders=[]
    prior=np.full(n,n,dtype=float)
    for ids,b,c in zip(current,previous,legacy,strict=True):
        ids=np.asarray(ids,dtype=int)
        if len(set(ids))!=len(ids) or set(ids)!=set(b) or set(ids)!=set(c):
            raise ValueError('Inconsistent eligible names')
        rank=np.arange(len(ids),dtype=float)
        votes=[]
        for seq in (b,c):
            pos=np.full(n,n,dtype=float)
            pos[np.asarray(seq,dtype=int)]=rank
            votes.append(pos[ids])
        score=(1-blend)*rank+blend*(votes[0]+votes[1])/2
        if orders:
            score+=persistence*np.clip(prior[ids]-score,-8,8)
        prior.fill(n)
        prior[ids]=rank
        orders.append(ids[np.argsort(score,kind='stable')])
    return orders

def variant(model,previous,base,blend,persistence):
    ranks=consensus(model.order['industry'],previous.order['industry'],base.order['industry'],
                    len(model.p.ids),blend,persistence)
    return replace(model,order={**model.order,'industry':ranks})

def development(m,g):
    rows=[]
    for start,end in [('2023-01-01','2023-12-31'),('2024-01-01','2024-12-31'),('2023-01-01','2024-12-31')]:
        for name,kw in scenarios().items():
            a=evaluate(m,g,start=start,end=end,**kw)
            rows.append(dict(start=start,end=end,case=name,net=a['return'],dd=a['drawdown'],entries=a['entries']))
    return rows

def objective(rows,control):
    scores=[]
    for r,b in zip(rows,control,strict=True):
        change=math.log1p(r['net'])-math.log1p(b['net'])+2*(r['dd']-b['dd'])
        scores.append(change)
    return .5*min(scores)+.5*sum(scores)/len(scores)
    
def metrics(result):
    return {k:result[k] for k in ('return','drawdown','completed','open_positions','win_rate','realized_including_partial_irr','unrealized_irr')}

def run(folder,dest):
    old=load_report(Path(__file__).parent/'examples/market-report-v0.9.2.json')
    args=SimpleNamespace(sqlite=folder/'tse.sqlite',prior=folder/'prior.zip',morning=folder/'morning.zip',
        latest=folder/'latest.zip',monthly=folder/'core.db',filings=folder/'statements',workers=3,
        revision=REVISION,as_of=EXPECTED,previous_day='2026-12-28')
    z,base,legacy,previous,lim,x,pred,cal,books,depth,*_=collect(args)
    profile,_=choose(previous,lim,x,pred)
    model,guard=route(previous,lim,x,pred,profile)
    ref,_=evaluate_all(model,guard,depth)
    if ref['path']!=old['paths']['v090'] or ref['mc']!=old['comparison']['v090']['mc'] or CORE!=old['policy']:
        raise ValueError('0.9.2 replay changed')
    if z.p.stats['final_snapshot']!=old['snapshot']:raise ValueError('Snapshot mismatch')
    control=development(model,guard)
    trials=[]
    for blend in (0.,.5,1.):
        for persistence in (0.,.25,.5):
            if blend==persistence==0:continue
            m=variant(model,previous,base,blend,persistence)
            rows=development(m,guard)
            trials.append(dict(blend=blend,persistence=persistence,score=objective(rows,control),rows=rows))
    best=max(trials,key=lambda t:t['score'])
    m=variant(model,previous,base,best['blend'],best['persistence'])
    g=guard
    if m.order['renewal'] is not model.order['renewal']:raise ValueError('Renewal changed')
    result,trace=evaluate_all(m,g,depth)
    rows=screening(m)
    per_security(m,rows,'industry',240,core=True,overlay=g)
    if len(rows)!=799 or [x['ins_code'] for x in rows]!=[x['ins_code'] for x in old['per_security']]:
        raise ValueError('Universe changed')
    if result['mc']['paths']!=100000 or result['stress']['strict']['entries']!=0:raise ValueError('Audit incomplete')
    def view(a):
        return dict(base=metrics(a['continuous']),combined=metrics(a['stress']['combined']),
            temporal=metrics(a['holdout']['base']),temporal_stress=metrics(a['holdout']['combined']),
            book=metrics(a['stress']['two_snapshots']),mc=a['mc'])
    a,b=view(ref),view(result)
    gates={k:b[k]['return']>a[k]['return'] and b[k]['drawdown']>=a[k]['drawdown'] for k in ('base','combined','temporal','temporal_stress')}
    gates['book_realized_positive']=b['book']['realized_including_partial_irr']>0
    gates['independent_forward']=False
    # Retain the incumbent automatically if any historical risk/return check fails.
    research_selection='candidate' if best['score']>0 and all(gates.values()) else 'baseline'
    summary=dict(research_selection=research_selection,version='0.9.4-rc1',status='RESEARCH_ONLY_NO_TRADE',decision='ABSTAIN',promoted=False,
        snapshot=old['snapshot'],baseline=a,candidate=b,policy=CORE,checks=gates,parameters={k:best[k] for k in ('blend','persistence','score')})
    dest.mkdir(exist_ok=True,parents=True)
    for name,obj in [('summary',summary),('audit',dict(summary,control=control,trials=trials,per_security=rows,details=result))]:
        (dest/(name+'.json')).write_text(json.dumps(obj,ensure_ascii=False,allow_nan=False,indent=2),encoding='utf-8')
    alternatives=[a]+[json.loads((Path(__file__).parent/'examples'/f).read_text(encoding='utf-8'))['candidate'] for f in ('rejected-093-rc1.json','comparison-093-rc2.json')]+[b]
    lines=['# مقایسهٔ پژوهشی ۰٫۹٫۴','',old['snapshot']['as_of'],'','|معیار|۰٫۹٫۲|آزمایش اول ۰٫۹٫۳|آزمایش دوم ۰٫۹٫۳|۰٫۹٫۴|','|---|---:|---:|---:|---:|']
    for case,label in [('base','پایه'),('combined','فشار ترکیبی'),('temporal','دورهٔ زمانی'),('temporal_stress','فشار دورهٔ زمانی')]:
        for key,title in [('return','بازده'),('drawdown','افت')]:
            lines.append('|'+title+' '+label+'|'+'|'.join(f'{v[case][key]:.2%}' for v in alternatives)+'|')
    lines+=['','این بازده‌ها تجمعی و شامل موقعیت‌های باز هستند. دورهٔ ۲۰۲۵–۲۰۲۶ از قبل مشاهده شده است. این آزمون، اجرای واقعی یا سودآوری آینده را تأیید نمی‌کند.','', 'نتیجهٔ محقق‌شدهٔ دفتر سفارش به ریال: '+str(b['book']['realized_including_partial_irr']), 'تعداد معاملات بستهٔ دفتر سفارش: '+str(b['book']['completed']),'','وضعیت: پژوهشی، بدون معامله و بدون ارتقای خودکار.']
    (dest/'report-fa.md').write_text('\\n'.join(lines),encoding='utf-8')
    print('RESULT094 '+json.dumps(summary,ensure_ascii=False,allow_nan=False))
if __name__=='__main__':run(Path(sys.argv[1]),Path(sys.argv[2]))
