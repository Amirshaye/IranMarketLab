"""Append a completed trading day once. Never forward-fill the previous trade as an observation."""
from collections import Counter
from dataclasses import replace
import hashlib
import numpy as np
from datetime import date
from monitor070 import read_tape,tape,instant
from data070 import retail
from evidence import good
from market_panel import clean
from zipfile import ZipFile
from adaptive070 import queue_model


def append_close(p,rates,books,details,path,*,expected_day='2026-12-29',previous_day='2026-12-28'):
    raw,ts,revision=tape(path)
    dt=instant(ts)
    day=dt.date().isoformat()
    if dt.hour<14 or day!=expected_day or str(p.days[-1])!=previous_day or day<=previous_day:
        raise ValueError('Expected an explicitly verified completed session and previous panel date')
    rows,quotes=read_tape(raw,ts,dict(zip(p.ids,p.names)))
    bar=np.full((1,len(rows),7),np.nan)
    flow=np.full((1,len(rows),2),np.nan,dtype=np.float32)
    counts=Counter()
    for j,k in enumerate(p.ids):
        row=rows[k]
        current=quotes[k]['status']
        if current in ('future','older_day'):
            state=current
        else:
            try:
                stamp=instant(row[3])
                a=[float(row[t]) for t in (9,11,10,6,4,8,13)]
                if stamp.date()!=dt.date() or stamp>dt or stamp.hour<8 or not good(a):
                    raise ValueError('invalid last trade')
            except (ValueError,IndexError):
                state='invalid_trade'
            else:
                state='priced'
                bar[0,j]=a
                try:
                    flow[0,j]=retail(row[41],row[47],row[42],row[48],row[13])
                except (ValueError,ZeroDivisionError):
                    pass
        counts[state]+=1
        details[k]['refresh_state']=state
        details[k]['observed_last_trade']=row[3]
        if state=='priced':
            details[k]['new_bars']+=1
            details[k]['latest_timestamp_day']=day
    if counts['priced']<400:
        raise ValueError('Incomplete trading session')
    data=dict(p.stats)
    data.update(actual_last_day=day,sessions=len(p.days)+1,
        valid_rows_in_window=data['valid_rows_in_window']+counts['priced'],
        final_snapshot=dict(as_of=ts,revision=revision,sha256_csv=hashlib.sha256(raw).hexdigest(),
            counts=dict(counts),ids=len(rows),retail_rows=int(np.isfinite(flow[0,:,0]).sum())))
    return replace(p,days=np.r_[p.days,[day]],bars=np.concatenate((p.bars,bar)),stats=data),np.concatenate((rates,flow))


def opening(path,p,books):
    """0.7 compatibility. Same fixed 09:05–09:10 rule, no late fallback."""
    from evidence import book
    import csv,gzip,io
    raw,ts,_=tape(path)
    src,_=read_tape(raw,ts,dict(zip(p.ids,p.names)))
    day=ts[:10]
    quotes={}
    with ZipFile(path) as z:
        member=z.namelist()[0].split('/')[0]+'/archive/'+day+'.csv.gz'
        with gzip.open(z.open(member),'rt',encoding='utf-8-sig',newline='') as f:
            reader=csv.reader(f)
            head=next(reader)
            if head[2]!='insCode' or head[21]!='تقاضا1 قیمت' or head[24]!='عرضه1 قیمت':
                raise ValueError('Unexpected book schema')
            for r in reader:
                if r[0]>'09:10:00':
                    break
                k=r[2]
                if k in src and k not in quotes and r[0]>='09:05:00':
                    quotes[k]=book(r,int(float(src[k][15] or 0)),int(float(src[k][16] or 0)))
    books[day]={'quotes':quotes}


def official_screen(p,depth,path):
    from monitor070 import num,flow_row
    raw,ts,_=tape(path)
    rows,_=read_tape(raw,ts,dict(zip(p.ids,p.names)))
    day=ts[:10]
    depth[day]['eps']={code:num(row[17]) for code,row in rows.items() if num(row[17]) is not None}
    screen=[]
    for j,k in enumerate(p.ids):
        row=rows[k]
        active=bool(np.isfinite(p.bars[-1,j,0]))
        screen.append(dict(eps=num(row[17]),pe=num(row[18]) if active else None,
                 last=num(row[4]) if active else None,official_close=num(row[6]) if active else None,
                 retail=flow_row(row) if active else None,first_book=depth[day]['quotes'].get(k,{}).get('status','missing')))
    return screen
