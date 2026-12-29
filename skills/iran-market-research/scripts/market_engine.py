"""Local walk-forward model selection, market regime and screening. NumPy only for training; no AI API."""
from __future__ import annotations
import argparse,json,math,statistics,hashlib,collections,csv
from datetime import date
from pathlib import Path
import quant_model as q
FEATURES=list(q.NAMES)+['breadth','mean_return','breadth20','market_ret20','relative_ret','mean_dispersion','panel_count_log']

def panel(files,as_of=None):
    bysym={};day=collections.defaultdict(list);provenance=[]
    for path in files:
        name=Path(path).name.split('.')[0]
        if name in bysym:raise ValueError('Duplicate symbol names')
        rows,bad=q.load(path);rows=[r for r in rows if not as_of or r[0]<=date.fromisoformat(as_of)]
        if not rows:continue
        bysym[name]=rows
        for d,o,h,l,c,v,ref,last in rows:
            if v>0:day[d.isoformat()].append(q.clip(c/ref-1,-.5,.5))
        provenance.append({'symbol':name,'file':Path(path).name,'rows':len(rows),'invalid':bad,'first':str(rows[0][0]),'last':str(rows[-1][0]),'sha256':hashlib.sha256(Path(path).read_bytes()).hexdigest()})
    summary={};breadths=[];means=[]
    for d,rs in sorted(day.items()):
        b=sum(r>0 for r in rs)/len(rs);m=q.avg(rs);breadths.append(b);means.append(m)
        mb=q.avg(breadths[-20:]);mr=sum(means[-20:]);regime='bull' if mr>.04 else ('bear' if mr<-.04 else 'neutral')
        summary[d]={'breadth':b,'mean_return':m,'breadth20':mb,'market_ret20':mr,'dispersion':statistics.pstdev(rs),'n':len(rs),'regime':regime}
    res=[];latest=[]
    for sym,bars in bysym.items():
        raw_by_date={r[0].isoformat():r for r in bars}
        for f in q.features(bars,include_last=True):
            d=f['feature_date'];s=summary.get(d)
            if not s:continue
            source=raw_by_date[d]
            # Never include an untraded feature session in the score.
            if source[5]<=0:continue
            f['x'] += [s['breadth'],s['mean_return'],s['breadth20'],s['market_ret20'],f['x'][0]-s['mean_return'],s['dispersion'],math.log1p(s['n'])]
            f.update(symbol=sym,regime=s['regime'],panel_count=s['n'],last=source[7],official_close=source[4],volume=source[5])
            if f['date'] is None:latest.append(f);continue
            tgt=raw_by_date[f['date']];
            if tgt[5]<=0:continue
            f['target_return']=tgt[4]/tgt[6]-1
            # Diagnostic proxy only: same-session open-to-last, NOT confirmed executable.
            f['proxy_return']=tgt[7]/tgt[1]-1 if tgt[3]<=tgt[7]<=tgt[2] else None
            res.append(f)
    return sorted(res,key=lambda r:(r['date'],r['symbol'])),latest,provenance,summary

def matrix(rows):
    import numpy as np
    return np.array([r['x'] for r in rows],dtype=float),np.array([r['y'] for r in rows],dtype=float)
def sigmoid(v):
    import numpy as np
    return 1/(1+np.exp(-np.clip(v,-35,35)))

def logit(x,y,reg=.03):
    import numpy as np
    mean=x.mean(axis=0);sd=np.maximum(x.std(axis=0),1e-8);z=np.clip((x-mean)/sd,-6,6);z=np.column_stack([np.ones(len(z)),z]);w=np.zeros(z.shape[1]);w[0]=math.log((y.sum()+1)/(len(y)-y.sum()+1))
    for _ in range(100):
        g=z.T@(sigmoid(z@w)-y)/len(y);g[1:]+=reg*w[1:];w-=.15*g
    return {'type':'logit','mean':mean.tolist(),'sd':sd.tolist(),'weights':w.tolist()}

def boost(x,y,n_estimators=45,rate=.18):
    """Regularized gradient boosting of one-level trees; compact JSON export."""
    import numpy as np
    bias=math.log((y.sum()+1)/(len(y)-y.sum()+1));f=np.full(len(y),bias);trees=[]
    # Quantile thresholds, fitting using only training rows. Avoid pathological small leaves.
    candidates=[]
    for j in range(x.shape[1]):
        for t in np.unique(np.quantile(x[:,j],np.linspace(.1,.9,9))):
            mask=x[:,j]<=t;n=int(mask.sum())
            if n>=max(20,len(y)//100) and len(y)-n>=max(20,len(y)//100):candidates.append((j,float(t),mask))
    if not candidates:return {'type':'boost','bias':bias,'trees':[]}
    # Batch thresholds into a float matrix for fast deterministic gain evaluations.
    masks=np.stack([m for _,_,m in candidates]).astype(np.float32)
    for _ in range(n_estimators):
        p=sigmoid(f);g=(y-p).astype(np.float32);h=(p*(1-p)).astype(np.float32);gl=masks@g;hl=masks@h;gr=g.sum()-gl;hr=h.sum()-hl
        gain=gl**2/(hl+5)+gr**2/(hr+5);i=int(gain.argmax());j,t,m=candidates[i];l=float(rate*np.clip(gl[i]/(hl[i]+5),-2,2));r=float(rate*np.clip(gr[i]/(hr[i]+5),-2,2));f+=np.where(m,l,r);trees.append([j,t,l,r])
    return {'type':'boost','bias':bias,'trees':trees}

def predict(model,rows):
    # Portable inference, no NumPy, arbitrary code execution or pickle.
    out=[]
    for row in rows:
        x=row['x'];k=model['type']
        if len(x)!=len(FEATURES):raise ValueError('Feature dimension mismatch')
        if k=='logit':v=q.sigmoid(q.dot(model['weights'],[1]+q.transform(x,model['mean'],model['sd'])))
        elif k=='boost':v=q.sigmoid(model['bias']+sum(l if x[j]<=t else r for j,t,l,r in model['trees']))
        elif k=='ensemble':v=sum(a*predict(m,[row])[0] for a,m in zip(model['weights'],model['models']))
        elif k=='constant':v=model['value']
        elif k=='momentum':v=float(x[model['index']]>0)
        else:raise ValueError('Unknown model type')
        out.append(v)
    return out

def metric(rows,pp,t=.5):
    return q.scores([r['y'] for r in rows],[int(v>=t) for v in pp],pp)

def fit_select(train,val):
    # Cap fitting rows deterministically for large universes; chronological coverage maintained.
    fit_rows=train if len(train)<=120000 else [train[(i*len(train))//120000] for i in range(120000)]
    x,y=matrix(fit_rows); a=logit(x,y,.03);b=boost(x,y)
    models={'training_majority':{'type':'constant','value':float(y.mean()>=.5)},'always_up':{'type':'constant','value':1.},'momentum_1':{'type':'momentum','index':0},'momentum_5':{'type':'momentum','index':2},'logit':a,'gradient_boosted_stumps':b,'ensemble_equal':{'type':'ensemble','weights':[.5,.5],'models':[a,b]}}
    best=None;report={}
    for name,m in models.items():
        pp=predict(m,val)
        ts=(.45,.475,.5,.525,.55) if m['type'] in ('logit','boost','ensemble') else (.5,)
        for t in ts:
            s=metric(val,pp,t);report[f'{name}@{t}']=s;rank=(s['balanced_accuracy'] if s['balanced_accuracy'] is not None else -1,s['accuracy'])
            if best is None or rank>best[0]:best=(rank,name,t)
    _,name,t=best
    return name,t,models[name],models,report

def proxy(rows,pp,t,cost):
    # Equal weight among selected securities for each *target day*, cash on other observed days.
    by=collections.defaultdict(list);dropped=0;selected=0
    for r,p in zip(rows,pp):
        by[r['date']]
        if p<t:continue
        selected+=1
        if r['proxy_return'] is None:dropped+=1;continue
        by[r['date']].append((1+r['proxy_return'])*(1-cost)-1)
    rr=[q.avg(v) if v else 0 for _,v in sorted(by.items())];equity=1.;peak=1.;dd=0
    for r in rr:equity*=1+r;peak=max(peak,equity);dd=min(dd,equity/peak-1)
    sd=statistics.pstdev(rr) if len(rr)>1 else 0
    return {'selected':selected,'missing_trade_proxy':dropped,'sessions':len(rr),'hypothetical_return':equity-1,'max_drawdown':dd,'annualized_sharpe_zero_rf':q.avg(rr)/sd*math.sqrt(250) if sd else None,'assumed_roundtrip_cost':cost,'warning':'Illustrative only: no order-queue, actual fills, capital limits or verified costs. Not a tradable backtest.'}

def walk(files,first=2023,last=2026,start='2017-01-01',min_rows=100):
    rows,_,prov,summ=panel(files);rows=[r for r in rows if r['date']>=start];folds=[];alltest=[];allpp=[];allbinary=[];baseline=collections.defaultdict(list);final=None
    for yr in range(first,last+1):
        # Feature date and outcome both precede next partition boundary. Purge cross-boundary predictions.
        tr=[r for r in rows if r['date']<f'{yr-1}-01-01']; va=[r for r in rows if f'{yr-1}-01-01'<=r['feature_date'] and r['date']<f'{yr}-01-01']; te=[r for r in rows if f'{yr}-01-01'<=r['feature_date'] and r['date']<f'{yr+1}-01-01']
        if min(len(tr),len(va),len(te))<min_rows:continue
        name,t,model,models,report=fit_select(tr,va);pp=predict(model,te)
        entry={'year':yr,'train':len(tr),'validation':len(va),'test':len(te),'first_test':min(r['date'] for r in te),'last_test':max(r['date'] for r in te),'chosen':name,'threshold':t,'selected':metric(te,pp,t),'validation_candidates':report,'baselines':{n:metric(te,predict(m,te)) for n,m in models.items()},'regimes':{}}
        for regime in ('bull','bear','neutral'):
            chosen=[i for i,r in enumerate(te) if r['regime']==regime];entry['regimes'][regime]=metric([te[i] for i in chosen],[pp[i] for i in chosen],t)
        entry['execution_proxy']=[proxy(te,pp,t,c) for c in (.005,.01,.02)]
        folds.append(entry);alltest.extend(te);allpp.extend(pp);allbinary.extend(int(p>=t) for p in pp)
        for n in ('training_majority','always_up','momentum_1','momentum_5'):baseline[n].extend(predict(models[n],te))
        final={'model':model,'name':name,'threshold':t,'training_before':f'{yr-1}-01-01','validation_before':f'{yr}-01-01','features':FEATURES,'symbols':[p['symbol'] for p in prov],'panel_mode':'available symbols at feature date; inference universe should match'}
    if not folds:raise ValueError('No valid chronological folds')
    result=q.scores([r['y'] for r in alltest],allbinary,allpp);byreg={};bysym={}
    for key,output in [('regime',byreg),('symbol',bysym)]:
        for v in sorted(set(r[key] for r in alltest)):
            inds=[i for i,r in enumerate(alltest) if r[key]==v];output[v]=q.scores([alltest[i]['y'] for i in inds],[allbinary[i] for i in inds],[allpp[i] for i in inds])
    return {'method':'Yearly walk-forward: train through y-2, validate y-1, select model and threshold solely on validation, test y; outcome and features must be within partition. Prior 2026 sample already examined in v0.3.0, so retrospective evaluation not a fresh blind test.','data':prov,'features':FEATURES,'folds':folds,'pooled':result,'baselines':{n:metric(alltest,p) for n,p in baseline.items()},'by_regime':byreg,'by_symbol':bysym,'deployment_model':final,'warnings':['Selected universe / survival and correlated dates bias results.','Panel features are based only on observed symbols, not official market index.','Official closing direction relative to reference, not executable return.','No order execution or LLM API; local model scores are uncalibrated.']}

def screen(files,model_path,as_of,top=20,max_age=7):
    obj=json.loads(Path(model_path).read_text(encoding='utf-8-sig'));md=obj.get('deployment_model',obj)
    if md['features']!=FEATURES:raise ValueError('Incompatible model')
    if as_of<md['validation_before']:raise ValueError('Cannot apply model to historical period before validation completes')
    _,latest,prov,summary=panel(files,as_of);trained=set(md['symbols']);actual={p['symbol'] for p in prov};same=trained==actual
    result=[]
    for r in latest:
        age=(date.fromisoformat(as_of)-date.fromisoformat(r['feature_date'])).days
        s=predict(md['model'],[r])[0] if age<=max_age and same else None
        result.append({'symbol':r['symbol'],'feature_date':r['feature_date'],'age_days':age,'official_close':r['official_close'],'last':r['last'],'volume':r['volume'],'score':s,'direction_research':('up' if s>=md['threshold'] else 'not_up') if s is not None else None,'regime':r['regime'],'panel_count':r['panel_count'],'status':'verify session completeness' if s is not None else 'stale or different panel universe'})
    result.sort(key=lambda r:r['score'] if r['score'] is not None else -1,reverse=True)
    return {'as_of':as_of,'universe_match':same,'symbols':len(result),'model':md['name'],'ranked':result[:top],'warning':'Rank is research-only uncalibrated, no live confirmation, no recommendation; changed universe needs retraining.'}

def main():
    p=argparse.ArgumentParser(description=__doc__);s=p.add_subparsers(dest='cmd',required=True)
    w=s.add_parser('walk');w.add_argument('files',nargs='+');w.add_argument('--first',type=int,default=2023);w.add_argument('--last',type=int,default=2026);w.add_argument('--start',default='2017-01-01')
    a=s.add_parser('screen');a.add_argument('files',nargs='+');a.add_argument('--model',required=True);a.add_argument('--as-of',required=True);a.add_argument('--top',type=int,default=20)
    v=p.parse_args();obj=walk(v.files,v.first,v.last,v.start) if v.cmd=='walk' else screen(v.files,v.model,v.as_of,v.top);print(json.dumps(obj,ensure_ascii=False,indent=2,allow_nan=False))
if __name__=='__main__':main()
