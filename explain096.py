"""Nested stress attribution. Diagnostics cannot grant permission to trade."""
import json
from selection080 import evaluate,scenarios
from run096_validation import require,save

STEPS = (
    ('normal', {}),
    ('matched', dict(basis='matched')),
    ('higher_cost', dict(basis='matched',cost=.025)),
    ('delay', dict(basis='matched',cost=.025,lag=1)),
    ('terminal', scenarios()['combined']),
)

def classify(log, events):
    missing = 0
    matched = 0
    linked = 0
    for i,j,qty,pair in log:
        event = events[i,j]
        require(qty > 0 and bool(event['archive']) == pair, 'Invalid held event')
        matched += int(pair)
        missing += int(not event['terms'])
        linked += int(bool(event['notices']))
    return dict(held=len(log), matched=matched, missing=missing, linked=linked)


def sequence(pair, start, end, depth, expected, events):
    rows = {}
    for k, params in STEPS:
        log = []
        q = evaluate(*pair,start=start,end=end,books=depth,action_log=log,**params)
        require(len(log)==q['reference_events'] and q['last_day']==end, 'Untracked event or calendar')
        rows[k] = dict(gain=q['return'], drawdown=q['drawdown'], closed=q['closed_pnl_irr'],
                       entries=q['entries'], events=classify(log,events))
    require(rows['normal']['gain']==expected[0] and rows['terminal']['gain']==expected[1],
            'Stress endpoints changed')
    require(rows['delay']['closed']==rows['terminal']['closed'] and
            rows['delay']['entries']==rows['terminal']['entries'] and
            rows['terminal']['gain'] <= rows['delay']['gain']+1e-12, 'Mark affected execution')
    return rows


def explain(pairs, official, audit, events, depth, day, dest):
    result = {}
    for name,pair in pairs.items():
        q = official[name]['metrics']
        b = audit[name]['full']
        cases = {'2025':('2025',None,[q['temporal']['return'], q['temporal_stress']['return']]),
                 'book':(min(depth),depth,[b['ordinary']['gain'],b['stress']['gain']])}
        result[name] = {k:sequence(pair,start,day,books,limits,events)
                        for k,(start,books,limits) in cases.items()}
    save(dest/'stress-attribution.json',result)
    print('STEPS19 '+json.dumps(result,allow_nan=False),flush=True)


def check_sources(folder, path, dest):
    """Probe a maximum of three previously linked public notices. Never trust responses as terms."""
    from probe096 import probe
    result=probe(folder,source=path)
    # Omit free text returned by remote hosts. Lack of connectivity cannot alter any gate.
    public=[]
    for row in result:
        value=row['status']
        status=value if value in ('unavailable','received_unreviewed') or (
            value.isascii() and len(value)==3 and value.isdigit()) else 'connection_error'
        public.append(dict(tracing=str(row['tracing']),status=status,verified=False))
    save(dest/'public-codal-availability.json',public)
    print('CHECK19 '+json.dumps(public,allow_nan=False),flush=True)
