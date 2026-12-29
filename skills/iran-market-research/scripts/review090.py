"""Offline integrity checks for 0.9 research reports; standard library only."""
import argparse,json,math
from collections import Counter
from datetime import datetime,date
from pathlib import Path

VERSIONS=('v070','v080','v090')
HORIZONS=('1','3','5','10','20')
METRICS=('return','drawdown','win_rate','completed','open_positions','realized_including_partial_irr','unrealized_irr')
STATUS='RESEARCH_ONLY_NO_TRADE'

def require(condition,message):
    if not condition: raise ValueError(message)

def finite(a):
    return type(a) in (float,int) and math.isfinite(a)

def timestamp(value):
    dt=datetime.fromisoformat(value)
    require(dt.tzinfo is not None,'Missing timestamp offset')
    return dt

def count(a):
    return type(a) is int and a>=0

def check_result(a,capital):
    require(a['risk'] is True and a['core'] is True and a['hold']==240,'Legacy protection mismatch')
    require(all(count(a[k]) for k in ('entries','completed','open_positions','sessions')) and a['sessions']>0,
            'Invalid result count')
    require(a['entries']==a['completed']+a['open_positions'],'Position accounting mismatch')
    require(all(finite(a[k]) for k in ('return','drawdown','realized_including_partial_irr','unrealized_irr')),
            'Non-finite result')
    require(a['return']>-1 and -1<a['drawdown']<=0,'Invalid portfolio returns')
    require(a['win_rate'] is None if not a['completed'] else finite(a['win_rate']) and 0<=a['win_rate']<=1,
            'Invalid win rate')
    require(abs(a['return']*capital-a['realized_including_partial_irr']-a['unrealized_irr'])<=.05,
            'Profit accounting mismatch')

def check(r):
    require(r['version'] in ('0.9.0','0.9.1','0.9.2') and r['status']==STATUS and r['promoted'] is False
        and r['live_execution_enabled'] is False and r['historical_holdout_reused'] is True
        and r['selected_for_use']=='v080' and r['checks']['independent_forward'] is False,'Unsafe research report')
    rows=r['per_security'];snap=r['snapshot'];ts=timestamp(snap['as_of'])
    require(len(rows)==snap['ids']==799 and len({row['ins_code'] for row in rows})==799,'Invalid universe')
    require(Counter(row['refresh_state'] for row in rows)==snap['counts'],'Snapshot count mismatch')
    require(count(snap['retail_rows']) and snap['retail_rows']<=snap['counts']['priced'],'Invalid retail coverage')
    for row in rows:
        active=row['refresh_state']=='priced'
        obs=row['snapshot'];last=timestamp(row['observed_last_trade'])
        require(last<=ts and (not active or last.date()==ts.date()),'Future or stale trade')
        for field in ('last','official_close'):
            value=obs[field]
            require((finite(value) and value>0) if active else value is None,'Invalid current price')
        require(set(row['forecast'])==set(HORIZONS),'Missing forecast horizon')
        for a in row['forecast'].values():
            values=[a[k] for k in ('probability_net_positive','conditional_mean','p10','p90')]
            if not active or all(v is None for v in values):
                require(all(v is None for v in values),'Stale or partial forecast')
            else:
                require(all(map(finite,values)) and 0<=values[0]<=1 and values[2]<=values[3],
                        'Invalid forecast')
        if not active:require(row['patterns'] is None and row['queue'] is None,'Stale trading signal')
    capital=r['policy']['capital_irr']
    require(capital==5_000_000_000 and all(r['policy'][k]==v for k,v in
        dict(stop=.15,trailing=.20,circuit=.12,cooldown=20,max_positions=20,participation=.001,sector_limit=3).items()),
        'Unexpected risk policy')
    if r['version'] in ('0.9.1','0.9.2'):
        days=r['dates']
        require(len(days)==r['sessions'] and days==sorted(set(days)) and
                all(date.fromisoformat(d).isoformat()==d for d in days) and days[-1]==ts.date().isoformat(),
                'Invalid study calendar')
    def equal_view(a,b):
        require(all(a[k]==b[k] for k in METRICS),'Summary differs from detail')
    for k in VERSIONS:
        d=r['details'][k];s=r['comparison'][k];a=d['continuous'];path=r['paths'][k]
        require(Counter(row[k]['status'] for row in rows)==r['coverage'][k],'Isolated coverage mismatch')
        require(a['entries']==sum(row[k+'_entries'] for row in rows),'Entry count mismatch')
        require(len(path)==r['sessions']==a['sessions'] and path==d['path'],'Path length or duplicate mismatch')
        require(a['last_day']==ts.date().isoformat() and a['cost']==.015,'Base date or fee mismatch')
        if r['version'] in ('0.9.1','0.9.2'):require(a['first_day']==days[0],'Wrong first session')
        for case in [a,*d['stress'].values(),*d['holdout'].values()]:check_result(case,capital)
        worst=d['stress']['combined']
        require(worst['basis']=='matched' and worst['cost']==.025 and worst['entry_delay']==1 and
                worst['terminal_haircut']==.2,'Stress policy mismatch')
        strict=d['stress']['strict']
        require(strict['strict'] is True and strict['entries']==0,'Unverified strict execution')
        wealth=peak=1.;dd=0.
        for value in path:
            require(finite(value) and value>-1,'Invalid daily return')
            wealth*=1+value;peak=max(wealth,peak);dd=min(dd,wealth/peak-1)
        require(finite(wealth) and abs(wealth-1-a['return'])<=1e-8 and abs(dd-a['drawdown'])<=1e-8,
                'Return or drawdown mismatch')
        equal_view(s['base'],a);equal_view(s['combined'],worst)
        equal_view(s['strict_book'],d['stress']['two_snapshots'])
        for name,value in d['holdout'].items():equal_view(s['holdout'][name],value)
        mc=s['mc']
        require(mc==d['mc'] and mc['paths']==100000 and mc['horizon']==240 and mc['block']==20,
                'Incomplete Monte Carlo')
        for label in ('return_p05_p50_p95','drawdown_p05_p50_p95'):
            nums=mc[label]
            require(len(nums)==3 and all(map(finite,nums)) and nums==sorted(nums),'Invalid Monte Carlo interval')
        require(all(finite(mc[label]) and 0<=mc[label]<=1 for label in ('loss_share','dd_beyond_10_share')),
                'Invalid Monte Carlo probability')
    require({(a['year'],a['horizon']) for a in r['calibration']}==
            {(year,int(h)) for year in range(2023,2027) for h in HORIZONS} and len(r['calibration'])==20,
            'Incomplete validation folds')
    for fold in r['calibration']:
        require(fold['train_last']<fold['calibration_last']<fold['test_first'] and count(fold['n']) and fold['n']>0,
                'Chronology mismatch')
    if r['version']=='0.9.2':
        from re import fullmatch
        require(set(r['input_sha256'])=={'sqlite','prior','morning','latest','monthly'} and
                all(isinstance(s,str) and fullmatch('[a-f0-9]{64}',s) for s in r['input_sha256'].values()) and
                r['source_sha256']==r['input_sha256']['latest'],'Missing input provenance')
        require(all(row['refresh_state'] in ('priced','older_day','future','invalid_trade') and isinstance(row['freshness_reason'],str) for row in rows),'Invalid freshness classification')
        old=r['details']['v080'];new=r['details']['v090']
        expected=dict(holdout_gain=new['holdout']['base']['return']>old['holdout']['base']['return'],
            holdout_risk=new['holdout']['base']['drawdown']>=old['holdout']['base']['drawdown'],
            stress_gain=new['holdout']['combined']['return']>old['holdout']['combined']['return'],
            stress_risk=new['holdout']['combined']['drawdown']>=old['holdout']['combined']['drawdown'],
            paired_positive=r['paired']['paired']['interval95_bp'][0]>0,
            book_positive=new['stress']['two_snapshots']['closed_pnl_irr']>0,
            independent_forward=False,original_action_complete=r['original_actions']['monetary_documents']==r['original_actions']['events'])
        require(set(expected)==set(r['checks']) and all(r['checks'][k] is v for k,v in expected.items()),'Model gate mismatch')
    return r

def reject_constant(value):
    raise ValueError('Non-finite JSON constant: '+value)

def unique_pairs(items):
    result={}
    for k,v in items:
        require(k not in result,'Duplicate JSON key: '+k)
        result[k]=v
    return result

def load_report(path):
    return check(json.loads(Path(path).read_text(encoding='utf-8'),parse_constant=reject_constant,object_pairs_hook=unique_pairs))

def review(path,symbol=None):
    r=load_report(path)
    def norm(a):return str(a).replace('ي','ی').replace('ك','ک').replace('‌','').strip()
    matches=[x for x in r['per_security'] if symbol and (x['ins_code']==symbol or norm(x['symbol'])==norm(symbol))]
    if symbol and not matches:raise ValueError('Unknown instrument')
    return dict(version=r['version'],status=r['status'],decision='ABSTAIN',snapshot=r['snapshot'],
        selected=r['selected_for_use'],comparison=r['comparison'],checks=r['checks'],
        coverage=r['coverage'],ambiguous=len(matches)>1,matches=matches,
        caveat='Historical model and recycled holdout. Forecasts are calibrated estimates, not execution evidence. Missing fundamentals remain unknown.')

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('report');p.add_argument('--symbol');a=p.parse_args()
    print(json.dumps(review(a.report,a.symbol),ensure_ascii=False,allow_nan=False,indent=2))
