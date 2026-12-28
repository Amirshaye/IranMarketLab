"""Chronological, reproducible direction classifier. No AI API or third-party dependency."""
from __future__ import annotations
import argparse,csv,json,math,statistics,hashlib
from datetime import date
from pathlib import Path
from collections import defaultdict
NAMES=("ret1","ret2","ret5","ret10","ret20","ret50","vol5","vol20","volume_ratio","range","close_location","last_vs_final","open_gap","streak")
def clip(x,a=-1,b=1):return min(b,max(a,x))
def avg(xs):return sum(xs)/len(xs)
def sigmoid(x):return 1/(1+math.exp(-clip(x,-35,35)))
def dot(a,b):return sum(x*y for x,y in zip(a,b))
def load(path):
    rows=[];seen=set();invalid=0
    with Path(path).open(encoding="utf-8-sig",newline="") as f:
        for r in csv.DictReader(f):
            try:
                d=date.fromisoformat(r["date"])
                o,h,l,c,v=[float(r[k]) for k in ("open","high","low","close","volume")]
                ref=float(r["prev_close"]);last=float(r.get("last") or c)
                if not all(math.isfinite(x) for x in (o,h,l,c,v,ref,last)) or min(o,h,l,c,ref,last)<=0 or v<0 or l>h or not l<=o<=h or d in seen: raise ValueError("invalid row")
                seen.add(d);rows.append((d,o,h,l,c,v,ref,last))
            except (ValueError,TypeError,KeyError):invalid+=1
    return sorted(rows),invalid

def features(rows, include_last=False):
    returns=[];volumes=[];result=[]
    for i,(d,o,h,l,c,v,ref,last) in enumerate(rows):
        if i and d<=rows[i-1][0]:raise ValueError("dates must be ordered")
        r=clip(c/ref-1,-.5,.5); returns.append(r); volumes.append(v)
        if len(returns)<51 or (i==len(rows)-1 and not include_last):continue
        rs=returns
        # The feature row uses only data at or before t. Target is session t+1.
        streak=sum(1 if x>0 else -1 if x<0 else 0 for x in rs[-5:])/5
        a=[sum(rs[-k:]) for k in (1,2,5,10,20,50)]
        a += [statistics.pstdev(rs[-5:]),statistics.pstdev(rs[-20:]),
              math.log((v+1)/(avg(volumes[-21:-1])+1)),clip((h-l)/ref,0,1),
              clip((2*last-h-l)/(h-l),-2,2) if h>l else 0,
              clip(last/c-1,-.25,.25),clip(o/ref-1,-.5,.5),streak]
        if i==len(rows)-1: nd=None; y=None
        else:
            nd,_,_,_,nc,_,nr,_=rows[i+1]; y=int(nc>nr)
        result.append({"date":nd.isoformat() if nd else None,"feature_date":d.isoformat(),"x":a,"y":y,"trend":int(sum(rs[-20:])>0)})
    return result

def transform(x,mean,sd):return [clip((v-m)/s,-6,6) for v,m,s in zip(x,mean,sd)]
def fit(data,reg=.03):
    if len(data)<100:raise ValueError("Need at least 100 training examples")
    x=[r["x"] for r in data]; ys=[r["y"] for r in data]
    mean=[avg([a[i] for a in x]) for i in range(len(NAMES))]
    sd=[max(statistics.pstdev([a[i] for a in x]),1e-8) for i in range(len(NAMES))]
    xx=[[1]+transform(a,mean,sd) for a in x]
    w=[0.0]*(len(NAMES)+1);w[0]=math.log((sum(ys)+1)/(len(ys)-sum(ys)+1))
    # Deterministic full-batch gradient descent; no future examples.
    for epoch in range(90):
        g=[0.0]*len(w)
        for a,b in zip(xx,ys):
            err=sigmoid(dot(w,a))-b
            for j in range(len(w)):g[j]+=err*a[j]
        for j in range(len(w)):w[j]-=.15*(g[j]/len(xx)+(reg*w[j] if j else 0))
    return {"weights":w,"mean":mean,"sd":sd,"regularization":reg}
def prob(model,row):return sigmoid(dot(model["weights"],[1]+transform(row["x"],model["mean"],model["sd"])))
def scores(ys,pred,probs=None):
    if not ys:return {"n":0}
    tp=sum(y==1 and p==1 for y,p in zip(ys,pred));tn=sum(y==0 and p==0 for y,p in zip(ys,pred))
    fp=sum(y==0 and p==1 for y,p in zip(ys,pred));fn=sum(y==1 and p==0 for y,p in zip(ys,pred))
    out={"n":len(ys),"accuracy":(tp+tn)/len(ys),"balanced_accuracy":(tp/(tp+fn)+tn/(tn+fp))/2 if tp+fn and tn+fp else None,
         "up_rate":sum(ys)/len(ys),"tp":tp,"tn":tn,"fp":fp,"fn":fn}
    if probs is not None:out["brier"]=avg([(p-y)**2 for p,y in zip(probs,ys)])
    return out
def metrics(rows,fn,threshold=.5):
    pp=[fn(r) for r in rows];ys=[r["y"] for r in rows]
    return scores(ys,[int(p>=threshold) for p in pp],pp)

def research(paths,train_end="2023-12-31",validation_end="2025-12-31",start="2017-01-01"):
    if not start<train_end<validation_end:raise ValueError("Invalid date boundaries")
    date.fromisoformat(train_end);date.fromisoformat(validation_end);date.fromisoformat(start)
    allrows=[];provenance=[]
    for path in paths:
        raw,bad=load(path)
        # use earlier records for warmup, exclude target dates earlier than start
        r=[x for x in features(raw) if x["date"]>=start]
        name=Path(path).name.split(".")[0]
        for x in r:x["symbol"]=name
        allrows+=r
        provenance.append({"file":Path(path).name,"symbol":name,"raw_rows":len(raw),"invalid_rows":bad,"first":str(raw[0][0]),"last":str(raw[-1][0]),"sha256":hashlib.sha256(Path(path).read_bytes()).hexdigest()})
    train=[r for r in allrows if r["date"]<=train_end];val=[r for r in allrows if train_end<r["date"]<=validation_end];test=[r for r in allrows if r["date"]>validation_end]
    if min(len(train),len(val),len(test))<50:raise ValueError("Need distinct training, validation and holdout")
    base=float(sum(r["y"] for r in train)>=len(train)/2)
    models={f"logit_{reg}":fit(train,reg) for reg in (.005,.03,.12)}
    candidates={"majority":lambda r:base,"momentum_1":lambda r:float(r["x"][0]>0),"momentum_5":lambda r:float(r["x"][2]>0),"trend_20":lambda r:float(r["trend"])}
    for n,m in models.items():candidates[n]=lambda r,m=m:prob(m,r)
    validation={};best=None
    for name,fn in candidates.items():
        thresholds=[.45,.475,.5,.525,.55] if name.startswith("logit") else [.5]
        for t in thresholds:
            s=metrics(val,fn,t)
            key=f"{name}@{t}"
            validation[key]=s
            # predefined primary criterion: balanced accuracy, with accuracy tie-breaker.
            score=(s["balanced_accuracy"] or 0,s["accuracy"])
            if best is None or score>best[0]:best=(score,name,t)
    _,selected,t=best;fn=candidates[selected]
    baseline=metrics(test,candidates["majority"]);res=metrics(test,fn,t)
    # Strictly validation-chosen threshold for optional abstention, only on probability model.
    coverage_report=None;margin=None
    if selected.startswith("logit"):
        choices=[]
        for m in (.025,.05,.075,.1,.15):
            pv=[r for r in val if abs(fn(r)-t)>=m]
            if len(pv)>=.30*len(val):
                s=metrics(pv,fn,t)
                choices.append(((s["balanced_accuracy"] or 0,s["accuracy"]),m,len(pv)/len(val)))
        if choices:
            _,margin,vc=max(choices)
            pt=[r for r in test if abs(fn(r)-t)>=margin]
            coverage_report={"margin":margin,"validation_coverage":vc,"test_coverage":len(pt)/len(test),"test":metrics(pt,fn,t)}
    per={}
    for sym in sorted({r["symbol"] for r in test}):
        rr=[r for r in test if r["symbol"]==sym];per[sym]={"selected":metrics(rr,fn,t),"majority":metrics(rr,candidates["majority"])}
    return {"method":"Target: next observed session official closing price > provider reference previous close. Prior-session-only features; fixed dates; model and threshold chosen on validation balanced accuracy.",
            "dates":{"train_end":train_end,"validation_end":validation_end,"start":start,"holdout_first":min(r["date"] for r in test),"holdout_last":max(r["date"] for r in test)},
            "row_counts":{"train":len(train),"validation":len(val),"holdout":len(test)},
            "selected":{"model":selected,"threshold":t,"trained":models.get(selected),"baseline_up":base,"abstention_margin":margin},
            "validation_candidates":validation,"holdout":{"selected":res,"majority":baseline,"momentum_1":metrics(test,candidates["momentum_1"]),"trend_20":metrics(test,candidates["trend_20"]),"by_symbol":per,"selective":coverage_report},
            "data":provenance,"warnings":["Direction classification only, not profitability or executable fills.","Selected surviving five equities; correlated observations, no generalization proof.","Provider previous close and adjustment basis are not independently validated; next *observed* session may follow a halt.","No API or LLM predictor required; probabilities are uncalibrated model scores, not reliable odds."]}
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("files",nargs="+");p.add_argument("--train-end",default="2023-12-31");p.add_argument("--validation-end",default="2025-12-31");p.add_argument("--start",default="2017-01-01")
    a=p.parse_args();print(json.dumps(research(a.files,a.train_end,a.validation_end,a.start),ensure_ascii=False,indent=2,allow_nan=False))
if __name__=="__main__":main()
