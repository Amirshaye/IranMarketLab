"""Intraday observations and read-only specialist review, kept outside return attribution."""
from __future__ import annotations
import csv
from collections import Counter,defaultdict
from datetime import datetime,date,timedelta
import hashlib
import json
import math
from pathlib import Path
import re
from zipfile import ZipFile
import numpy as np
from adaptive070 import anomalies,thresholds
from data070 import retail
from evidence import ZONE,csv_rows
from live_data import normalize


def instant(s):
    dt=datetime.fromisoformat(s.replace('Z','+00:00'))
    if not dt.tzinfo:
        raise ValueError('Offset required')
    return dt.astimezone(ZONE)


def num(s):
    try:
        v=float(s)
        return v if math.isfinite(v) else None
    except (ValueError,TypeError):
        return None


def quote(r,now):
    try:
        t=instant(r[3])
        if t>now:
            return dict(status='future')
        if t.date()!=now.date():
            return dict(status='older_day')
        v,high,low,bq,bid,ask,aq=[float(r[k]) for k in (13,15,16,58,59,60,61)]
        if not all(math.isfinite(w) for w in (v,high,low,bq,bid,ask,aq)) or not (
                v>0 and high>low>0 and min(bq,bid,ask,aq)>=0):
            raise ValueError('Invalid quote')
        status='no_two_sided_book'
        if (now-t).total_seconds()>300:
            status='stale'
        elif bid==high and bq>0 and (ask==0 or aq==0):
            status='buy_queue'
        elif ask==low and aq>0 and (bid==0 or bq==0):
            status='sell_queue'
        elif low<=bid<ask<=high and bq>0 and aq>0:
            status='two_sided'
        return dict(status=status,at=t.isoformat(),bid=bid,bid_volume=bq,ask=ask,ask_volume=aq,
                    observed_volume=v,upper=high,lower=low)
    except (IndexError,TypeError,ValueError):
        return dict(status='bad_quote')


def read_tape(raw,ts,universe):
    now=instant(ts)
    records=csv.reader(raw.decode('utf-8-sig').splitlines())
    header=next(records)
    checks={0:'insCode',3:'زمان آخرین معامله',13:'حجم معاملات',15:'سقف مجاز',16:'کف مجاز',
            41:'حجم خرید حقیقی',42:'تعداد خرید حقیقی',47:'حجم فروش حقیقی',48:'تعداد فروش حقیقی',
            58:'تقاضا1 حجم',59:'تقاضا1 قیمت',60:'عرضه1 قیمت',61:'عرضه1 حجم'}
    checks.update({1:'نماد',4:'آخرین معامله',6:'قیمت پایانی',8:'قیمت دیروز',9:'اولین قیمت',
                   10:'کمترین',11:'بیشترین',17:'EPS',18:'P/E',43:'ارزش خرید حقیقی',49:'ارزش فروش حقیقی'})
    if any(header.count(v)!=1 for v in checks.values()):
        raise ValueError('Unsupported latest.csv header')
    if 'P/S' in header:
        checks[27]='P/S'
    columns={k:header.index(label) for k,label in checks.items()}
    source={}
    for r in records:
        if not r or len(r)<=columns[0] or r[columns[0]] not in universe:
            continue
        if len(r)!=len(header):
            raise ValueError('Incomplete row')
        r={k:r[i] for k,i in columns.items()}
        r.setdefault(27,'')
        if r[0] in source or normalize(r[1])!=normalize(universe[r[0]]):
            raise ValueError('Ambiguous instrument')
        source[r[0]]=r
    if set(source)!=set(universe):
        raise ValueError('Incomplete snapshot')
    return source,{k:quote(r,now) for k,r in source.items()}


def tape(path):
    with ZipFile(path) as z:
        pre=z.namelist()[0].split('/')[0]+'/data/'
        if z.getinfo(pre+'latest.csv').file_size>25_000_000:
            raise ValueError('Oversized quote file')
        meta=json.loads(z.read(pre+'meta.json'))
        if meta.get('clock_synced_with_server') is not True:
            raise ValueError('Unverified clock')
        return z.read(pre+'latest.csv'),meta['fetched_at_tehran'],z.comment.decode()


def news_and_macro(path,cutoff,oil=None):
    """Use availability as well as publication time. Text hits are review flags only."""
    news=defaultdict(set)
    codal=defaultdict(set)
    seen=set()
    series=defaultdict(dict)
    risk_terms=('تعلیق','لغو','توقف','زیان','ابهام','ورشکستگی','کاهش تولید','محدودیت')
    flagged=Counter()
    rate_sources={}
    with ZipFile(path) as z:
        for name in sorted(z.namelist()):
            category=name.rsplit('.',1)[0]
            if not name.endswith(('.xz','.gz')) or not category.endswith(('_news.csv','_codal.csv','_macro.csv')):
                continue
            rows=csv_rows(z,name.split('/',1)[1])
            next(rows)
            for r in rows:
                if category.endswith('_macro.csv'):
                    t=instant(r[0])
                    k={'price_dollar_rl':'usd_irr','geram18':'gold18_irr','ons':'gold_ounce'}.get(r[1])
                    value=num(r[3])
                    if k and t<=cutoff and value and value>0:
                        series[k][t.isoformat()]=(value,r[6])
                    continue
                is_news=category.endswith('_news.csv')
                if r[0] in seen:
                    continue
                try:
                    t=max(instant(r[2]),instant(r[3])) if is_news else max(instant(r[1]),instant(r[2]))
                except ValueError:
                    continue
                if t>cutoff:
                    continue
                seen.add(r[0])
                if not is_news:
                    codal[normalize(r[3])].add(r[0])
                    continue
                title=normalize(r[4])
                m=re.search(r'نرخ (?:سود|بهره) بین\s*بانکی (?:به|در سطح) (\d{1,2}\.\d{1,2}) درصد',title)
                if m:
                    series['interbank_pct_headline'][t.isoformat()]=(float(m.group(1)),r[2])
                    rate_sources[t.isoformat()]=r[0]
                for sym in set(normalize(s) for s in r[6].split(',') if s.strip()):
                    news[sym].add(r[0])
                    if any(word in title for word in risk_terms):
                        flagged[sym]+=1
        prefix=z.namelist()[0].split('/')[0]+'/data/'
        for kind in ('news','codal'):
            for item in json.loads(z.read(prefix+kind+'.json'))['items']:
                if item['id'] in seen or not item.get('published_at'):
                    continue
                try:
                    when=max(instant(item['published_at']),instant(item['fetched_at_utc']))
                except ValueError:
                    continue
                if when>cutoff:
                    continue
                seen.add(item['id'])
                if kind=='codal':
                    codal[normalize(item['نماد'])].add(item['id'])
                else:
                    for sym in {normalize(k) for k in item['symbols']}:
                        news[sym].add(item['id'])
                        if any(word in normalize(item['title']) for word in risk_terms):
                            flagged[sym]+=1
        live=json.loads(z.read(prefix+'macro.json'))
        t=instant(live['fetched_at_utc'])
        if t<=cutoff:
            for key,label in [('price_dollar_rl','usd_irr'),('geram18','gold18_irr'),('ons','gold_ounce')]:
                obj=live['items'].get(key,{})
                value=num(obj.get('قیمت'))
                if value and value>0:
                    series[label][t.isoformat()]=(value,obj.get('زمان منبع'))
    if oil:
        with Path(oil).open(encoding='utf-8-sig') as f:
            for row in csv.DictReader(f):
                day=date.fromisoformat(row['observation_date'])
                value=num(row['DCOILBRENTEU'])
                if day<cutoff.date() and value and value>0:
                    series['brent_usd'][day.isoformat()]=(value,day.isoformat())
    macro={}
    for k in ('usd_irr','gold18_irr','gold_ounce','brent_usd','interbank_pct_headline'):
        a=series[k]
        if not a:
            macro[k]=None
            continue
        ordered=sorted(a)
        current=ordered[-1]
        v,src=a[current]
        earlier=[s for s in ordered if s[:10]<current[:10] and a[s][1]!=src]
        base=a[earlier[-1]][0] if earlier else None
        macro[k]=dict(last=v,source_time=src,observed=current,previous=base,
               delta_pp=(v-base if base else None) if k=='interbank_pct_headline' else None,
               change=(v/base-1 if base else None) if k!='interbank_pct_headline' else None,
               headline_id=rate_sources.get(current))
    return news,codal,flagged,macro


def flow_row(r):
    try:
        share,power=retail(r[41],r[47],r[42],r[48],r[13])
        buy,sell=num(r[43]),num(r[49])
        return dict(net_volume_share=share,net_value_irr=buy-sell if buy is not None and sell is not None else None,
                    per_capita_ratio=(float(r[41])/float(r[42]))/(float(r[47])/float(r[48])) if np.isfinite(power) else None)
    except (ValueError,ZeroDivisionError):
        return None


def review(rows,z,x,prob,q,limits,path,oil=None):
    raw,stamp,revision=tape(path)
    now=instant(stamp)
    if now.date().isoformat()<=z.p.days[-1]:
        raise ValueError('Snapshot must follow the daily panel')
    source,quotes=read_tape(raw,stamp,dict(zip(z.p.ids,z.p.names)))
    news,codal,flagged,macro=news_and_macro(path,now,oil)
    risk=anomalies(x[-1:])[0]
    ranks={int(j):i+1 for i,j in enumerate(z.order['industry'][-1])}
    ambiguous=Counter(map(normalize,z.p.names))
    for j,item in enumerate(rows):
        code=item['ins_code']
        if code!=z.p.ids[j]:
            raise ValueError('Misaligned ID')
        r=source[code]
        symbol=normalize(item['symbol'])
        a=quotes[code]
        fresh=a['status'] in ('two_sided','buy_queue','sell_queue','no_two_sided_book')
        item['observation']=dict(state=a['status'],last_trade=r[3],retail=flow_row(r) if fresh else None,
            eps_screen=num(r[17]),pe_screen=num(r[18]),ps_screen=num(r[27]),
            codal_mentions=len(codal[symbol]) if ambiguous[symbol]==1 else None,
            news_mentions=len(news[symbol]) if ambiguous[symbol]==1 else None,
            risk_keywords=flagged[symbol] if ambiguous[symbol]==1 else None,
            news_identity='candidate' if ambiguous[symbol]==1 else 'ambiguous',
            eligible=bool(z.eligible[-1,j]),rank=ranks.get(j),sector=z.p.sectors[j],
            unusual=bool(risk[j]),rotation=num(x[-1,j,9]),atr14=num(x[-1,j,5]),
            queue_buy=num(q[-1,j,0]),queue_sell=num(q[-1,j,1]),p20=num(prob[-1,j]),
            net5=num(x[-1,j,10]),power_log5=num(x[-1,j,11]),
            research_weight=limits.weight(-1,j) if j in ranks else 0.)
    return dict(as_of=stamp,revision=revision,csv_sha256=hashlib.sha256(raw).hexdigest(),ids=len(source),
            states=dict(Counter(v['status'] for v in quotes.values())),
            retail_rows=sum(r['observation']['retail'] is not None for r in rows),
            eps_rows=sum(r['observation']['eps_screen'] is not None for r in rows),
            regime={-1:'down',0:'neutral',1:'up'}[int(limits.regime[-1])],
            macro=macro,news_mappings=sum(len(v) for v in news.values()),codal_ids=sum(len(v) for v in codal.values()),
            macro_in_nav=False,used_as_completed_session=False)


