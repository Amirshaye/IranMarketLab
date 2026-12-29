"""Post-hoc sensitivity of the fixed core rule. Does not choose a new configuration."""
from dataclasses import replace
from pathlib import Path
import argparse
import json
import numpy as np
from universe_research import STATUS, prepare, read_db, simulate


def compare(p):
    subset = p.days >= '2022'
    z = prepare(replace(p,days=p.days[subset],bars=p.bars[subset]))
    profiles = {}
    for label,source,risk in (
            ('controls',z,True),
            ('exits_without_breadth_filter',replace(z,risk_off=np.zeros_like(z.risk_off)),True),
            ('scheduled_reviews_only',z,False)):
        # The core policy only consults risk_off for entries. Policy off retains the
        # investment, participation, position, sector, turnover and execution limits.
        profiles[label] = {}
        for basis in ('reference','matched','raw'):
            trials = {}
            for title,extra in [('base',{}),('higher_cost',dict(cost=.025)),
                     ('delayed',dict(lag=1)),('combined',dict(cost=.025,lag=1,terminal_haircut=.20))]:
                v = simulate(source,'core_blend',240,'2023-01-01','2026-12-31',
                             core=True,risk=risk,basis=basis,**extra)
                trials[title] = v
            profiles[label][basis] = trials
    return dict(status=STATUS,source_sha256=p.stats['sha256'],
                note='Exploratory only. Same data already viewed. No live or prospective fills.',
                profiles=profiles)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('sqlite',type=Path)
    parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args()
    report=compare(read_db(args.sqlite))
    args.out.write_text(json.dumps(report,indent=2,allow_nan=False,sort_keys=True)+'\n',encoding='utf-8')
