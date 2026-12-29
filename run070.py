"""IranMarketLab 0.7.0. Recompute the research report locally, no network or API."""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import archive
from adaptive070 import queue_model,prepare_variant,select
from codal070 import analyse
from data070 import build,CLOSE_SHA
from ensemble070 import features,walk
from evaluation070 import replay
from monitor070 import review
from universe_research import prepare,STATUS

PINNED={'tilt':2.,'min_fraction':.25,'budget':.0055}


def compile_report(p,rates,books,details,live,oil=None,filings=None,cutoff=None):
    z=prepare(p)
    x=features(z,rates)
    prob,folds=walk(z,x)
    q,metrics=queue_model(z,x,books)
    opt,rows=select(z,x,prob,q)
    if not opt:
        raise ValueError('No risk-qualified research configuration')
    mod,limits=prepare_variant(z,x,prob,q,**opt)
    report=replay(z,x,prob,q,books,opt,details)
    snap=review(report['per_security'],mod,x,prob,q,limits,live,oil)
    documents=[]
    if filings:
        if not cutoff:
            raise ValueError('An explicit Jalali filing cutoff is required')
        documents.append(analyse([Path(f).read_bytes() for f in filings],cutoff))
    return dict(version='0.7.0',status=STATUS,execution_validated=False,prospective_validated=False,
        calibration='Reused 2023-24. Selection is exploratory. 2025-26 also previously inspected.',
        data=p.stats,refresh=snap,source_files=dict(close_zip=CLOSE_SHA,
           live_zip=archive.digest(live),oil=archive.digest(oil) if oil else None),
        ensemble=folds,queue_metrics=metrics,selection=rows,statement_examples=documents,
        book_files=len(books),**report)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for k in ('sqlite','close_zip','refresh_zip','live_zip','output'):
        parser.add_argument(k,type=Path)
    parser.add_argument('--workers',type=int,default=3)
    parser.add_argument('--brent',type=Path)
    parser.add_argument('--filing',action='append',type=Path)
    parser.add_argument('--jalali-cutoff')
    args=parser.parse_args()
    if not 1<=args.workers<=8:
        raise ValueError('Bad close snapshot or worker count')
    data=build(args.sqlite,args.close_zip,args.refresh_zip,args.workers)
    result=compile_report(*data,args.live_zip,args.brent,args.filing,args.jalali_cutoff)
    args.output.write_text(json.dumps(result,allow_nan=False,ensure_ascii=False,sort_keys=True,
                            separators=(',',':'))+'\n',encoding='utf-8')
    print(json.dumps(dict(selected=result['selected'],isolated=result['isolated'],gate=result['gate'])))


if __name__=='__main__':
    main()
