"""Import user-authorized Rahavard daily table observations and cross-check overlapping sessions.
Input rows (no header): Jalali date, open, high, low, official close, close difference,
last, last difference, exact daily volume. This does not scrape or authenticate.
"""
from __future__ import annotations
import argparse,csv,json,math,hashlib
from pathlib import Path
from datetime import date
import live_data
import quant_model as q
import market_engine as me
FIELDS=['date','open','high','low','close','volume','prev_close','last']
def parse(path,as_of):
    cutoff=date.fromisoformat(as_of);rows={}
    with Path(path).open(encoding='utf-8-sig',newline='') as f:
        for i,r in enumerate(csv.reader(f),1):
            if not r:continue
            if len(r)!=9:raise ValueError(f'Row {i}: expected nine fields')
            d=live_data.publication(r[0]); day=date.fromisoformat(d)
            if day>cutoff:raise ValueError('Observation after completed-session cutoff')
            o,h,l,c,dc,last,dl,v=map(int,r[1:]);ref=c-dc
            if ref!=last-dl or min(o,h,l,c,last,ref)<=0 or not l<=o<=h or not l<=last<=h or v<=0:raise ValueError(f'Invalid daily quote: {d}')
            if d in rows:raise ValueError('Duplicate session '+d)
            rows[d]=[o,h,l,c,v,ref,last]
    return rows

def merge(old_path,observed_path,output_path,as_of,minimum_overlap=3):
    old,bad=q.load(old_path);prior={str(d):[o,h,l,c,v,ref,last] for d,o,h,l,c,v,ref,last in old};new=parse(observed_path,as_of)
    overlap=sorted(set(prior)&set(new))
    if len(overlap)<minimum_overlap:raise ValueError('Insufficient overlapping sessions for source compatibility')
    for d in overlap:
        if prior[d]!=new[d]:raise ValueError('Cross-source mismatch on '+d)
    if any(d not in new for d in prior if min(overlap)<=d<=max(prior)):raise ValueError('New source has gaps inside the overlap')
    earlier=max(prior);fresh={d:r for d,r in new.items() if d>earlier}
    if not fresh:raise ValueError('No new sessions')
    merged={**prior,**fresh};out=Path(output_path);out.parent.mkdir(parents=True,exist_ok=True)
    with out.open('w',encoding='utf-8',newline='') as f:
        w=csv.writer(f);w.writerow(FIELDS)
        for d,r in sorted(merged.items()):w.writerow([d,*[int(v) if float(v).is_integer() else v for v in r]])
    sha=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()
    return {'symbol':Path(old_path).name.split('.')[0],'prior_rows':len(prior),'prior_invalid':bad,'observed_rows':len(new),'overlap_exact':len(overlap),'fields_compared':FIELDS[1:],'added_rows':len(fresh),'first_added':min(fresh),'last_added':max(fresh),'source_sha256':sha(observed_path),'old_sha256':sha(old_path),'merged_sha256':sha(out),'note':'Reference derived independently as official close minus reported change, checked against last-minus-change; no current intraday row included.'}

def fresh_test(files,model_path,after,provenance):
    model=json.loads(Path(model_path).read_text(encoding='utf-8-sig'))['deployment_model'];
    if model['features']!=me.FEATURES or model['validation_before']>after:raise ValueError('Model incompatible or validated after test boundary')
    rows,_,prov,_=me.panel(files);test=[r for r in rows if r['date']>after and r['feature_date']>=after]
    if set(model['symbols'])!={p['symbol'] for p in prov}:raise ValueError('Training and test panel mismatch')
    if not test:raise ValueError('No unseen test rows')
    pp=me.predict(model['model'],test);t=model['threshold']; ys=[r['y'] for r in test];
    base={'momentum_1':me.metric(test,[float(r['x'][0]>0) for r in test]),'always_up':me.metric(test,[1.]*len(test)),'always_down':me.metric(test,[0.]*len(test))};per={}
    for sym in sorted(set(r['symbol'] for r in test)):
        idx=[i for i,r in enumerate(test) if r['symbol']==sym];per[sym]=me.metric([test[i] for i in idx],[pp[i] for i in idx],t)
    return {'status':'fresh_temporal_test','source':'Rahavard365 visible daily trade tables, authorized user access, 2026-12-28; prior archive verified overlap','after':after,'first_target':min(r['date'] for r in test),'last_target':max(r['date'] for r in test),'model':model['name'],'threshold':t,'frozen_model_sha256':hashlib.sha256(Path(model_path).read_bytes()).hexdigest(),'validation_before':model['validation_before'],'metrics':me.metric(test,pp,t),'baselines':base,'per_symbol':per,'execution_proxy':[me.proxy(test,pp,t,c) for c in (.005,.01,.02)],'merge_provenance':provenance,'warnings':['Model and threshold were frozen before these new historical records were retrieved. This is a retrospective chronological evaluation, not timestamped prospective paper trading.','Five selected large equities, correlated sessions; not representative of the whole market.','Official close over reported reference direction, not profit or trade execution.','No current day row included. No raw third-party data or account information redistributed.']}

def main():
    p=argparse.ArgumentParser(description=__doc__);s=p.add_subparsers(dest='cmd',required=True);m=s.add_parser('merge');m.add_argument('old');m.add_argument('observed');m.add_argument('output');m.add_argument('--as-of',required=True);t=s.add_parser('test');t.add_argument('files',nargs='+');t.add_argument('--model',required=True);t.add_argument('--after',required=True);t.add_argument('--provenance',required=True);a=p.parse_args();obj=merge(a.old,a.observed,a.output,a.as_of) if a.cmd=='merge' else fresh_test(a.files,a.model,a.after,json.loads(Path(a.provenance).read_text(encoding='utf-8-sig')));print(json.dumps(obj,indent=2,ensure_ascii=False,allow_nan=False))
if __name__=='__main__':main()
