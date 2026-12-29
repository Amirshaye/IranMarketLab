"""Local Codal dynamic HTML parser. Never execute HTML, JavaScript or spreadsheet formulae."""
from __future__ import annotations
from pathlib import Path
import argparse
import hashlib
import json
import re
from fundamentals import amount, norm

LABELS={
    'revenue':['درآمدهای عملیاتی','درآمد عملیاتی','فروش خالص'],
    'gross_profit':['سود (زیان) ناخالص','سود ناخالص'],
    'operating_income':['سود (زیان) عملیاتی','سود عملیاتی'],
    'net_income':['سود (زیان) خالص','سود خالص'],
    'finance_cost':['هزینه های مالی'],
    'cash':['موجودی نقد','نقد و معادل های نقد'],
    'total_assets':['جمع دارایی ها','کل دارایی ها'],
    'current_assets':['جمع دارایی های جاری'],
    'current_liabilities':['جمع بدهی های جاری'],
    'total_liabilities':['جمع بدهی ها','کل بدهی ها'],
    'equity':['جمع حقوق مالکانه','جمع حقوق صاحبان سهام'],
    'operating_cash_flow':['جریان خالص ورود (خروج) نقد حاصل از فعالیت های عملیاتی',
                           'خالص جریان نقد حاصل از فعالیت های عملیاتی','خالص وجوه نقد حاصل از فعالیت های عملیاتی']
}


def key(text):
    return re.sub(r'[\s()\u200c\u200f\u200e]+','',norm(text).replace('ى','ی'))


def stamp(value):
    # All dates of this adapter use the same local, Solar Hijri calendar, including cutoff.
    s=norm(value)
    if not re.fullmatch(r'1[34]\d\d/(?:0[1-9]|1[012])/(?:0[1-9]|[12]\d|3[01]) (?:[01]\d|2[0-3]):[0-5]\d:[0-5]\d',s):
        raise ValueError('Require Jalali date and Tehran clock YYYY/MM/DD HH:MM:SS')
    if s[5:7]>'06' and s[8:10]=='31':
        raise ValueError('Invalid Jalali day')
    return s


def parse(raw,as_of):
    if len(raw)>12_000_000:
        raise ValueError('File too large')
    html=raw.decode('utf-8-sig')
    markers=list(re.finditer(r'\b(?:var|let|const)\s+datasource\s*=\s*',html))
    syms=re.findall(r'<span\b[^>]*?id="[^"]*txbSymbol"[^>]*>([^<>]+)</span>',html,re.I)
    units=re.findall(r'<p\b[^>]*?id="[^"]*pPriceNote"[^>]*>([^<>]+)</p>',html,re.I)
    if len(markers)!=1 or len(syms)!=1 or len(units)!=1 or 'میلیونریال' not in key(units[0]):
        raise ValueError('Ambiguous source, symbol or units')
    data,_=json.JSONDecoder().raw_decode(html[markers[0].end():])
    published=stamp(data['publishDateTime'])
    end=stamp(data['periodEndToDate']+' 00:00:00')[:10]
    if published>stamp(as_of) or end>published[:10] or data['period'] not in (3,6,9,12):
        raise ValueError('Future or inconsistent period')
    if any(type(data[k]) is not bool for k in ('isConsolidated','isAudited')):
        raise ValueError('Unknown statement scope')
    labels={key(v):k for k,values in LABELS.items() for v in values}
    facts={}
    previous={}
    prev=str(int(end[:4])-1)+end[4:]
    for sheet in data['sheets']:
        for table in sheet['tables']:
            cells=[c for c in table['cells'] if c.get('isVisible') is True]
            for c in cells:
                field=labels.get(key(c.get('value')))
                if not field or not re.fullmatch('A[0-9]+',c['address']):
                    continue
                for period,dest in [(end,facts),(prev,previous)]:
                    candidates=[q for q in cells if q.get('periodEndToDate')==period
                      and q.get('rowSequence')==c['rowSequence'] and q.get('value') not in (None,'','-')]
                    if not candidates:
                        continue
                    if len(candidates)!=1 or field in dest:
                        raise ValueError('Ambiguous field '+field)
                    dest[field]=amount(candidates[0]['value'])*1_000_000
    if not facts:
        raise ValueError('No supported rows')
    return dict(symbol=norm(syms[0]),tracing=int(data['tracingNo']),published=published,
                period_end=end,months=data['period'],consolidated=data['isConsolidated'],
                audited=data['isAudited'],facts_irr=facts,comparatives_irr=previous,
                sha256=hashlib.sha256(raw).hexdigest())


def analyse(documents,as_of):
    reports=[parse(raw,as_of) for raw in documents]
    if not reports:
        raise ValueError('No documents')
    meta={k:v for k,v in reports[0].items() if k not in ('facts_irr','comparatives_irr','sha256')}
    facts={}
    prior={}
    for r in reports:
        if not all(r[k]==v for k,v in meta.items()):
            raise ValueError('Cannot mix scopes, issuers, revisions or periods')
        for field,dest in [('facts_irr',facts),('comparatives_irr',prior)]:
            for k,v in r[field].items():
                if k in dest and dest[k]!=v:
                    raise ValueError('Conflicting statements')
                dest[k]=v
    if {'total_assets','total_liabilities','equity'}<=facts.keys():
        if abs(facts['total_assets']-facts['total_liabilities']-facts['equity'])>2_000_000:
            raise ValueError('Balance sheet mismatch')
    def div(a,b):
        if a in facts and facts.get(b,0)>0:
            return facts[a]/facts[b]
    metrics={name:div(a,b) for name,a,b in (
        ('gross_margin','gross_profit','revenue'),('net_margin','net_income','revenue'),
        ('operating_margin','operating_income','revenue'),('current_ratio','current_assets','current_liabilities'),
        ('liabilities_assets','total_liabilities','total_assets'),('cash_ratio','cash','current_liabilities'),
        ('cash_conversion','operating_cash_flow','net_income'),('return_on_ending_equity','net_income','equity'),
        ('return_on_ending_assets','net_income','total_assets'))}
    growth={k:facts[k]/v-1 for k,v in prior.items() if v>0 and k in facts}
    return dict(**meta,as_of=stamp(as_of),calendar='Solar Hijri, Tehran',facts_irr=facts,
                metrics=metrics,comparable_growth=growth,missing=sorted(set(LABELS)-facts.keys()),
                documents=[r['sha256'] for r in reports],used_in_backtest=False)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('files',nargs='+',type=Path)
    p.add_argument('--as-of',required=True)
    a=p.parse_args()
    print(json.dumps(analyse([f.read_bytes() for f in a.files],a.as_of),ensure_ascii=False,allow_nan=False,indent=2))
