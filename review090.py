"""Read the new offline audit with the Python standard library."""
import argparse,json,math
from pathlib import Path
def review(path,symbol=None):
    r=json.loads(Path(path).read_text(encoding='utf-8'))
    rows=r['per_security']
    if (r['version']!='0.9.0' or r['status']!='RESEARCH_ONLY_NO_TRADE' or r['promoted'] or
        r['live_execution_enabled'] or len(rows)!=799 or len({x['ins_code'] for x in rows})!=799):
        raise ValueError('Unsafe or incomplete report')
    for k in ('v070','v080','v090'):
        if r['comparison'][k]['mc']['paths']!=100000: raise ValueError('Incomplete simulation')
        if r['details'][k]['stress']['strict']['entries']:raise ValueError('Unverified execution')
        wealth=math.prod(1+x for x in r['paths'][k])
        if not math.isclose(wealth-1,r['comparison'][k]['base']['return'],abs_tol=1e-8):raise ValueError('Path mismatch')
    def norm(a):return str(a).replace('ي','ی').replace('ك','ک').replace('‌','').strip()
    matches=[x for x in rows if symbol and (x['ins_code']==symbol or norm(x['symbol'])==norm(symbol))]
    if symbol and not matches:raise ValueError('Unknown instrument')
    return dict(version=r['version'],status=r['status'],decision='ABSTAIN',snapshot=r['snapshot'],
        selected=r['selected_for_use'],comparison=r['comparison'],checks=r['checks'],
        coverage=r['coverage'],ambiguous=len(matches)>1,matches=matches,
        caveat='Historical model and recycled holdout. Forecasts are calibrated estimates, not execution evidence. Missing fundamentals remain unknown.')
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('report');p.add_argument('--symbol');a=p.parse_args()
    print(json.dumps(review(a.report,a.symbol),ensure_ascii=False,allow_nan=False,indent=2))
