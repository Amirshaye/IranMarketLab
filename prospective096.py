"""Prospective evidence for the frozen RC15 policy. No routing or execution."""
from datetime import datetime
import hashlib,json
from pathlib import Path
from monitor070 import instant
from evidence import ZONE
from review090 import require,unique_pairs,reject_constant
from universe_research import CORE,plan,startup_scale,trim_choices

LOCK='w120_g10_days20_cut20_pause1'
LOCK_COMMIT='2b8715cd2dd47fb684d1ae78f3aface889583d01'
# Only an independently checked, immutable audit can be pinned here by code review.
# An unsigned local score, a simulation or a new caller-supplied digest is not trusted.
REVIEWED_AUDITS=frozenset()

def digest(raw):
    return hashlib.sha256(raw).hexdigest()

def recent(ts,now):
    stamp=instant(ts)
    return (stamp.hour>=14 and now.tzinfo is not None and
            stamp.date()==now.astimezone(ZONE).date() and 0<=(now-stamp).total_seconds()<=900)

def initial(pair):
    model,control=pair
    i=len(model.p.days)-1
    cash=CORE['capital_irr']
    orders=plan(model,i,'industry',{},cash,cash,True,False,CORE,control)
    if getattr(control,'startup',None):
        factor=startup_scale(0,*control.startup)
        orders=trim_choices(orders,lambda *_:factor,i,model,CORE)
    return [[str(model.p.ids[j]),budget,cap] for j,budget,cap in orders]

def freeze(dest,snapshot,base,candidate,now=None,*,lock=LOCK,commit=LOCK_COMMIT):
    now=now or datetime.now(ZONE)
    ts=snapshot['as_of']
    if not recent(ts,now):
        return dict(status='outside_fresh_close_window',verified_fills=0)
    day=instant(ts).date().isoformat()
    require(day>'2026-12-29' and snapshot['ids']==799 and snapshot['counts']['priced']>=400 and
            sum(snapshot['counts'].values())==799,'Unverified forecast universe')
    for model,_ in (base,candidate):
        require(str(model.p.days[-1])==day and model.p.stats['final_snapshot']==snapshot,
                'Forecast date mismatch')
    obj=dict(mode='RESEARCH_ONLY_NO_TRADE',lock=lock,commit=commit,captured=now.isoformat(),
             snapshot=snapshot,initial_cash_irr=CORE['capital_irr'],baseline=initial(base),
             candidate=initial(candidate))
    raw=json.dumps(obj,sort_keys=True,allow_nan=False).encode()
    file=Path(dest)/('intent-'+day+'.json')
    with file.open('xb') as f:f.write(raw)
    return dict(status='local_paper_intent_only',captured=obj['captured'],sha256=digest(raw),
                baseline=len(obj['baseline']),candidate=len(obj['candidate']),verified_fills=0)

def independent(folder,as_of,*,expected_lock=LOCK,expected_commit=LOCK_COMMIT):
    """Load the signed-off report only after the external evidence package has been reviewed.
    Review must verify source identity, session continuity, broker/exchange fills,
    both frozen portfolios and fees. Never use backtest results as attestation.
    """
    folder=Path(folder)
    path=folder/'audit.json'
    if not path.exists():
        return dict(accepted=False,verified_fills=0,reason='missing_independent_audit')
    raw=path.read_bytes()
    require(digest(raw) in REVIEWED_AUDITS,'Unreviewed forward evidence')
    parse=lambda data:json.loads(data,object_pairs_hook=unique_pairs,parse_constant=reject_constant)
    report=parse(raw)
    require(report['lock']==expected_lock and report['commit']==expected_commit and report['independent'] is True
            and report['verified_execution'] is True and report['sessions'],'Wrong audit scope')
    total=0
    last=None
    for row in report['sessions']:
        signal=instant(row['as_of'])
        captured=instant(row['captured'])
        close=instant(row['next_close'])
        require(recent(row['as_of'],captured) and recent(row['next_close'],instant(row['observed']))
                and signal.date().isoformat()>'2026-12-29' and signal.date()<close.date()
                and instant(row['observed'])<=instant(as_of) and close<=instant(as_of) and row['next_session_verified'] is True
                and (last is None or last==signal.date()),'Invalid independent calendar')
        for field in ('intent','outcome'):
            key=row[field]
            require(isinstance(key,str) and len(key)==64 and all(c in '0123456789abcdef' for c in key),
                    'Bad record digest')
            data=(folder/(key+'.json')).read_bytes()
            require(digest(data)==key,'Audit record mismatch')
            item=parse(data)
            if field=='intent':
                require(item['lock']==expected_lock and item['commit']==expected_commit and
                        item['snapshot']['as_of']==row['as_of'] and item['captured']==row['captured']
                        and item['initial_cash_irr']==CORE['capital_irr'],'Intent mismatch')
            else:
                require(item['intent']==row['intent'] and item['next_close']==row['next_close']
                        and item['observed']==row['observed'] and item['verified'] is True and
                        type(item['verified_fills']) is int and item['verified_fills']>=0,'Outcome mismatch')
                total+=item['verified_fills']
        last=close.date()
    return dict(accepted=total>0 and report['passed'] is True,verified_fills=total,
                sessions=len(report['sessions']),audit_sha256=digest(raw))
