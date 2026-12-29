"""Full v0.6 research replay plus dated Codal and best-price evidence, no orders."""
from __future__ import annotations
import argparse
from collections import Counter
from dataclasses import replace
import json
from pathlib import Path
import numpy as np

from evidence import START,END,extend,process,notices,reconcile,public_checks
from market_panel import read_db
from universe_research import (prepare,run,simulate,compact,summarize,
                               per_security,paired,CORE)



def summarize_books(p,sessions,rows,ledger=None):
    counts={}
    by_id={x['ins_code']:x for x in rows}
    for item in rows:
        item['book_states']={}
    for day,v in sorted(sessions.items()):
        states=Counter()
        for code in p.ids:
            obs=v['quotes'].get(code,{})
            status=obs.get('status','missing')
            states[status]+=1
            per=by_id[code]['book_states']
            per[status]=per.get(status,0)+1
            if ledger is not None:
                ledger.write(json.dumps(dict(date=day,ins_code=code,**({'status':status}|obs)),
                                        allow_nan=False,sort_keys=True)+'\n')
        counts[day]=dict(states)
    return counts


def compare(z,books,hold,checked):
    origin='2023-01-01'
    first=min(books)
    cases={}
    days=z.p.days[z.p.days>=origin]
    paths={}
    for rule in ('core_blend','industry_filter','industry'):
        base=simulate(z,rule,hold,origin,END,core=True,trace=True)
        paths[rule]=base['path']
        aligned=simulate(z,rule,hold,first,END,core=True,books=books,trace=True)
        window=z.p.days[z.p.days>=first]
        recent=window>START
        cashstart=simulate(z,rule,hold,'2026-12-16',END,core=True,books=books)
        checked_book=replace(z,matched=z.matched|checked)
        cases[rule]=dict(continuous=compact(base),per_id=base['per_id'],
             fresh_tail=summarize(np.asarray(base['path'])[days>START]),
             annual={str(y):summarize(np.asarray(base['path'])[np.char.startswith(days,str(y))])
                     for y in range(2023,2027)},
             stress={k:simulate(z,rule,hold,origin,END,core=True,**opt) for k,opt in {
                 'matched_only':dict(basis='matched'),'raw':dict(basis='raw'),
                 'cost_2_5pct':dict(cost=.025),'combined_matched':dict(cost=.025,lag=1,
                 terminal_haircut=.20,basis='matched')}.items()},
             archive_or_document=simulate(checked_book,rule,hold,origin,END,core=True,basis='matched'),
             quote_window=compact(aligned),quote_tail=summarize(np.asarray(aligned['path'])[recent]),
             quote_cold_start=cashstart,quote_strict=simulate(z,rule,hold,first,END,core=True,books=books,strict=True),
             daily_same_window=simulate(z,rule,hold,first,END,core=True))
    pairs={k:paired(v,paths['core_blend']) for k,v in paths.items() if k!='core_blend'}
    return cases,pairs


def evaluate(p,path,books,ledger=None,facts=None):
    p,details=extend(p,path,books)
    report=run(p)
    rows=report['per_security']
    for r in rows:
        r.update(details[r['ins_code']])
    available=len(books)
    for day in p.days[p.days>=min(books)]:
        books.setdefault(str(day),{'quotes':{}})
    counts=summarize_books(p,books,rows,ledger)
    ix=p.days>='2022'
    z=prepare(replace(p,days=p.days[ix],bars=p.bars[ix]))
    letters=notices(path)
    events,checked=reconcile(z,letters,facts)
    linked=[r for r in events if r['candidates']]
    links={t for v in linked for t in v['candidates']}
    index={x['tracing']:{'url':x['url'],'published':x['published'],'kind':x['kind']}
           for recs in letters.values() for x in recs if x['tracing'] in links}
    chosen,hold=report['exploratory']['selected']
    if chosen!='core_blend':
        raise ValueError('Development winner changed. Review the pinned input.')
    cases,pairs=compare(z,books,hold,checked)
    # Repeat isolation for all IDs, using full-sector ranks even when a single ID is held.
    shadow=[dict(row) for row in rows]
    per_security(z,shadow,'industry',hold,core=True)
    for j,(r,v) in enumerate(zip(rows,shadow)):
        r['industry_isolated']=v['core_isolated']
        r['industry_portfolio_entries']=cases['industry']['per_id'].get(j,0)
    for v in cases.values():
        del v['per_id']
    single=[r['industry_isolated'] for r in rows]
    report['industry_research']=dict(label='Exploratory sector and stock strength. All core exit controls retained.',
                hold_sessions=hold,policy=CORE,strategies=cases,paired_vs_original=pairs,
                isolated=dict(Counter(x['status'] for x in single)),
                positive=sum(x['return']>0 for x in single),negative=sum(x['return']<0 for x in single))
    report['codal']=dict(external_checks=public_checks(z,linked),dated_notices=sum(len(x) for x in letters.values()),candidate_links=linked,
             linked_changes=len(linked),numeric_reconciliations=int(checked.sum()),notice_index=index,
             source='Public archive of dated Codal links. Titles alone never confirm a value.')
    report['daily_books']=counts
    report['quote_days_available']=available
    report['unobserved_book_days']=[k for k,c in counts.items() if c.get('missing')==len(rows)]
    report['concerns'].extend(['Visible size is cancellable. Quote simulation is not execution evidence.',
        'Seven appended sessions are too short for profitability claims. No historical point-in-time membership.',
        'Additional sector strategies are exploratory. Dated notices alone do not confirm cash or rights.'])
    return report


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('sqlite')
    parser.add_argument('source_zip')
    parser.add_argument('--out',required=True,type=Path)
    parser.add_argument('--journal',type=Path,help='Optional new local JSONL archive of dated top levels')
    parser.add_argument('--terms',type=Path,help='Directory of mapped original Codal tables')
    parser.add_argument('--workers',type=int,choices=range(1,9),default=3)
    opt=parser.parse_args()
    p=read_db(opt.sqlite)
    books=process(opt.source_zip,p.ids,'2026-10-03',opt.workers)
    facts=None
    if opt.terms:
        from evidence import load_terms
        facts=load_terms(opt.terms)
    from contextlib import nullcontext
    with (opt.journal.open('x',encoding='utf8') if opt.journal else nullcontext()) as out:
        result=evaluate(p,opt.source_zip,books,out,facts)
    opt.out.write_text(json.dumps(result,sort_keys=True,allow_nan=False,ensure_ascii=False,indent=2)+'\n',
                       encoding='utf-8')


if __name__=='__main__':
    main()
