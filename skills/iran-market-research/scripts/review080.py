"""Offline report integrity checks and dated symbol review. Python standard library only."""
from __future__ import annotations
import argparse
from collections import Counter
from pathlib import Path
import json
import math

STATUS='RESEARCH_ONLY_NO_TRADE'


def check(r):
    if (r.get('version')!='0.8.0' or r.get('status')!=STATUS or
        r.get('execution_validated') is not False or r.get('prospective_validated') is not False or
        r['gate']['live_execution_enabled'] is not False or r['gate']['promoted'] is not False):
        raise ValueError('Unsafe or invalid research report')
    rows=r['per_security']
    if len(rows)!=799 or len({row['ins_code'] for row in rows})!=799:
        raise ValueError('Invalid coverage')
    if Counter(row['refresh_state'] for row in rows)!=r['data']['final_snapshot']['counts']:
        raise ValueError('Snapshot coverage mismatch')
    if Counter(row['candidate_isolated']['status'] for row in rows)!=r['isolated']:
        raise ValueError('Missing isolated tests')
    if r['data']['final_snapshot']['as_of'][:10]!=r['data']['actual_last_day'] or not r['selection']['retrospective']:
        raise ValueError('Inconsistent evidence cutoff or selection flag')
    for row in rows:
        active=row['refresh_state']=='priced'
        if active!=(row['snapshot']['last'] is not None) or active!=(row['snapshot']['official_close'] is not None):
            raise ValueError('Stale or missing snapshot presented as current')
    dates=r['dates']
    if dates!=sorted(set(dates)) or dates[-1]!=r['data']['actual_last_day']:
        raise ValueError('Non-chronological sample')
    for name,entry in (('v070','prior_entries'),('v080','entries')):
        a=r['comparison'][name]['continuous']
        series=r['paths'][name]
        stress=r['comparison'][name]['stress']
        if (a['entries']!=a['completed']+a['open_positions'] or a['hold']!=240 or not a['core']
                or a['cost']!=.015 or stress['strict']['entries'] or not stress['strict']['strict']):
            raise ValueError('Policy mismatch')
        worst=stress['combined']
        if (worst['basis']!='matched' or worst['cost']!=.025 or worst['entry_delay']!=1
                or worst['terminal_haircut']!=.2 or not worst['risk']):
            raise ValueError('Unexpected stress assumptions')
        for v in stress.values():
            pn=v['realized_including_partial_irr']+v['unrealized_irr']
            if not math.isfinite(pn+v['return']) or abs(v['return']*r['policy']['capital_irr']-pn)>.05:
                raise ValueError('Stress accounting mismatch')
        if not a['risk'] or a['entries']!=sum(row[entry] for row in rows):
            raise ValueError('Entry or protection mismatch')
        if len(series)!=len(dates) or len(series)!=a['sessions']:
            raise ValueError('Misaligned path')
        wealth=peak=1.
        dd=0.
        for value in series:
            if not math.isfinite(value) or value<=-1:
                raise ValueError('Invalid return')
            wealth*=1+value
            peak=max(wealth,peak)
            dd=min(dd,wealth/peak-1)
        pnl=a['realized_including_partial_irr']+a['unrealized_irr']
        if (not math.isfinite(pnl+a['return']+a['drawdown']) or abs(wealth-1-a['return'])>1e-8 or abs(dd-a['drawdown'])>1e-8 or
                abs((wealth-1)*r['policy']['capital_irr']-pnl)>.05):
            raise ValueError('Reconciliation failure')
    return r


def load_report(file):
    return check(json.loads(Path(file).read_text(encoding='utf-8')))


def norm(s):
    return str(s).replace('ي','ی').replace('ك','ک').replace('‌','').strip()


def review(r,symbol=None):
    check(r)
    rows=[a for a in r['per_security'] if symbol and (a['ins_code']==symbol or norm(a['symbol'])==norm(symbol))]
    if symbol and not rows:
        raise ValueError('Unknown ID or ticker')
    cases={}
    for label in ('v070','v080'):
        m=r['comparison'][label]
        def view(b):
            return {key:b[key] for key in ('return','drawdown','completed','open_positions','win_rate',
                'realized_including_partial_irr','unrealized_irr','closed_pnl_irr','scale_fills')}
        cases[label]=dict(base=view(m['continuous']),**{k:view(m['stress'][k]) for k in (
            'matched','combined','raw','two_snapshots')})
    return dict(version=r['version'],as_of=r['data']['final_snapshot'],comparison=cases,
        status=STATUS,decision='ABSTAIN',live_execution_enabled=False,gate=r['gate'],
        ambiguous=len(rows)>1,matches=rows,coverage=r['isolated'],warnings=r['signals']['warnings']['both'],
        market_regime=r['signals']['regime'],risk_level=r['signals']['level'],action_audit=r['action_audit'],
        sensitivity=r['comparison']['risk_matched']['paired'],review_limits=dict(
          timing='Historical close only. Do not treat p20 as a calibrated forecast.',
          execution='Two observations cannot establish execution priority.',
          statements='A missing field is unknown. Current monthly sales may be unavailable.',
          macro_and_news='Require independently dated current evidence. No live feed here.'),
        oversight='Retrospective parameter selection. Equity includes unsold shares. Original-document coverage incomplete.')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('report')
    p.add_argument('--symbol')
    a=p.parse_args()
    print(json.dumps(review(load_report(a.report),a.symbol),ensure_ascii=False,allow_nan=False,indent=2))
