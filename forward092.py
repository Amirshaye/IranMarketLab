"""Freeze predictions before results; append-only local journal, no orders or AI API."""
import hashlib,json,sqlite3
from pathlib import Path
from datetime import datetime,timedelta
from review090 import load_report
from monitor070 import instant,tape,read_tape
from evidence import ZONE,good

def freeze(report,journal,now=None):
    r=load_report(report)
    now=now or datetime.now(ZONE);ts=instant(r['snapshot']['as_of'])
    if now.tzinfo is None or not 0<=(now-ts).total_seconds()<=900 or now.date()!=ts.date() or ts.hour<14:
        raise ValueError('Require a fresh, completed-session forecast; never backdate')
    forecasts={x['ins_code']:{'symbol':x['symbol'],'close':x['snapshot']['official_close'],'p':x['forecast']['1']['probability_net_positive']} for x in r['per_security'] if x['refresh_state']=='priced' and x['forecast']['1']['probability_net_positive'] is not None}
    if not forecasts:raise ValueError('No valid forecasts')
    item=dict(captured=now.isoformat(),as_of=ts.isoformat(),report_sha256=hashlib.sha256(Path(report).read_bytes()).hexdigest(),forecasts=forecasts,mode='RESEARCH_ONLY_NO_TRADE')
    raw=json.dumps(item,ensure_ascii=False,sort_keys=True,allow_nan=False)
    with sqlite3.connect(journal) as db:
        db.execute('CREATE TABLE IF NOT EXISTS forecasts(day TEXT PRIMARY KEY,payload TEXT NOT NULL,sha TEXT NOT NULL)')
        db.execute('INSERT INTO forecasts VALUES(?,?,?)',(ts.date().isoformat(),raw,hashlib.sha256(raw.encode()).hexdigest()))
    return dict(count=len(forecasts),status='recorded_before_outcome',verified_fills=0)
    
def score(journal,source,signal_day,next_session,now=None):
    now=now or datetime.now(ZONE)
    raw,ts,rev=tape(source);dt=instant(ts)
    if dt.date().isoformat()!=next_session or dt.hour<14 or not 0<=(now-dt).total_seconds()<=900:
        raise ValueError('Require fresh later completed session')
    with sqlite3.connect(Path(journal).resolve(strict=True).as_uri()+'?mode=ro',uri=True) as db:
        rec=db.execute('SELECT payload,sha FROM forecasts WHERE day=?',(signal_day,)).fetchone()
    if not rec or hashlib.sha256(rec[0].encode()).hexdigest()!=rec[1]:raise ValueError('Missing or corrupted forecast')
    f=json.loads(rec[0]);frozen=instant(f['captured'])
    if not instant(f['as_of']).date()==frozen.date() or not frozen.date()<dt.date() or (dt.date()-frozen.date()).days>4:
        raise ValueError('Incorrect forecast chronology')
    # Caller must independently establish next trading session. A missed session is not a one-day label.
    rows,quotes=read_tape(raw,ts,{k:v['symbol'] for k,v in f['forecasts'].items()})
    results=[]
    for code,r in rows.items():
        try:
            a=[float(r[t]) for t in (9,11,10,6,4,8,13)]
            if quotes[code]['status'] in ('future','older_day') or not good(a) or a[1]<=a[2] or abs(a[5]-f['forecasts'][code]['close'])>1e-8:continue
            y=a[4]/a[0]*(1-.0075)/(1+.0075)-1
            results.append((f['forecasts'][code]['p']-float(y>0))**2)
        except (ValueError,TypeError,KeyError):continue
    return dict(scored=len(results),unscored=len(rows)-len(results),brier=sum(results)/len(results) if results else None,verified_fills=0,limitation='Caller-confirmed next trading session, local journal only, not verified execution')
    
if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='mode',required=True)
    a=sub.add_parser('freeze');a.add_argument('report');a.add_argument('journal')
    a=sub.add_parser('score');a.add_argument('journal');a.add_argument('source');a.add_argument('signal_day');a.add_argument('next_session')
    a=p.parse_args()
    print(json.dumps(freeze(a.report,a.journal) if a.mode=='freeze' else score(a.journal,a.source,a.signal_day,a.next_session),ensure_ascii=False,allow_nan=False))
