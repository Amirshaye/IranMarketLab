"""Reproducible historical directional benchmark. Not a trading simulation."""
import argparse,csv,hashlib,json,math,statistics
from pathlib import Path
from datetime import date
import iran_market as m

def benchmark(path,split="2020-02-20"):
    entries=[];bad=0;seen=set()
    with Path(path).open(encoding="utf-8-sig",newline="") as f:
        for r in csv.DictReader(f):
            try:
                d=date.fromisoformat(r["date"])
                close=m.number(r["close"],"close"); ref=m.number(r["prev_close"],"prev_close")
                if not close or not ref: raise ValueError("Nonpositive price")
                if d in seen: raise ValueError("Duplicate date")
                seen.add(d);entries.append((d,close,ref))
            except (ValueError,TypeError,KeyError):bad+=1
    entries.sort()
    if len(entries)<80: raise ValueError("Insufficient data")
    split=date.fromisoformat(split)
    # Construct a price-return index from the exchange/vendor reference close.
    # Corporate action adjustment basis remains unverified; no executable returns claimed.
    trend=[];level=100;signals=[];skipped=0
    for i,(d,c,ref) in enumerate(entries):
        change=c/ref-1
        if len(trend)>=50 and i:
            pred=int(m.sma(trend,20)>m.sma(trend,50))
            actual=int(change>0)
            signals.append((d,pred,actual))
        if abs(change)>.25:
            # Reset only AFTER scoring the current outcome: no hindsight exclusion.
            trend=[];level=100;skipped+=1;continue
        level*=1+change;trend.append(level)
    train=[x for x in signals if x[0]<split]; test=[x for x in signals if x[0]>=split]
    if not train or not test: raise ValueError("Missing train/holdout")
    base=int(sum(x[2] for x in train)>=len(train)/2)
    def score(data):
        tp=sum(p==1 and y==1 for _,p,y in data);tn=sum(p==0 and y==0 for _,p,y in data)
        fp=sum(p==1 and y==0 for _,p,y in data);fn=sum(p==0 and y==1 for _,p,y in data)
        return {"n":len(data),"accuracy_pct":100*(tp+tn)/len(data),"baseline_accuracy_pct":100*sum(base==y for _,_,y in data)/len(data),
                "always_up_accuracy_pct":100*sum(y for _,_,y in data)/len(data),"balanced_accuracy_pct":50*(tp/(tp+fn)+tn/(tn+fp)) if tp+fn and tn+fp else None,
                "tp":tp,"tn":tn,"fp":fp,"fn":fn}
    return {"file":Path(path).name,"sha256":hashlib.sha256(Path(path).read_bytes()).hexdigest(),"valid_rows":len(entries),"invalid_rows":bad,"observed_extreme_resets":skipped,
            "first":entries[0][0].isoformat(),"last":entries[-1][0].isoformat(),"split":split.isoformat(),"training":score(train),"holdout":score(test),
            "baseline_training_majority":"up" if base else "not_up"}
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("files",nargs="+");p.add_argument("--split",default="2020-02-20");args=p.parse_args()
    result=[benchmark(f,args.split) for f in args.files]
    n=sum(r["holdout"]["n"] for r in result)
    acc=sum(r["holdout"]["accuracy_pct"]*r["holdout"]["n"] for r in result)/n
    base=sum(r["holdout"]["baseline_accuracy_pct"]*r["holdout"]["n"] for r in result)/n
    print(json.dumps({"method":"Fixed prior-session SMA20/50 predicts next observed session up vs not-up; reset at absolute reference returns >25%; training-majority baseline; chronological holdout",
      "limitations":["Archive only, not current live data","Survivorship and source adjustment uncertainty","Extreme outcomes evaluated if prior warmup available; 50-session warmup after observed resets excludes subsequent dates","Accuracy is not profitability; no execution modeled; no claims about LLM predictive performance"],
      "symbols":result,"pooled_holdout":{"n":n,"accuracy_pct":acc,"baseline_accuracy_pct":base}},ensure_ascii=False,indent=2))
if __name__=="__main__":main()

