"""Archive reconciliation, dated Codal evidence and quote-limited paper observations."""
from __future__ import annotations
import argparse
import csv
from collections import Counter,defaultdict
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from datetime import date,datetime,timedelta,timezone
import hashlib
import json
import gzip
import lzma
import math
from pathlib import Path
import re
from urllib.parse import urlparse
from zipfile import ZipFile

import numpy as np
from market_panel import clean,read_db
from live_data import normalize

REV='ad17aa69af3cc2abddda27c4c3fc9cc678b8d97b'
SOURCE='https://github.com/alitamizi/tse-data/tree/'+REV
START='2026-12-15'
END='2026-12-28'
ZONE=timezone(timedelta(hours=3,minutes=30))


def csv_rows(z,path):
    prefix=z.namelist()[0].split('/')[0]+'/'
    info=z.getinfo(prefix+path)
    if info.file_size>25_000_000:
        raise ValueError('Oversize source member')
    opener=gzip.open if path.endswith('.gz') else lzma.open
    with z.open(info) as raw, opener(raw,'rt',encoding='utf-8-sig',newline='') as f:
        for i,row in enumerate(csv.reader(f)):
            if i>1200000:
                raise ValueError('Too many observations')
            yield row


def clock(s):
    h,m,sec=map(int,s.split(':'))
    if h not in range(24) or m not in range(60) or sec not in range(60):
        raise ValueError('Clock')
    return h*3600+m*60+sec


def book(record,hi,lo):
    """First sample from 09:05 to 09:10 local. One decision per instrument per day."""
    try:
        t=clock(record[0])
        age=t-clock(record[3])
        bid,bq,_,ask,aq,_=map(int,record[21:27])
        val=int(record[11])
        if hi<=lo or lo<=0:
            raise ValueError('Price band missing')
    except (TypeError,IndexError,ValueError):
        return dict(status='bad_quote')
    status='two_sided'
    if val<=0 or age<0 or age>300:
        status='stale'
    elif bid==hi and bq>0 and (ask==0 or aq==0):
        status='buy_queue'
    elif ask==lo and aq>0 and (bid==0 or bq==0):
        status='sell_queue'
    elif not (lo<=bid<ask<=hi and bq>0 and aq>0):
        status='no_two_sided_book'
    return dict(status=status,time=record[0],last_trade=record[3],bid=bid,bid_volume=bq,
                ask=ask,ask_volume=aq,lower=lo,upper=hi,observed_volume=val)


def day_data(args):
    path,day,codes=args
    flows={}
    bars,quotes,bands,seen,first={}, {}, {}, set(),set()
    with ZipFile(path) as z:
        try:
            for row in csv_rows(z,'archive/'+day+'_static.csv.xz'):
                if row[1] in codes:
                    try:
                        bands[row[1]]=int(row[15]),int(row[16])
                    except ValueError:
                        pass
        except KeyError:
            pass
        rows=csv_rows(z,'archive/'+day+'.csv.xz')
        header=next(rows)
        if header[2]!='insCode' or header[21]!='تقاضا1 قیمت' or header[24]!='عرضه1 قیمت':
            raise ValueError('Unexpected order book schema '+day)
        for row in rows:
            code=row[2]
            if code not in codes:
                continue
            seen.add(code)
            t=row[0]
            if '09:05:00'<=t<='09:10:00' and code not in first:
                first.add(code)
                quotes[code]=book(row,*bands.get(code,(0,0)))
            if t>='12:30:00' and (code not in bars or bars[code][0]<t):
                try:
                    bar=[float(row[i]) for i in (7,9,8,5,4,6,11)]
                except (IndexError,ValueError):
                    continue
                bars[code]=(t,bar)
                flows[code]=[row[k] for k in (13,17,14,18)]
    return day,dict(flows=flows,quotes=quotes,bars=bars,seen=sorted(seen),static=sorted(bands))


def process(path,ids,start,workers=3):
    with ZipFile(path) as z:
        days=sorted(s.split('/')[-1][:10] for s in z.namelist()
                    if re.fullmatch(r'[^/]+/archive/2026-\d\d-\d\d.csv.xz',s)
                    and start<=s.split('/')[-1][:10]<=END)
    with ProcessPoolExecutor(max_workers=workers) as pool:
        return dict(pool.map(day_data,[(path,d,set(ids)) for d in days]))


def good(row):
    return bool(clean(np.array([row],dtype=float))[0])


def extend(p,path,sessions,history_source=None):
    """Never turn the last known quote for a halted ID into a new close."""
    newest={}
    hist=defaultdict(dict)
    with ZipFile(path) as z:
        if z.comment.decode()!=REV:
            raise ValueError('Wrong archive revision')
        prefix=z.namelist()[0].split('/')[0]+'/'
        meta=json.loads(z.read(prefix+'data/meta.json'))
        if meta['fetched_at_tehran'][:10]!=END:
            raise ValueError('Wrong snapshot date')
        for r in csv.reader(z.read(prefix+'data/latest.csv').decode('utf-8-sig').splitlines()):
            if r[0] in p.ids:
                if r[0] in newest:
                    raise ValueError('Duplicate id in latest snapshot')
                newest[r[0]]=(r[3][:10],[float(r[k]) for k in (9,11,10,6,4,8,13)])
        if set(newest)!=set(p.ids):
            raise ValueError('Incomplete identity coverage')
    with ZipFile(history_source or path) as z:
        for code in p.ids:
            try:
                for r in csv_rows(z,'history_raw/'+code+'.csv.xz'):
                    if '2026-11-01'<=r[0]<=END:
                        if r[0] in hist[code]:
                            raise ValueError('Duplicate date')
                        hist[code][r[0]]=list(map(float,r[1:8]))
            except KeyError:
                continue
    days=sorted(d for d in sessions if START<d<=END)
    if p.days[-1]!=START or days[-1]!=END:
        raise ValueError('Unexpected handoff date')
    extra=np.full((len(days),len(p.ids),7),np.nan)
    lookup={d:i for i,d in enumerate(p.days)}
    checks=Counter()
    details={}
    for j,code in enumerate(p.ids):
        last,bar=newest[code]
        matches=0
        for d,row in hist[code].items():
            if d not in lookup:
                continue
            old=p.bars[lookup[d],j]
            if not np.isfinite(old[0]):
                continue
            equal=np.array_equal(row,old)
            checks['exact_7_fields' if equal else 'conflicting_overlap']+=1
            matches+=int(equal)
        if not matches:
            # New listings can lack a history file. Require overlapping closing snapshots.
            for d in sorted(sessions):
                if d<=START and d in lookup and code in sessions[d]['bars']:
                    old=p.bars[lookup[d],j]
                    if np.array_equal(old[:6],sessions[d]['bars'][code][1][:6]):
                        matches+=1
                        checks['intraday_overlap_6_fields']+=1
        if not matches:
            raise ValueError('Unverified identity continuity '+code)
        for i,d in enumerate(days):
            obs=sessions[d]['bars'].get(code)
            raw=hist[code].get(d)
            if d>last:
                continue
            if d==last and good(bar):
                sample=bar
                checks['latest_dated_bar']+=1
            elif raw is not None and good(raw):
                sample=raw
                checks['history_bar']+=1
            elif obs and good(obs[1]):
                sample=obs[1]
                checks['post_close_snapshot']+=1
            else:
                continue
            if obs and raw and raw[:6]!=obs[1][:6]:
                checks['conflicting_intraday_prices']+=1
            extra[i,j]=sample
        count=int(np.isfinite(extra[:,j,0]).sum())
        details[code]=dict(latest_timestamp_day=last,new_bars=count,overlaps=matches)
    fresh=int(np.isfinite(extra[:,:,0]).sum())
    stats=dict(p.stats)
    stats['archive_valid_rows']=stats['valid_rows_in_window']
    stats['archive_rows_in_scope']=stats.pop('rows_in_scope')
    stats.update(archive_end=START,actual_last_day=days[-1],sessions=len(p.days)+len(days),
                 valid_rows_in_window=p.stats['valid_rows_in_window']+fresh,
                 supplement=dict(source=SOURCE,as_of=meta['fetched_at_tehran'],
                  snapshot_ids=len(newest),fresh_rows=fresh,sessions=days,
                  last_day_traded=int(np.isfinite(extra[-1,:,0]).sum()),
                  new_price_ids=int(np.isfinite(extra[:,:,0]).any(axis=0).sum()),
                  overlap_and_selection=dict(checks)))
    return replace(p,days=np.r_[p.days,np.asarray(days)],bars=np.concatenate([p.bars,extra]),stats=stats),details


def notices(path):
    result=defaultdict(list)
    seen=set()
    with ZipFile(path) as z:
        for name in sorted(z.namelist()):
            if not name.endswith(('_codal.csv.xz','_codal.csv.gz')):
                continue
            for r in csv_rows(z,name.split('/',1)[1]):
                if not r[0].startswith('codal-') or r[0] in seen:
                    continue
                title=normalize(r[6])
                kind=None
                if 'افزایش سرمایه' in title or ('تصمیمات' in title and 'فوق العاده' in title and 'عادی' not in title):
                    kind='capital'
                elif 'زمانبندی پرداخت سود' in title or 'پرداخت سود' in title or ('تصمیمات' in title and 'مجمع عمومی عادی' in title):
                    kind='dividend'
                if not kind or 'افزایش سرمایه صندوق' in title or 'پیشنهاد' in title or 'اظهارنظر' in title or 'دعوت' in title:
                    continue
                url=urlparse(r[8])
                if url.hostname not in ('www.codal.ir','codal.ir') or url.scheme!='https':
                    continue
                timestamp=datetime.fromisoformat(r[1])
                if timestamp.tzinfo is None:
                    continue
                seen.add(r[0])
                result[normalize(r[3])].append(dict(kind=kind,published=timestamp.astimezone(ZONE).isoformat(),
                                                    tracing=r[7],url=r[8],title=title))
    return result


def verify_terms(raw,adjusted,record,notice,on):
    """Require dated original-document terms. A headline alone never changes a position."""
    if record.get('tracing')!=notice['tracing'] or record.get('url')!=notice['url']:
        return False
    if record.get('effective')!=on or record.get('kind')!=notice['kind']:
        return False
    if notice['published'][:10]>=on or record.get('unit')!='IRR' or not record.get('document_sha256'):
        return False
    cash,free,paid,subscription=[float(record[k]) for k in ('dividend','bonus_ratio','cash_ratio','subscription')]
    if not all(math.isfinite(x) and x>=0 for x in (cash,free,paid,subscription)):
        return False
    if cash>=raw or (paid and not subscription) or (not paid and subscription):
        return False
    if notice['kind']=='dividend' and (cash<=0 or paid+free!=0):
        return False
    if notice['kind']=='capital' and (paid+free<=0 or cash!=0):
        return False
    expected=(raw-cash+paid*subscription)/(1+free+paid)
    return abs(expected-adjusted)<=1.


def reconcile(z,records,facts=None):
    """Only prior publications by unambiguous symbol. Links are review leads, never fabricated DPS."""
    out=[]
    checked=np.zeros_like(z.trade)
    by_code=defaultdict(list)
    for item in facts or []:
        by_code[item['ins_code']].append(item)
    names=Counter(map(normalize,z.p.names))
    for i,j in np.argwhere((np.abs(z.factor-1)>1e-8)&(z.p.days[:,None]>='2023')):
        day=str(z.p.days[i])
        code=z.p.ids[j]
        symbol=normalize(z.p.names[j])
        k=int(np.flatnonzero(z.trade[:i,j])[-1])
        raw=z.p.bars[k,j,3]
        adj=z.p.bars[i,j,5]
        matches=[]
        if names[symbol]==1:
            floor=max(str(z.p.days[k]),str(date.fromisoformat(day)-timedelta(days=90)))
            matches=[x for x in records.get(symbol,[]) if floor<=x['published'][:10]<day]
        if matches:
            candidates=[(x,r) for x in matches for r in by_code[code]
                        if verify_terms(raw,adj,r,x,day)]
            checked[i,j]=len(candidates)==1 and len(matches)==1
        out.append(dict(ins_code=code,date=day,archive_pair=bool(z.matched[i,j]),
                        candidates=[x['tracing'] for x in matches],amount_checked=bool(checked[i,j])))
    return out,checked


def load_terms(directory):
    """Map local, reviewed Codal HTML tables to IRR/share terms. No downloading or scripts."""
    from fundamentals import Tables,norm,amount
    base=Path(directory).resolve(strict=True)
    results=[]
    for mapping in sorted(base.glob('*.json')):
        if mapping.is_symlink():
            raise ValueError('Unexpected symlink')
        item=json.loads(mapping.read_text(encoding='utf-8'))
        src=urlparse(item['url'])
        if src.scheme!='https' or src.hostname not in ('codal.ir','www.codal.ir') or src.username:
            raise ValueError('Codal origin required')
        doc=mapping.with_suffix('.html')
        if doc.is_symlink() or doc.stat().st_size>12_000_000:
            raise ValueError('Invalid original document')
        raw=doc.read_bytes()
        if hashlib.sha256(raw).hexdigest()!=item['document_sha256']:
            raise ValueError('Original document mismatch')
        parsed=Tables()
        parsed.feed(raw.decode('utf-8-sig'))
        table=parsed.tables[item['table']]
        if table['ambiguous'] or item['unit']!='IRR':
            raise ValueError('Ambiguous units or complex source layout')
        left,right=item['label_column'],item['value_column']
        if min(left,right)<0 or left==right:
            raise ValueError('Invalid mapping')
        def value(field):
            selected=[row[right] for row in table['rows'] if len(row)>max(left,right)
                      and norm(row[left])==norm(item['labels'][field])]
            if len(selected)!=1:
                raise ValueError('Ambiguous corporate action')
            return amount(selected[0])
        item.update(dividend=0.,bonus_ratio=0.,cash_ratio=0.,subscription=0.)
        if item['kind']=='dividend':
            item['dividend']=value('dividend')
        elif item['kind']=='capital':
            item['bonus_ratio']=value('bonus_percent')/100.
            item['cash_ratio']=value('cash_percent')/100.
            if item['cash_ratio']:
                item['subscription']=value('subscription')
        else:
            raise ValueError('Unknown action')
        results.append(item)
    return results


def public_checks(z,links):
    """External transcriptions are diagnostic only. Never used for strategy selection or NAV."""
    checks=[]
    examples=[('71068313834275501','1658244',2625,0.),('26025177574491991','1659567',160,0.),
              ('49054891736433700','1656177',0,24/56)]
    for code,tracing,dps,ratio in examples:
        for event in links:
            if code!=event['ins_code'] or tracing not in event['candidates']:
                continue
            j=z.p.ids.index(code)
            i=int(np.flatnonzero(z.p.days==event['date'])[0])
            prior=int(np.flatnonzero(z.trade[:i,j])[-1])
            expected=(z.p.bars[prior,j,3]-dps)/(1.+ratio)
            observed=z.p.bars[i,j,5]
            checks.append(dict(ins_code=code,tracing=tracing,date=event['date'],
                cash_irr=dps,bonus_ratio=ratio,absolute_difference_irr=round(float(abs(observed-expected)),4),
                status='secondary_source_only',applied_to_nav=False))
    return checks
