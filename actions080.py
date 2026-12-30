"""Audit every price-reference discontinuity. Original-document amounts only for confirmed links."""
from __future__ import annotations
from collections import Counter,defaultdict
from datetime import date,timedelta
import math
import re
import numpy as np
from evidence import load_terms,notices
from live_data import normalize


def combine(raw,reference,records):
    """Per pre-event share, DPS net of any cash subscription obligation."""
    if not records or len({r['kind'] for r in records})!=len(records):
        return None
    if not all(math.isfinite(float(v)) and v>0 for v in (raw,reference)):
        return None
    dividend=bonus=paid=price=0.
    for item in records:
        if item.get('unit')!='IRR' or not re.fullmatch('[a-f0-9]{64}',item.get('document_sha256','')):
            return None
        d,b,c,s=[float(item[k]) for k in ('dividend','bonus_ratio','cash_ratio','subscription')]
        if not all(math.isfinite(v) and v>=0 for v in (d,b,c,s)) or bool(c)!=bool(s):
            return None
        if item['kind']=='capital' and d==0 and b+c>0:
            bonus,paid,price=b,c,s
        elif item['kind']=='dividend' and b+c+s==0 and 0<d<raw:
            dividend=d
        else:
            return None
    expected=(raw-dividend+paid*price)/(1+bonus+paid)
    if abs(reference-expected)>1:
        return None
    return dict(dps_irr=dividend,bonus_ratio=bonus,paid_ratio=paid,subscription_irr=price,
                expected_irr=expected,net_cash_per_old_share=dividend-paid*price,
                documents=[r['document_sha256'] for r in records])


def audit_actions(z,zip_path,depth,directory=None,*,extra_notices=None):
    letters=notices(zip_path)
    if extra_notices:
        prior={str(d['tracing']):(symbol,d['kind'],d['url'],d['published'][:10])
               for symbol,group in letters.items() for d in group}
        for symbol,group in extra_notices.items():
            for d in group:
                key=str(d['tracing'])
                value=(symbol,d['kind'],d['url'],d['published'][:10])
                if key in prior:
                    if prior[key]!=value:raise ValueError('Conflicting source records')
                    continue
                prior[key]=value
                letters.setdefault(symbol,[]).append(d)
    facts=defaultdict(list)
    for item in load_terms(directory) if directory else ():
        facts[(str(item['ins_code']),item['effective'])].append(item)
    p=z.p
    names=Counter(map(normalize,p.names))
    doc_mask=np.zeros_like(z.trade)
    rows=[]
    share_history=defaultdict(dict)
    for d,b in sorted(depth.items()):
        for k,a in b.get('shares',{}).items():
            share_history[k][d]=a
    counts=Counter()
    for i,j in np.argwhere((np.abs(z.factor-1)>1.e-8)&(p.days[:,None]>='2023')):
        k=int(np.flatnonzero(z.trade[:i,j])[-1])
        on=str(p.days[i])
        prior=str(p.days[k])
        code=p.ids[j]
        name=normalize(p.names[j])
        raw,ref=map(float,(p.bars[k,j,3],p.bars[i,j,5]))
        start=max(prior,str(date.fromisoformat(on)-timedelta(days=90)))
        possibilities=[n for n in letters.get(name,[]) if start<=n['published'][:10]<on
                       and names[name]==1 and ('تصمیمات' in n['title'] or 'ثبت افزایش' in n['title']
                         or 'پرداخت سود' in n['title'])]
        docs=facts.get((code,on),[])
        signatures={(r['kind'],r['url'],str(r['tracing'])) for r in possibilities}
        valid=all((r['kind'],r['url'],str(r['tracing'])) in signatures for r in docs)
        valid=valid and len({r['document_sha256'] for r in docs})==len(docs)
        terms=combine(raw,ref,docs) if valid else None
        doc_mask[i,j]=bool(terms)
        archive=bool(z.matched[i,j])
        pre=[(d,v) for d,v in share_history[code].items() if d<=prior]
        post=share_history[code].get(on)
        ratio=post/pre[-1][1] if pre and post else None
        # Two-source corroboration is a separate sensitivity, never a verified DPS/subscription.
        capital=[n for n in possibilities if n['kind']=='capital']
        independently_supported=bool(ratio and ratio>1.01 and len(capital)==1 and
                 not any(n['kind']=='dividend' for n in possibilities)
                 and abs(raw/ratio-ref)<=max(1.,ref*.001))
        state=('document' if terms else 'archive_pair' if archive else 'notice_only'
               if possibilities else 'unresolved')
        counts[state]+=1
        rows.append(dict(ins_code=code,on=on,previous=prior,raw=raw,reference=ref,
             status=state,archive=archive,terms=terms,share_count_ratio=ratio,
             share_evidence=independently_supported,
             notices=[r['tracing'] for r in possibilities]))
    return doc_mask,dict(events=len(rows),counts=dict(counts),monetary_documents=int(doc_mask.sum()),
         share_evidence=sum(r['share_evidence'] for r in rows),archive_exact=int(sum(r['archive'] for r in rows)),matched_notices=sum(bool(r['notices']) for r in rows),
         rows=rows)
