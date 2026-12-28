"""Read the packaged report without NumPy, a network connection or credentials."""
import argparse
import json
import math
from pathlib import Path

STATUS = 'RESEARCH_ONLY_NO_TRADE'


def validate(r):
    if r['version'] != '0.6.0' or r['status'] != STATUS or r['execution_validated'] is not False:
        raise ValueError('Invalid research status')
    if r['prospective_validated'] is not False:
        raise ValueError('Prospective evidence unavailable')
    data = r['data']
    rows = r['per_security']
    if len({x['ins_code'] for x in rows}) != len(rows) or len(rows)!=r['coverage']['identifiers_evaluated']:
        raise ValueError('Coverage mismatch')
    if sum(x['bars'] for x in rows)!=data['valid_rows_in_window']:
        raise ValueError('Row count mismatch')
    if data.get('archive_instruments') and sum(data['classification'].values())!=data['archive_instruments']:
        raise ValueError('Metadata count mismatch')
    if len(r['dates']) != len(set(r['dates'])) or sorted(r['dates'])!=r['dates']:
        raise ValueError('Calendar mismatch')
    for key,curve in r['curves'].items():
        if len(curve)!=len(r['dates']) or not all(math.isfinite(x) and x>0 for x in curve):
            raise ValueError('Invalid curve '+key)
    for name,block in [('controlled',r),('exploratory',r['exploratory']),('balanced',r['balanced'])]:
        strict = block['stress']['strict']
        if strict['entries'] or strict['return'] or strict['completed']:
            raise ValueError('Invalid strict result')
        main = block['continuous']
        if main['completed']+main['open_positions']!=main['entries']:
            raise ValueError('Unreconciled positions')
        curve = r['curves'][name]
        high,dd = 1.,0.
        for x in curve:
            high = max(high,x)
            dd = min(dd,x/high-1.)
        if abs(dd-main['drawdown'])>1e-9 or abs(curve[-1]-1.-main['return'])>1e-9:
            raise ValueError('Performance reconciliation failed')
    for field,block in [('isolated',r['coverage']),('core_isolated',r['exploratory'])]:
        counts = block['isolated_outcomes']
        if any(n!=sum(x[field]['status']==key for x in rows) for key,n in counts.items()) or sum(counts.values())!=len(rows):
            raise ValueError('Security outcomes mismatch')


def normalize(s):
    return str(s).strip().replace('ي','ی').replace('ك','ک').replace('\u200c','')


def review(r,symbol=None):
    validate(r)
    answer = dict(status=STATUS,live_execution_enabled=False,source=r['data']['source'],
                  last_day=r['data']['actual_last_day'],concerns=r['concerns'])
    if 'industry_research' in r:
        answer['supplement']=r['data']['supplement']
        answer['industry']={k:{x:v[x] for x in ('return','drawdown','sessions')}
                           for k,v in r['industry_research']['strategies']['industry'].items()
                           if isinstance(v,dict) and 'return' in v}
        answer['codal']={k:r['codal'][k] for k in ('linked_changes','numeric_reconciliations')}
        answer['book_days_unobserved']=r['unobserved_book_days']
    if symbol is not None:
        matches = [x for x in r['per_security'] if normalize(symbol) in (normalize(x['symbol']),x['ins_code'])]
        if not matches:
            raise ValueError('No exact name or instrument code')
        answer.update(matches=matches,ambiguous=len(matches)>1)
    else:
        answer['coverage'] = r['coverage']
        mix = r['balanced']
        answer['balanced_exploratory'] = {key:{k:v[k] for k in ('return','drawdown','completed','open_positions')}
                                        for key,v in {'reference':mix['continuous'],**mix['stress']}.items()}
    return answer


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('report',type=Path)
    p.add_argument('--symbol')
    a=p.parse_args()
    print(json.dumps(review(json.loads(a.report.read_text(encoding='utf-8')),a.symbol),
                     ensure_ascii=False,allow_nan=False,indent=2))
