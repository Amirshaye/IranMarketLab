"""Independent source collection, no AI API keys; public-data network access is optional."""
import argparse, csv, json
from datetime import date, datetime, timezone
from pathlib import Path
import live_data as live
import quant_model as q

def prediction(path,model_path,as_of):
    bars,bad=q.load(path); bars=[b for b in bars if b[0]<=date.fromisoformat(as_of)]
    if len(bars)<51: raise ValueError('Need 51 valid preceding sessions with reference close')
    info=json.loads(Path(model_path).read_text(encoding='utf-8-sig'))
    model=info['selected']; features=q.features(bars,include_last=True); row=features[-1]
    if row['y'] is not None: raise ValueError('Latest feature alignment failed')
    name=model['model']; threshold=model['threshold']; trained=model['trained']
    if trained: score=q.prob(trained,row)
    elif name=='momentum_1': score=float(row['x'][0]>0)
    elif name=='momentum_5': score=float(row['x'][2]>0)
    elif name=='trend_20': score=float(row['trend'])
    else: score=model['baseline_up']
    age=(date.fromisoformat(as_of)-bars[-1][0]).days
    return {'as_of':as_of,'feature_date':row['feature_date'],'age_calendar_days':age,'data_status':'stale' if age>7 else 'check session completeness','model':name,'score':score,'threshold':threshold,'direction':'unavailable_stale' if age>7 else ('up' if score>=threshold else 'not_up'),'invalid_rows':bad,'warning':'Uncalibrated direction score, not odds, trade advice or executable return. Trained on five selected equities; verify raw price basis and latest completed session.'}

def collect(symbol,directory,as_of,code=None,pages=3):
    date.fromisoformat(as_of); dst=Path(directory); dst.mkdir(parents=True,exist_ok=True)
    out={'symbol':symbol,'as_of':as_of,'retrieved_utc':datetime.now(timezone.utc).isoformat(),'status':{}}
    try:
        code=code or live.resolve(symbol)
        if not str(code).isdecimal(): raise ValueError('Numeric instrument code required')
        data,rejected=live.fetch_history(code,end=date.fromisoformat(as_of),official_close=True)
        with (dst/'history.csv').open('w',encoding='utf-8',newline='') as f:
            w=csv.DictWriter(f,fieldnames=list(data[0]));w.writeheader();w.writerows(data)
        out['market']={'insCode':code,'source':f'{live.TSE}/ClosingPrice/GetClosingPriceDailyList/{code}/0','last_session':data[-1]['date'],'rows':len(data),'rejected_rows':len(rejected),'csv':'history.csv'}
        out['status']['market']='available; verify freshness and price basis'
        try: out['orderflow']=live.fetch_orderflow(code,data[-1]['date']);out['status']['orderflow']='available'
        except Exception as e: out['status']['orderflow']='unavailable: '+str(e)
    except Exception as e: out['status']['market']='unavailable: '+str(e)
    try:
        out['disclosures']=live.codal_disclosures(symbol,as_of,pages);out['status']['codal']='metadata only; coverage bounded; original statements require verification';out['codal_source']=live.CODAL
    except Exception as e: out['status']['codal']='unavailable: '+str(e)
    (dst/'sources.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8')
    return out

def main():
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='cmd',required=True)
    c=sub.add_parser('collect');c.add_argument('symbol');c.add_argument('directory');c.add_argument('--as-of',required=True);c.add_argument('--inscode');c.add_argument('--pages',type=int,choices=range(1,11),default=3)
    x=sub.add_parser('predict');x.add_argument('csv');x.add_argument('--model',required=True);x.add_argument('--as-of',required=True)
    a=p.parse_args();obj=collect(a.symbol,a.directory,a.as_of,a.inscode,a.pages) if a.cmd=='collect' else prediction(a.csv,a.model,a.as_of)
    print(json.dumps(obj,ensure_ascii=False,indent=2,allow_nan=False))
if __name__=='__main__': main()
