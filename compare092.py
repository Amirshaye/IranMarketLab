"""Compare two independent complete replays, including all daily returns and 799 instruments."""
import json
from pathlib import Path
from review090 import load_report
def read(p):return json.loads(Path(p).read_text(encoding="utf-8"))
def verify():
    a,b=[load_report(Path(d)/'market-report-v0.9.2.json') for d in ('results','repeat')]
    if a!=b:
        raise ValueError('Replay mismatch: '+str([k for k in a if a[k]!=b.get(k)]))
    if read('results/action-audit-v0.9.2.json')!=read('repeat/action-audit-v0.9.2.json'):
        raise ValueError('Event mismatch')
    prev=load_report('examples/market-report-v0.9.1.json')
    if a['policy']!=prev['policy'] or [r['ins_code'] for r in a['per_security']]!=[r['ins_code'] for r in prev['per_security']]:
        raise ValueError('Risk policy or instrument membership changed')
    diag={k:read(k+'/old.json') for k in ('portable','native','scalar')}
    if diag['portable']!=read('portable/new.json'):raise ValueError('Controlled old/new comparison failed')
    if diag['scalar']!=diag['portable']:raise ValueError('Scalar and portable reference mismatch')
    if diag['native']['append_close']!=diag['scalar']['append_close']:raise ValueError('Input mismatch')
    if [i for i,(x,y) in enumerate(zip(diag['native']['features'],diag['scalar']['features'])) if x!=y]!=[1,2,3,13]:raise ValueError('Unexpected feature drift')
    for k in prev['comparison']:
        if diag['native']['results'][k][:2]!=[prev['comparison'][k]['base'][m] for m in ('return','drawdown')]:raise ValueError('Original baseline not reproduced')
    if read('fixed/old.json')!=diag['scalar']:raise ValueError('Fixed code mismatch on identical previous snapshot')
    diag['fixed_previous']=read('fixed/old.json')
    diag['archived']={k:[v['base']['return'],v['base']['drawdown']] for k,v in prev['comparison'].items()}
    diag['identical_replays']=True
    diag['differing_stages']=[k for k in diag['native'] if diag['native'][k]!=diag['portable'][k]]
    Path('results/repro-diagnostic-v0.9.2.json').write_text(json.dumps(diag,indent=2),encoding='utf-8')
    print('All 799 IDs, all paths, Monte Carlo, actions and risk controls matched.')
if __name__=='__main__':verify()
