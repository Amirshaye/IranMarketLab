"""Capped book replay. Unknown priority, timestamps or later liquidity veto execution."""
from __future__ import annotations
from collections import defaultdict,Counter
from concurrent.futures import ProcessPoolExecutor
from zipfile import ZipFile
from contextlib import ExitStack
import csv,gzip,math,re
from evidence import clock,csv_rows,book,END
from monitor070 import tape,read_tape,instant


def depth(row,hi,lo):
    q=book(row,hi,lo)
    if q['status']!='two_sided':
        return q
    q['last']=int(row[4])
    for side,start in [('bid',21),('ask',24)]:
        levels=[]
        for i in range(start,min(len(row)-1,start+30),6):
            px,qty=int(row[i]),int(row[i+1])
            if px==0 or qty==0:
                break
            if not (0<lo<=px<=hi and qty>0) or (levels and
                  (px-levels[-1][0])*(1 if side=='ask' else -1)<=0):
                return {'status':'bad_depth'}
            levels.append([px,qty])
        q[side+'_levels']=levels
    return q


def _executable(before,after,side):
    if side not in ('buy','sell') or before.get('status')!='two_sided' or after.get('status')!='two_sided':
        return None
    sign=1 if side=='buy' else -1
    field='ask' if sign==1 else 'bid'
    dt=clock(after['time'])-clock(before['time'])
    delta=after['observed_volume']-before['observed_volume']
    if not (30<=dt<=600 and delta>0 and before['time']<after['last_trade']<=after['time']
            and before['lower']<=after['last']<=before['upper']):
        return None
    limit=before[field]
    # Limit known at first observation. Require follow-through on the correct side.
    if sign*(after['last']-limit)>0 or sign*(after[field]-limit)>0:
        return None
    old=before[field+'_volume']
    new=sum(n for p,n in after[field+'_levels'] if sign*(p-limit)<=0)
    size=int(min(.05*old,.05*new,.001*delta,.001*before['observed_volume']))
    return (limit,size) if size>0 else None


def executable(before,after,side):
    # A malformed book or timestamp never becomes a fill, including direct callers.
    try:
        if side not in ('buy','sell') or before.get('status')!='two_sided' or after.get('status')!='two_sided':
            return None
        field='ask' if side=='buy' else 'bid'
        for q in (before,after):
            if not isinstance(q['time'],str) or not re.fullmatch(r'(?:[01][0-9]|2[0-3]):[0-5][0-9]:[0-5][0-9]',q['time']):
                return None
            if not all(type(q[k]) in (int,float) and math.isfinite(q[k]) and q[k]>0 for k in ('bid','ask','observed_volume')) or q['bid']>=q['ask']:
                return None
        if not re.fullmatch(r'(?:[01][0-9]|2[0-3]):[0-5][0-9]:[0-5][0-9]',after['last_trade']):
            return None
        if not all(type(v) in (int,float) and math.isfinite(v) and v>0 for v in (before['lower'],before['upper'],before[field+'_volume'],after['last'])):
            return None
        if not before['lower']<=before['bid']<before['ask']<=before['upper']:
            return None
        levels=after[field+'_levels']
        if not levels or any(not (type(p) in (int,float) and type(n) in (int,float) and math.isfinite(p) and math.isfinite(n) and p>0 and n>0) for p,n in levels):
            return None
        return _executable(before,after,side)
    except (TypeError,ValueError,KeyError,AttributeError,OverflowError):
        return None

def morning_rows(source,limit=36_000_000):
    """Bound decoded bytes of the chronological morning slice, not the whole day."""
    def lines():
        remaining=limit
        while True:
            raw=source.readline(remaining+1)
            if not raw:return
            remaining-=len(raw)
            if remaining<0:raise ValueError('Oversize morning tape')
            yield raw.decode('utf-8-sig')
    rows=csv.reader(lines())
    header=next(rows,None)
    if not header:raise ValueError('Missing depth header')
    yield header
    last=-1
    for r in rows:
        t=clock(r[0])
        if t<last:raise ValueError('Non-chronological live tape')
        if t>9*3600+30*60:return
        last=t
        yield r

def capture_day(args):
    path,day,codes,live_bands=args
    bands=dict(live_bands)
    eps={}
    shares={}
    first={}
    completed=set()
    result={}
    stats=Counter()
    with ZipFile(path) as z, ExitStack() as stack:
        if not live_bands:
            try:
                for r in csv_rows(z,'archive/'+day+'_static.csv.xz'):
                    if r[1] not in codes:
                        continue
                    try:
                        bands[r[1]]=int(r[15]),int(r[16])
                        v=float(r[11])
                        if math.isfinite(v):
                            eps[r[1]]=v
                        if r[7] and float(r[7])>0:
                            shares[r[1]]=float(r[7])
                    except (IndexError,ValueError):
                        pass
            except KeyError:
                pass
        if live_bands:
            member=z.namelist()[0].split('/')[0]+'/archive/'+day+'.csv.gz'
            compressed=stack.enter_context(z.open(member))
            inp=stack.enter_context(gzip.open(compressed,'rb'))
            rows=morning_rows(inp)
        else:
            rows=csv_rows(z,'archive/'+day+'.csv.xz')
        header=next(rows)
        if header[2]!='insCode' or header[21]!='تقاضا1 قیمت' or header[24]!='عرضه1 قیمت':
            raise ValueError('Unknown depth format')
        for r in rows:
            t=r[0]
            if t<'09:05:00' or t>'09:30:00':
                continue
            j=r[2]
            if j in completed or j not in codes:
                continue
            try:
                obs=depth(r,*bands.get(j,(0,0)))
            except (ValueError,IndexError):
                obs={'status':'bad_depth'}
            if j not in first:
                if t>'09:20:00':
                    continue
                first[j]=obs
                stats['first_'+obs['status']]+=1
                result[j]=dict(status=obs['status'] if obs['status']!='two_sided' else 'no_followthrough')
                if obs['status']!='two_sided':
                    completed.add(j)
                continue
            anchor=first[j]
            if clock(t)-clock(anchor['time'])<30:
                continue
            completed.add(j)
            stats['second_observed']+=1
            for side in ('buy','sell'):
                fill=executable(anchor,obs,side)
                if fill:
                    stats[side+'_possible']+=1
                    result[j][side]=fill
    stats['missing']=len(codes)-len(first)
    return day,dict(quotes=result,stats=dict(stats),eps=eps,shares=shares)


def extract(path,p,workers=3):
    raw,ts,_=tape(path)
    live=instant(ts).date().isoformat()
    records,_=read_tape(raw,ts,dict(zip(p.ids,p.names)))
    bands={k:(int(float(r[15])),int(float(r[16]))) for k,r in records.items() if r[15] and r[16]}
    with ZipFile(path) as z:
        days=sorted(n.split('/')[-1][:10] for n in z.namelist()
                    if re.fullmatch(r'[^/]+/archive/2026-\d\d-\d\d.csv.xz',n)
                    and '2026-10-03'<=n.split('/')[-1][:10]<=END)
    items=[(path,d,set(p.ids),{}) for d in days]+[(path,live,set(p.ids),bands)]
    with ProcessPoolExecutor(max_workers=workers) as pool:
        return dict(pool.map(capture_day,items))
