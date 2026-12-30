"""Offline research review of the pinned RC17 experiment. No network, forecasts or orders."""
import hashlib
import json
from pathlib import Path

BLOB='693059ecdbe7e8ac38674dbcf9731090ad873e24'
SOURCE=Path(__file__).resolve().parents[1]/'references'/'validation-096-rc17.json'

def require(ok,reason):
    if not ok:raise ValueError(reason)

def evaluate_report(r):
    require(r['version']=='0.9.6-rc17' and r['reference']=='0.9.2' and
            r['primary']=='reserve_per_order' and r['historical_holdout_reused'] is True
            and r['decision']=='ABSTAIN' and r['promoted'] is False,'Wrong research record')
    snap=r['snapshot']
    require(snap['ids']==sum(snap['counts'].values())==sum(r['coverage'].values())==799
            and r['latest_input']['post_close'] is True and snap['revision']==r['latest_input']['revision']
            and snap['sha256_csv']==r['latest_input']['sha256_csv']
            and all(all(v.values()) for v in r['prefix'].values()),'Incomplete session or replay')
    a=r['baseline']
    b=r['experiments'][r['primary']]
    for record in (a,b):
        require(record['metrics']['mc']['paths']==100000 and
                all(record['mc_stress'][year]['paths']==100000 for year in ('2023','2025'))
                and record['strict_entries']==0,'Unexpected simulation or execution settings')
    closed=b['closed_trades']
    net=sum(round(x['pnl']*100) for x in closed)
    require(len(closed)==b['metrics']['book']['completed'] and
            abs(net-round(b['closed_book_irr']*100))<=len(closed)/2,'Closed ledger mismatch')
    checks={}
    for tag,scenario in [('holdout','temporal'),('stress','temporal_stress')]:
        base=a['metrics'][scenario]
        trial=b['metrics'][scenario]
        checks[tag+'_gain']=trial['return']>base['return']
        checks[tag+'_risk']=trial['drawdown']>=base['drawdown']
    evidence=b['independent_evidence']
    require(evidence['accepted'] is False and evidence['verified_fills']==0
            and r['prospective']['verified_fills']==0,'New execution evidence requires a separate audit')
    actions=r['original_actions']
    checks.update(paired_positive=b['paired']['interval95_bp'][0]>0,
                  book_positive=b['closed_book_irr']>0,independent_forward=evidence['accepted'],
                  original_action_complete=actions['events']>0 and actions['events']==actions['documented'])
    require(checks==r['checks']==b['checks'] and len(checks)==8,'Inconsistent gates')
    return dict(version=r['version'],reference=r['reference'],decision=r['decision'],as_of=snap['as_of'],
        historical_holdout_reused=True,ids=snap['ids'],session_counts=snap['counts'],checks=checks,
        passed=sum(checks.values()),failed=[k for k,v in checks.items() if not v],
        period_from_2025={k:{name:{v:rec['metrics'][k][v] for v in ('return','drawdown')}
            for name,rec in [('v092',a),('rc17',b)]} for k in ('temporal','temporal_stress')},
        paired_bp=b['paired']['interval95_bp'],closed_book_irr=b['closed_book_irr'],
        realized_including_partial_irr=b['metrics']['book']['realized_including_partial_irr'],
        documented=actions['documented'],events=actions['events'],verified_fills=evidence['verified_fills'])

def review(path=SOURCE):
    raw=Path(path).read_bytes().replace(b'\r\n',b'\n')
    # Match the git object ID of the archived public report, tolerating Windows line endings.
    header=('blob %d\0'%len(raw)).encode()
    require(hashlib.sha1(header+raw,usedforsecurity=False).hexdigest()==BLOB,'Report differs from committed snapshot')
    return evaluate_report(json.loads(raw))

if __name__=='__main__':
    print(json.dumps(review(),ensure_ascii=False,indent=2,allow_nan=False))
