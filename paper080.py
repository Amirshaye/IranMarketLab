"""Post-session paper research using synchronized public ZIPs. No broker, orders or network."""
from __future__ import annotations
import argparse
from contextlib import closing
from dataclasses import asdict
from datetime import datetime
import json
import math
from pathlib import Path
import sqlite3
from zipfile import ZipFile
import archive
from data070 import retail
from depth080 import capture_day
from evidence import ZONE,good,day_data
from monitor070 import instant,tape,read_tape,num
from paper070 import canon,digest,extend_panel,verify
from review080 import load_report
from run070 import PINNED
from snapshot080 import opening
from strategy080 import variant,Settings
from universe_research import CORE,STATUS,simulate,compact

PROFILE=Settings(shift=.15,scale=.06,capacity=.25,throttle=.65)


def fingerprint(r):
    if (r['selection']['profile']!=asdict(PROFILE) or r['policy']!=CORE
            or r['data']['actual_last_day']!='2026-12-29'):
        raise ValueError('Unknown study configuration')
    return digest(canon([r['version'],CORE,PINNED,asdict(PROFILE),r['close_inputs'],
                         sorted((x['ins_code'],x['symbol']) for x in r['per_security'])]).encode())


def validate_time(ts,cutoff,now):
    dt=instant(ts)
    if (dt.date()!=now.date() or dt.date().isoformat()<=cutoff or dt.hour<14 or
            not 0<=(now-dt).total_seconds()<=900):
        raise ValueError('A current post-study close after 14:00 Tehran is required')
    return dt


def read_day(path,r,raw,ts):
    """Read an archived morning tape after the close. Missing books never imply a fill."""
    from types import SimpleNamespace
    dt=instant(ts)
    day=dt.date().isoformat()
    ids={x['ins_code']:x['symbol'] for x in r['per_security']}
    rows,quotes=read_tape(raw,ts,ids)
    valid={}
    bands={}
    eps={}
    for k,row in rows.items():
        if num(row[17]) is not None:
            eps[k]=num(row[17])
        hi,lo=num(row[15]),num(row[16])
        if hi and lo and hi>lo>0:
            bands[k]=int(hi),int(lo)
        if quotes[k]['status'] in ('future','older_day'):
            continue
        try:
            stamp=instant(row[3])
            bar=[float(row[t]) for t in (9,11,10,6,4,8,13)]
            if stamp.date()!=dt.date() or stamp>dt or stamp.hour<8 or not good(bar):
                continue
        except (ValueError,IndexError):
            continue
        try:
            f=retail(row[41],row[47],row[42],row[48],row[13])
            flow=[float(v) if math.isfinite(v) else None for v in f]
        except (ValueError,ZeroDivisionError):
            flow=[None,None]
        valid[k]=[bar,flow]
    if len(valid)<400:
        raise ValueError('Incomplete market close')
    first={day:{'quotes':{}}}
    second={'quotes':{},'stats':{'missing':len(ids)}}
    with ZipFile(path) as z:
        base=z.namelist()[0].split('/')[0]+'/archive/'+day+'.csv.'
        if base+'gz' in z.namelist() and bands:
            second=capture_day((path,day,set(ids),bands))[1]
            opening(path,SimpleNamespace(ids=list(ids),names=list(ids.values())),first)
        elif base+'xz' in z.namelist():
            second=capture_day((path,day,set(ids),{}))[1]
            first[day]=dict(quotes=day_data((path,day,set(ids)))[1]['quotes'])
    second['eps']=eps
    return valid,first[day],second


def record(path,r,journal):
    raw,ts,revision=tape(path)
    now=datetime.now(ZONE)
    dt=validate_time(ts,r['data']['actual_last_day'],now)
    policy=fingerprint(r)
    valid,first,second=read_day(path,r,raw,ts)
    item=dict(as_of=dt.isoformat(),captured=now.isoformat(),mode='close',revision=revision,
              sha256=archive.digest(path),policy=policy,evidence=valid,first=first,second=second,
              decision='ABSTAIN',verified_fills=0,status=STATUS)
    payload=canon(item)
    with closing(sqlite3.connect(journal)) as db,db:
        db.execute('BEGIN IMMEDIATE')
        db.execute('CREATE TABLE IF NOT EXISTS snapshots(day TEXT,mode TEXT,payload TEXT,prev TEXT,sha TEXT,PRIMARY KEY(day,mode))')
        rows,last=verify(db)
        if any(e['policy']!=policy or e['as_of'][:10]>=ts[:10] for e in rows):
            raise ValueError('Chronology or policy mismatch')
        sha=digest((last+payload).encode())
        db.execute('INSERT INTO snapshots VALUES(?,?,?,?,?)',(dt.date().isoformat(),'close',payload,last,sha))
    return dict(as_of=ts,priced=len(valid),stats=second['stats'],sha=sha,status=STATUS,decision='ABSTAIN')


def extend(p,rates,books,depth,events):
    for e in events:
        day=e['as_of'][:10]
        books[day]=e['first']
        depth[day]=e['second']
    return extend_panel(p,rates,books,events)[:2]


def shadow(r,events,inputs,filings):
    from run080 import collect
    policy=fingerprint(r)
    if not events or any(e['policy']!=policy or e['mode']!='close' or e['verified_fills'] for e in events):
        raise ValueError('No matching paper history')
    data=collect(*inputs,filings=filings,extend=lambda p,f,b,d:extend(p,f,b,d,events))
    base,legacy=data['base'],data['legacy']
    future={e['as_of'][:10]:e['second'] for e in events}
    current,ctrl=variant(base,legacy,data['x'],data['ctx'],PROFILE)
    def replay(m,l):
        return compact(simulate(m,'industry',240,min(future),max(future),core=True,
                                books=future,overlay=l,basis='matched'))
    return dict(sessions=len(events),v070=replay(base,legacy),v080=replay(current,ctrl),
                status=STATUS,verified_closes=0,decision='ABSTAIN',live_execution_enabled=False,
                limitation='Post-close replay of recorded sessions only. Unrecorded days and unknown queue priority limit comparisons.')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('report',type=Path)
    parser.add_argument('journal',type=Path)
    s=parser.add_subparsers(dest='mode',required=True)
    s.add_parser('close').add_argument('source',type=Path)
    s.add_parser('status')
    replay=s.add_parser('shadow')
    replay.add_argument('inputs',metavar='SOURCE',type=Path,nargs=5)
    replay.add_argument('--filings',type=Path,required=True)
    a=parser.parse_args()
    r=load_report(a.report)
    if a.mode=='close':
        result=record(a.source,r,a.journal)
    else:
        with closing(archive.connect(a.journal)) as db:
            events,last=verify(db)
        policy=fingerprint(r)
        if any(e['policy']!=policy for e in events):
            raise ValueError('Policy differs from journal')
        result=shadow(r,events,a.inputs,a.filings) if a.mode=='shadow' else dict(
            recorded=len(events),digest=last,verified_closes=0,status=STATUS,decision='ABSTAIN')
    print(json.dumps(result,ensure_ascii=False,allow_nan=False))


if __name__=='__main__':
    main()
