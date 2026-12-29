"""Local, timestamped paper journal. No HTTP, orders, accounts or broker simulation claims."""
from __future__ import annotations
import argparse
from contextlib import closing
from dataclasses import replace
from datetime import datetime
import hashlib
import json
from pathlib import Path
import sqlite3
import numpy as np
from adaptive070 import queue_model,prepare_variant
from data070 import build,retail
from ensemble070 import features,walk
from evidence import ZONE,good
from monitor070 import instant,tape,read_tape
from review070 import load_report
from universe_research import simulate,compact,prepare,STATUS


def canon(obj):
    return json.dumps(obj,allow_nan=False,sort_keys=True,ensure_ascii=False,separators=(',',':'))


def digest(data):
    return hashlib.sha256(data).hexdigest()


def verify(db):
    last=''
    rows=[]
    for day,mode,payload,prev,sha in db.execute('SELECT day,mode,payload,prev,sha FROM snapshots ORDER BY rowid'):
        item=json.loads(payload)
        if (last!=prev or sha!=digest((prev+payload).encode()) or item['mode']!=mode
                or item['as_of'][:10]!=day or (rows and item['as_of']<=rows[-1]['as_of'])):
            raise ValueError('Broken journal chronology or digest')
        rows.append(item)
        last=sha
    return rows,last


def capture(dbfile,report,raw,as_of,mode,*,now=None):
    clock=now or datetime.now(ZONE)
    stamp=instant(as_of)
    if stamp.date()!=clock.date() or not 0<=(clock-stamp).total_seconds()<=900:
        raise ValueError('Require a current local snapshot, never backdate')
    local=stamp.strftime('%H:%M:%S')
    if mode=='open':
        if not '09:05:00'<=local<='09:10:00' or (clock-stamp).total_seconds()>120:
            raise ValueError('Outside observation window')
    elif mode=='close':
        if local<'12:40:00':
            raise ValueError('No partial sessions')
    elif mode!='observe':
        raise ValueError('Unknown mode')
    source,quotes=read_tape(raw,as_of,{r['ins_code']:r['symbol'] for r in report['per_security']})
    data={}
    day=stamp.date().isoformat()
    for code,r in source.items():
        if quotes[code]['status'] in ('future','older_day','bad_quote'):
            continue
        if mode=='open':
            data[code]=quotes[code]
        elif mode=='close':
            bar=[float(r[k]) for k in (9,11,10,6,4,8,13)]
            if not good(bar):
                continue
            try:
                net,power=retail(r[41],r[47],r[42],r[48],bar[-1])
                flow=[net,power if np.isfinite(power) else None]
            except ValueError:
                flow=[None,None]
            data[code]=[bar,flow]
        else:
            data[code]=quotes[code]['status']
    if not data or day<=report['data']['actual_last_day']:
        raise ValueError('No current post-study evidence')
    if mode=='close' and len(data)<len(source)*.5:
        raise ValueError('Insufficient cross-sectional data for close')
    event=dict(as_of=stamp.isoformat(),captured=clock.isoformat(),mode=mode,sha256=digest(raw),
        policy=digest(canon([report['version'],report['policy'],report['selected']]).encode()),
        evidence=data,decision='ABSTAIN',status=STATUS,verified_fills=0)
    payload=canon(event)
    with closing(sqlite3.connect(dbfile)) as db,db:
        db.execute('BEGIN IMMEDIATE')
        db.execute('CREATE TABLE IF NOT EXISTS snapshots(day TEXT,mode TEXT,payload TEXT,prev TEXT,sha TEXT,PRIMARY KEY(day,mode))')
        rows,last=verify(db)
        if rows and (rows[-1]['as_of']>=event['as_of'] or rows[-1]['policy']!=event['policy']):
            raise ValueError('Chronology or strategy mismatch')
        sha=digest((last+payload).encode())
        db.execute('INSERT INTO snapshots VALUES(?,?,?,?,?)',(day,mode,payload,last,sha))
    return dict(as_of=event['as_of'],mode=mode,accepted_ids=len(data),decision='ABSTAIN',sha=sha)


def extend_panel(p,rates,books,events):
    lookup={code:i for i,code in enumerate(p.ids)}
    dates=[]
    bars=[]
    flows=[]
    for event in events:
        day=event['as_of'][:10]
        if day<=p.days[-1]:
            raise ValueError('Cannot overwrite study days')
        if event['mode']=='open':
            books[day]=dict(quotes=event['evidence'])
        if event['mode']!='close':
            continue
        block=np.full((len(lookup),7),np.nan)
        flow=np.full((len(lookup),2),np.nan,dtype=np.float32)
        for code,(values,r) in event['evidence'].items():
            block[lookup[code]]=values
            flow[lookup[code]]=r
        bars.append(block)
        flows.append(flow)
        dates.append(day)
    if not dates:
        raise ValueError('No completed future session. Observations alone do not qualify.')
    return (replace(p,days=np.concatenate((p.days,dates)),bars=np.concatenate((p.bars,bars))),
            np.concatenate((rates,flows)),books,dates)


def shadow(report,events,inputs):
    """Fixed 2026 model with expanding observed history. Unobserved quote windows cannot fill."""
    from run070 import PINNED
    if report['selected']!=PINNED:
        raise ValueError('Study inputs changed')
    expected=digest(canon([report['version'],report['policy'],PINNED]).encode())
    if any(e['policy']!=expected for e in events):
        raise ValueError('Paper rule changed')
    p,rates,books,_=build(*inputs)
    p,rates,books,dates=extend_panel(p,rates,books,events)
    z=prepare(p)
    x=features(z,rates)
    prob,_=walk(z,x,years=(2026,),extend_last=True)
    q,_=queue_model(z,x,books)
    v,limits=prepare_variant(z,x,prob,q,**PINNED)
    def run(model,overlay=None):
        return simulate(model,'industry',240,dates[0],dates[-1],core=True,books=books,overlay=overlay,trace=True)
    a=run(z)
    b=run(v,limits)
    return dict(sessions=len(dates),recorded_open_windows=sum(d in books for d in dates),
                first=dates[0],last=dates[-1],legacy=compact(a),candidate=compact(b),
                hypothetical_orders=[[day,[[p.ids[j],budget,cap] for j,budget,cap in buys],
                  [p.ids[j] for j in sells]] for day,buys,sells in b['orders']],
                verified_closes=0,live_execution_enabled=False,status=STATUS,
                note='Diagnostic replay only. Missing calendar sessions and unconfirmed executions are not forward validation.')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('report',type=Path)
    parser.add_argument('journal',type=Path)
    sub=parser.add_subparsers(dest='mode',required=True)
    for k in ('open','close','observe'):
        a=sub.add_parser(k)
        a.add_argument('snapshot',type=Path,help='public archive ZIP or latest.csv with adjacent meta.json')
    sub.add_parser('status')
    a=sub.add_parser('shadow')
    a.add_argument('archives',nargs=3,metavar='ARCHIVE',type=Path)
    args=parser.parse_args()
    report=load_report(args.report)
    if args.mode in ('status','shadow'):
        with closing(sqlite3.connect(args.journal.resolve().as_uri()+'?mode=ro',uri=True)) as db:
            events,sha=verify(db)
        result=(shadow(report,events,args.archives) if args.mode=='shadow' else
                dict(events=len(events),last=sha,closed_days=sum(r['mode']=='close' for r in events),
                     verified_closes=0,status=STATUS))
    else:
        if args.snapshot.suffix=='.csv':
            meta=json.loads(args.snapshot.with_name('meta.json').read_bytes())
            if meta.get('clock_synced_with_server') is not True:
                raise ValueError('Unsynced source')
            raw,stamp=args.snapshot.read_bytes(),meta['fetched_at_tehran']
        else:
            raw,stamp,_=tape(args.snapshot)
        result=capture(args.journal,report,raw,stamp,args.mode)
    print(canon(result))


if __name__=='__main__':
    main()
