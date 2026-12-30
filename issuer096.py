"""Offline audit of issuer/press reports. Never supply these estimates to the main backtest."""
from collections import defaultdict
from datetime import date
from fractions import Fraction
from pathlib import Path
from urllib.parse import urlsplit, parse_qs, urljoin
import json
from live_data import normalize,publication

HOSTS={'issuer':{'nici.ir','www.nici.ir'},'press':{'www.tahlilbazaar.com','petrochemiha.ir','nabzebourse.com'}}

def estimate(row,event):
    if (row['code'],row['symbol'],row['on'])!=(str(event['ins_code']),event['symbol'],event['on']):
        raise ValueError('Wrong security or ex date')
    if not date.fromisoformat(event['previous'])<date.fromisoformat(row['meeting'])<date.fromisoformat(row['on']):
        raise ValueError('Meeting outside the trading halt')
    if row['unit']!='million_IRR' or not row['urls']:raise ValueError('Missing source or wrong unit')
    urls=[urlsplit(v) for v in row['urls']]
    if any(v.scheme!='https' or v.netloc not in HOSTS['issuer']|HOSTS['press'] for v in urls):
        raise ValueError('Unreviewed source')
    if urls[0].netloc not in HOSTS.get(row['source'],set()):raise ValueError('Incorrect source classification')
    old,new,retained,reserves,paid=[row[k] for k in ('before','after','retained','reserves','paid')]
    if not all(type(v) is int and v>=0 for v in [old,new,retained,reserves,paid]) or not old or new<=old:
        raise ValueError('Invalid share capital')
    if paid or old+retained+reserves!=new:raise ValueError('Exclude paid or incomplete issues')
    ratio=Fraction(new,old)
    expected=Fraction(str(event['raw']))/ratio
    error=abs(expected-Fraction(str(event['reference'])))
    if error>5:raise ValueError('Outside retrospective five-rial screen')
    return dict(**row,expected=float(expected),difference=float(error),raw=event['raw'],
        reference=event['reference'],factor=float(ratio),classification='retrospective_only')

def alternate_cases(pair,events,rows):
    lookup={(str(e['ins_code']),e['on']):(i,j,e) for (i,j),e in events.items()}
    linked={}
    for row in rows:
        i,j,event=lookup[row['code'],row['on']]
        if pair.matched[i,j] or event.get('terms') or (i,j) in linked:
            raise ValueError('Already accounted for')
        linked[i,j]=estimate(row,event)
    cases={}
    for label in ('issuer','press','combined'):
        mask=pair.matched.copy()
        factor=pair.factor.copy()
        for (i,j),r in linked.items():
            if label=='combined' or label==r['source']:
                mask[i,j]=True
                factor[i,j]=r['factor']
        cases[label]=(mask,factor)
    return list(linked.values()),cases

def offline_notices(folder):
    """Read archived Codal Letters JSON from the index/ subfolder beside reviewed pairs."""
    by_symbol=defaultdict(list)
    if folder is None:return by_symbol
    root=Path(folder)/'index'
    if root.is_symlink():raise ValueError('Invalid index directory')
    seen={}
    for path in sorted(root.glob('*.json')):
        if path.is_symlink() or path.stat().st_size>8_000_000:raise ValueError('Invalid index')
        items=json.loads(path.read_text(encoding='utf-8-sig'))['Letters']
        if not isinstance(items,list):raise ValueError('Bad Codal export')
        for d in items:
            title=' '.join(normalize(d['Title'].replace('\u200c',' ')).split())
            if 'تصمیمات' not in title or 'دعوت' in title or 'پیشنهاد' in title:continue
            if 'مجمع عمومی عادی' in title:kind='dividend'
            elif 'مجمع عمومی فوقالعاده' in title or 'مجمع عمومی فوق العاده' in title or 'افزایش سرمایه' in title:kind='capital'
            else:continue
            href=urljoin('https://codal.ir/',d['Url'])
            u=urlsplit(href)
            if (u.scheme!='https' or u.netloc not in ('codal.ir','www.codal.ir') or
                u.path.lower()!='/reports/decision.aspx' or len(parse_qs(u.query).get('LetterSerial',[]))!=1):
                raise ValueError('Unexpected Codal URL')
            trace=str(d['TracingNo'])
            symbol=normalize(d['Symbol'])
            if not symbol or not trace.isdigit():raise ValueError('Missing identity')
            notice=dict(kind=kind,title=title,tracing=trace,url=href,published=publication(d['PublishDateTime']))
            if trace in seen:
                if seen[trace]!=(symbol,notice):raise ValueError('Conflicting tracing number')
                continue
            seen[trace]=(symbol,notice)
            by_symbol[symbol].append(notice)
    return by_symbol
