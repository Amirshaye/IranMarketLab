"""Offline, publication-aware Codal monthly activity and dated valuation evidence."""
from __future__ import annotations
from collections import Counter,defaultdict
from contextlib import closing
from datetime import date,datetime,timedelta
from pathlib import Path
import gzip,io,json,math,re,sqlite3
from urllib.parse import urlsplit
import numpy as np
import archive
from codal070 import analyse
from fundamentals import norm,amount

CODAL_SHA='5abf287facedeec16fb8314cbe48a53c7f00c1d3ac6c44614ec7190dc52295a1'
SOURCE='https://github.com/naser0931/codal-dashboard/tree/763c14f74dfb26d6b420a9d20788adb76c1ae37e'
# Explicit Nowruz dates of the supported source window. Fail on unknown years.
NEW_YEAR={1399:20,1400:21,1401:21,1402:21,1403:20,1404:21,1405:21,1406:21,1407:20}


def gregorian(s):
    parts=norm(s).split('/')
    if len(parts)!=3:
        raise ValueError('Invalid calendar')
    y,m,d=map(int,parts)
    if y not in NEW_YEAR or y+1 not in NEW_YEAR or not 1<=m<=12 or not 1<=d<=(31 if m<=6 else 30):
        raise ValueError('Unsupported date')
    day=date(y+621,3,NEW_YEAR[y])+timedelta(days=min(m-1,6)*31+max(m-7,0)*30+d-1)
    if day>=date(y+622,3,NEW_YEAR[y+1]):
        raise ValueError('Invalid final month')
    return day


def sales(table,end):
    """V4 manufacturing only. Compare same YTD period, in millions of IRR."""
    if not table or 'شرح' not in table[0]:
        raise ValueError('Unknown layout')
    prior=str(int(end[:4])-1)+end[4:]
    mapping={}
    group=''
    for k,v in table[0].items():
        if not k.startswith('nan'):
            group=norm(k)
        if norm(v)!='مبلغ فروش (میلیون ریال)':
            continue
        for period in (end,prior):
            if group=='از ابتدای سال مالی تا تاریخ '+period:
                if period in mapping:
                    raise ValueError('Duplicate period')
                mapping[period]=k
    totals=[r for r in table if norm(r.get('شرح'))=='جمع']
    if len(totals)!=1 or len(mapping)!=2:
        raise ValueError('Ambiguous totals')
    a,b=(amount(str(totals[0].get(mapping[t]))) for t in (end,prior))
    if a<0 or b<=0:
        raise ValueError('No comparable revenue')
    return a/b-1


def monthly(path,p):
    if archive.digest(path)!=CODAL_SHA:
        raise ValueError('Unrecognized monthly archive')
    symbols=Counter(map(norm,p.names))
    unique={norm(n):i for i,n in enumerate(p.names) if symbols[norm(n)]==1}
    obs=defaultdict(list)
    counts=Counter()
    with closing(sqlite3.connect(Path(path).resolve().as_uri()+'?mode=ro&immutable=1',uri=True)) as c:
        c.execute('pragma trusted_schema=off')
        counts['all_reports']=c.execute('select count(*) from reports').fetchone()[0]
        for sym,trace,published,end,url,blob in c.execute("""SELECT r.symbol,r.tracing_no,r.publish_date,
            r.period_end,r.url,t.data_blob FROM reports r JOIN report_tables t ON t.report_id=r.id
            WHERE t.table_name='تولید و فروش' ORDER BY r.publish_date, r.tracing_no"""):
            counts['manufacturing']+=1
            j=unique.get(norm(sym))
            if j is None or not published or not end or not str(url).startswith('/Reports/Decision.aspx?LetterSerial='):
                counts['identity_or_source_missing']+=1
                continue
            try:
                pd=gregorian(published.split()[0])
                ed=gregorian(end)
                if not 0<=(pd-ed).days<=100:
                    raise ValueError('Stale or future period')
                with gzip.GzipFile(fileobj=io.BytesIO(blob)) as f:
                    raw=f.read(2_000_001)
                if len(raw)>2_000_000:
                    raise ValueError('Oversize report')
                growth=sales(json.loads(raw),end)
            except (ValueError,IndexError,KeyError,TypeError,OverflowError,OSError):
                counts['unusable_comparison']+=1
                continue
            obs[j].append((pd.isoformat(),ed.isoformat(),int(trace),growth))
            counts['accepted']+=1
    counts['issuers']=len(obs)
    return obs,dict(counts)


def dated_values(p,rows,limit=75):
    """Use only reports published strictly before the signal date. Ignore late older revisions."""
    out=np.full(p.bars.shape[:2],np.nan,np.float32)
    days=p.days.astype('datetime64[D]')
    for j,items in rows.items():
        latest=''
        for published,period,trace,v in sorted(items):
            if period<latest:
                continue
            latest=period
            start=np.datetime64(published)
            mask=(days>start)&(days<=start+np.timedelta64(limit,'D'))
            out[days>start,j]=np.nan
            out[mask,j]=v
    return out


def read_statements(directory,p):
    """Each subdirectory holds separate original sheets for a single filing."""
    rows=defaultdict(list)
    if not directory:
        return rows
    base=Path(directory).resolve(strict=True)
    counts=Counter(map(norm,p.names))
    for group in sorted(base.iterdir()):
        if group.is_symlink() or not group.is_dir():
            raise ValueError('Each filing must have a separate directory')
        docs=sorted(group.glob('*.html'))
        if not docs or any(d.is_symlink() or d.stat().st_size>12000000 for d in docs):
            raise ValueError('Invalid filing files')
        f=analyse([d.read_bytes() for d in docs],'1406/12/29 23:59:59')
        symbol=norm(f['symbol'])
        if counts[symbol]!=1 or f['consolidated']:
            raise ValueError('Ambiguous issuer or scope')
        j=list(map(norm,p.names)).index(symbol)
        pd=gregorian(f['published'].split()[0]).isoformat()
        pe=gregorian(f['period_end']).isoformat()
        if pd>str(p.days[-1]):
            continue
        gain=f['comparable_growth'].get('net_income')
        if gain is not None and math.isfinite(gain):
            rows[j].append((pd,pe,f['tracing'],gain))
    return rows


def fundamentals(p,depth,path,filings=None):
    monthly_rows,stats=monthly(path,p)
    revenue=dated_values(p,monthly_rows)
    statements=read_statements(filings,p)
    earnings=dated_values(p,statements,130)
    eps=np.full(p.bars.shape[:2],np.nan,np.float32)
    where={k:i for i,k in enumerate(p.ids)}
    for i,d in enumerate(p.days):
        for k,v in depth.get(str(d),{}).get('eps',{}).items():
            eps[i,where[k]]=v
    # Same-close earnings yields, excluding issuer when comparing industry valuation.
    ey=eps/p.bars[:,:,3]
    relative=np.full_like(ey,np.nan)
    for s in sorted(set(p.sectors)-{'unknown',''}):
        js=np.flatnonzero(np.asarray(p.sectors)==s)
        values=np.clip(ey[:,js],-.3,.5)
        n=np.isfinite(values).sum(1,keepdims=True)-np.isfinite(values).astype(int)
        med=(np.nansum(values,axis=1,keepdims=True)-values)/np.maximum(n,1)
        relative[:,js]=np.where(n>=3,values-med,np.nan)
    # Compare trailing EPS only within a continuous recent reporting window.
    earlier=np.full_like(eps,np.nan)
    earlier[20:]=eps[:-20]
    eps_change=np.where(earlier>0,eps/np.maximum(earlier,1)-1,np.nan)
    eps_change[~np.isfinite(eps_change)]=np.nan
    quality=(np.nan_to_num(np.clip(revenue,-1,1))*.35+
             np.nan_to_num(np.clip(earnings,-1,1))*.30+
             np.nan_to_num(np.clip(5*relative,-1,1))*.25+
             np.nan_to_num(np.clip(eps_change,-1,1))*.10)
    weak=((eps<=0)&(revenue<0))|((eps_change<-.35)&(relative<0))|((earnings<-.4)&(revenue<-.2))
    stats.update(source=SOURCE,sha256=CODAL_SHA,statement_growth_ids=len(statements),
            eps_ids=int(np.isfinite(eps).any(0).sum()),eps_rows=int(np.isfinite(eps).sum()),
            available_revenue_rows=int(np.isfinite(revenue).sum()),negative_screen_rows=int(weak.sum()))
    def val(x):return float(x) if np.isfinite(x) else None
    audit=[]
    for j in range(len(p.ids)):
        rs=monthly_rows.get(j,[])
        hist=sorted(rs,key=lambda t:(t[1],t[0]))
        audit.append(dict(revenue_filings=len(rs),last_revenue_report=hist[-1] if rs else None,
             active_sales_growth=val(revenue[-1,j]),net_income_growth=val(earnings[-1,j]),
             relative_earnings_yield=val(relative[-1,j]),eps_change_20=val(eps_change[-1,j]),
             observed_eps=val(eps[-1,j]),weak=bool(weak[-1,j])))
    return quality.astype(np.float32),weak,stats,audit
