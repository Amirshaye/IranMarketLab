"""RC8 corporate-action audit. No order placement or inference of cash terms from prices."""
from collections import defaultdict, Counter
from contextlib import closing
from datetime import date
from decimal import Decimal
from pathlib import Path
import math
import archive
import numpy as np
from actions080 import audit_actions
from evidence import load_terms

def validate_mappings(folder):
    """Reject duplicate, reused or incomplete *reviewed* HTML mappings."""
    seen=set()
    for r in load_terms(folder):
        keys=[('id',str(r['tracing'])),('url',r['url']),('sha',r['document_sha256']),
              ('event',str(r['ins_code']),r['effective'],r['kind'])]
        if any(k in seen for k in keys):raise ValueError('Reused corporate action')
        seen.update(keys)
        if not str(r['tracing']).isdigit() or not str(r['ins_code']).isdigit():
            raise ValueError('Bad issuer or notice ID')
        date.fromisoformat(r['effective'])
        if r.get('reviewed') is not True:raise ValueError('Missing explicit document review')
    return len(seen)//4

def entitlements(quantity,terms):
    """Face amounts only. No credit to buying power and no automatic subscription."""
    def num(x):
        a=Decimal(str(x))
        if not a.is_finite() or a<0:raise ValueError('Negative or nonfinite amount')
        return a
    q=num(quantity)
    d,b,c,p=(num(terms[k]) for k in ('dps_irr','bonus_ratio','paid_ratio','subscription_irr'))
    if not q or bool(c)!=bool(p) or not (b or c or d):raise ValueError('Invalid entitlement')
    return dict(dividend_receivable_irr=str(q*d),pending_bonus=str(q*b),
        subscription_rights=str(q*c),optional_subscription_cost_irr=str(q*c*p),
        cash_available_irr=0,additional_tradable_shares=0)

def share_match(event,changes):
    """Unique contemporaneous share-count change. This is NOT a verified bonus."""
    a,b=event['previous'],event['on']
    interval=[r for r in changes if a<r[0]<=b]
    if len(interval)!=1:return None
    dt,old,new=interval[0]
    if not (old>0 and new>old and math.isfinite(new/old)):return None
    projected=event['raw']*old/new
    if not math.isfinite(projected) or not math.isfinite(event['reference']) or abs(projected-event['reference'])>1:return None
    return dict(day=dt,old=old,new=new,ratio=new/old)

def chain(event,history):
    """Use every link in the halt interval once, accepting only one chronological path."""
    a,b=event['previous'],event['on']
    links=[(dt,raw,adj) for dt,adj,raw in history if a<=dt<=b]
    if not 2<=len(links)<=12:return None
    if any(not all(math.isfinite(x) and x>0 for x in (raw,adj)) for _,raw,adj in links):return None
    current=event['raw']
    visited={current}
    path=[]
    while links:
        matches=[e for e in links if e[1]==current]
        if len(matches)!=1:return None
        dt,raw,adj=matches[0]
        if adj in visited or (path and dt<path[-1][0]):return None
        path.append(matches[0])
        visited.add(adj)
        links.remove(matches[0])
        current=adj
    return path if current==event['reference'] else None

def reconcile(z,args,depth,folder=None):
    reviewed=validate_mappings(folder) if folder is not None else 0
    from issuer096 import offline_notices
    mask,audit=audit_actions(z,args.latest,depth,folder,extra_notices=offline_notices(folder))
    changes=defaultdict(list)
    with closing(archive.connect(args.sqlite)) as db:
        for code,dt,n,m in db.execute('SELECT ins_code,date,old_shares,new_shares FROM share_changes ORDER BY date'):
            if n is not None and m is not None:changes[str(code)].append((dt,int(n),int(m)))
    index={str(k):i for i,k in enumerate(z.p.ids)}
    dates={str(k):i for i,k in enumerate(z.p.days)}
    extra=np.zeros_like(z.matched)
    chained=extra.copy()
    evidence={}
    total=0
    for event in audit['rows']:
        code=str(event['ins_code'])
        i,j=dates[event['on']],index[code]
        if (i,j) in evidence:raise ValueError('Duplicate discontinuity')
        pair=share_match(event,changes[code])
        event.update(symbol=str(z.p.names[j]),same_window_shares=pair)
        extra[i,j]=bool(pair and not z.matched[i,j] and not mask[i,j])
        event['chain']=chain(event,z.p.events.get(code,())) if not z.matched[i,j] else None
        chained[i,j]=bool(event['chain'])
        if chained[i,j] and not mask[i,j]:event['status']='archive_chain'
        if event['terms']:total+=len(event['terms']['documents'])
        evidence[i,j]=event
    if total!=reviewed:raise ValueError('Unlinked, late or conflicting reviewed terms')
    return evidence,chained,extra,dict(events=len(evidence),documented=int(mask.sum()),archive_exact=int(audit['archive_exact']),
        notices=audit['matched_notices'],contemporaneous_shares=sum(bool(x['same_window_shares']) for x in evidence.values()),
        share_records=sum(map(len,changes.values())),chain_links=int(chained.sum()),additional_shares=int(extra.sum()),reviewed=reviewed)

def held_events(log,evidence):
    rows=[]
    for i,j,qty,applied in log:
        event=evidence[i,j]
        item=dict(symbol=event['symbol'],code=event['ins_code'],day=event['on'],
            old_qty=qty,archive=event['archive'],chain=bool(event['chain']),
            synthetic_reinvestment=applied,price_gap_irr=round(qty*(event['raw']-event['reference']),2))
        if event['terms']:
            item['reviewed_claim']=entitlements(qty,event['terms'])
        rows.append(item)
    return rows
