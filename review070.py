"""Offline evidence reader and eight deterministic review roles. Standard library only."""
from __future__ import annotations
import argparse
from collections import Counter
import json
from pathlib import Path
from datetime import date
import math

STATUS='RESEARCH_ONLY_NO_TRADE'


def macro_risk(macro):
    """Directional input shocks for review, no causal inference or expected returns."""
    alerts=[]
    for k,level in [('usd_irr',.025),('gold18_irr',.03),('brent_usd',.04),('interbank_pct_headline',.25)]:
        d=macro.get(k)
        change=d.get('change' if k!='interbank_pct_headline' else 'delta_pp') if d else None
        if change is None:
            alerts.append(k+'_missing_change')
        elif abs(change)>=level:
            alerts.append(k+('_increase' if change>0 else '_decrease'))
    return alerts


def load_report(path):
    report=json.loads(Path(path).read_text(encoding='utf-8'))
    if (report.get('version')!='0.7.0' or report.get('status')!=STATUS or
            report.get('execution_validated') is not False or report.get('prospective_validated') is not False
            or report['gate'].get('live_execution_enabled') is not False):
        raise ValueError('Unsafe or unsupported report')
    rows=report['per_security']
    current=report['comparison']['v070']['continuous']
    if len(rows)!=799 or len({a['ins_code'] for a in rows})!=799 or not current['risk']:
        raise ValueError('Coverage or exit policy mismatch')
    if Counter(r['observation']['state'] for r in rows)!=report['refresh']['states']:
        raise ValueError('Invalid observation counts')
    if sum(r['v070_entries'] for r in rows)!=current['entries']:
        raise ValueError('Order counts disagree')
    return report


def specialist(report,row):
    obs=row['observation']
    live=report['refresh']
    case=report['comparison']['v070']
    ref=report['comparison']['v060']
    safety=[]
    if obs['state']!='two_sided':
        safety.append('quote_'+obs['state'])
    if obs['unusual']:
        safety.append('unusual_price_or_volume')
    if not obs['eligible'] or not obs['research_weight']:
        safety.append('ineligible_or_zero_budget')
    if obs['p20'] is None:
        safety.append('missing_score')
    if obs['queue_sell'] is not None and obs['queue_sell']>.32:
        safety.append('sell_queue_risk')
    if obs['queue_buy'] is not None and obs['queue_buy']>.76:
        safety.append('buy_queue_risk')
    safety+=['insufficient_forward_evidence','historical_snapshot']
    macro=live['macro']
    warnings=macro_risk(macro)
    for name,item in macro.items():
        if item and item.get('source_time'):
            lag=(date.fromisoformat(live['as_of'][:10])-date.fromisoformat(item['source_time'][:10])).days
            if lag>3:
                warnings.append(name+'_stale')
    documents=[d for d in report['statement_examples'] if d['symbol']==row['symbol']
               and obs['news_identity']!='ambiguous']
    def part(*cols):
        return {k:obs[k] for k in cols}
    risks=[name for name in ('raw','matched','combined','cold_2025_26','delay','high_cost')
           if case['stress'][name]['return']<ref['stress'][name]['return']]
    return dict(ins_code=row['ins_code'],symbol=row['symbol'],as_of=live['as_of'],
       technical=dict(**part('atr14','sector','rotation','unusual','rank','eligible'),
                      regime=live['regime'],last_completed=row['last']),
       fundamental=dict(**part('eps_screen','pe_screen','ps_screen','codal_mentions'),
                      archived_examples=documents,primary_verified=False),
       flow=part('state','last_trade','retail','net5','power_log5','queue_buy','queue_sell'),
       macro=dict(inputs=macro,alerts=warnings,causal_claim=False),
       news=dict(**part('news_mentions','risk_keywords','news_identity'),review_required=bool(obs['risk_keywords'])),
       quantitative=dict(**part('p20'),horizon=20,isolated=row['v070_isolated'],calibrated=False),
       risk_manager=dict(veto=True,reasons=safety,live_allocation=0.,research_ceiling=obs['research_weight']),
       independent_critic=dict(underperforms_in=risks,matched_interval=report['comparison']['volatility_matched']['paired'],
                       open_positions=case['continuous']['open_positions'],worst_position=case['continuous']['worst_position'],
                       unreconciled_reference_events=case['continuous']['reference_events']-case['continuous']['matched_events']),
       decision='ABSTAIN')


def review(report,symbol=None):
    def norm(s):
        return s.replace('ي','ی').replace('ك','ک').replace('‌','').strip()
    matches=[r for r in report['per_security'] if symbol and
           (r['ins_code']==symbol or norm(r['symbol'])==norm(symbol))]
    if symbol and not matches:
        raise ValueError('Unknown ID or name')
    c=report['comparison']
    return dict(status=STATUS,live_execution_enabled=False,gate=report['gate'],
        market_time=report['refresh']['as_of'],closed_through=report['data']['actual_last_day'],
        observation_states=report['refresh']['states'],isolated=report['isolated'],
        base=c['v060']['continuous'],candidate=c['v070']['continuous'],
        matched=c['v070']['stress']['matched'],combined=c['v070']['stress']['combined'],
        paired=c['paired'],ambiguous=len(matches)>1,
        matches=[specialist(report,r) for r in matches])


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('report')
    p.add_argument('--symbol')
    a=p.parse_args()
    print(json.dumps(review(load_report(a.report),a.symbol),indent=2,ensure_ascii=False,allow_nan=False))
