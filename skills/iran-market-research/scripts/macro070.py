"""First-order, user-supplied IRR sensitivity scenarios. No price forecast or data downloads."""
from __future__ import annotations
from pathlib import Path
import argparse
import json
import math


def scenario(inputs):
    # Pass-through-adjusted marginal exposures must be non-overlapping.
    names={'fx_net_irr','gold_net_irr','oil_net_irr','floating_debt_irr',
           'usd_change','gold_change','oil_change','interest_change_pp','months'}
    if set(inputs)!=names or not all(type(v) in (int,float) and math.isfinite(v) for v in inputs.values()):
        raise ValueError('Explicit finite amounts and shocks required')
    if inputs['floating_debt_irr']<0 or not 0<inputs['months']<=12 or any(
       inputs[f+'_change'] < -1 for f in ('usd','gold','oil')):
        raise ValueError('Invalid shock, maturity or debt')
    changes={'currency':inputs['fx_net_irr']*inputs['usd_change'],
             'gold':inputs['gold_net_irr']*inputs['gold_change'],
             'crude':inputs['oil_net_irr']*inputs['oil_change'],
             'borrowing':-inputs['floating_debt_irr']*(inputs['interest_change_pp']/100)*(inputs['months']/12)}
    if not all(math.isfinite(v) for v in changes.values()) or not math.isfinite(sum(changes.values())):
        raise ValueError('Scenario overflow')
    return dict(effects_irr=changes,total_pre_tax_irr=sum(changes.values()),months=inputs['months'],
                estimated_stock_return=None,used_in_nav=False)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('file',type=Path)
    args=parser.parse_args()
    print(json.dumps(scenario(json.loads(args.file.read_text(encoding='utf-8'))),allow_nan=False,indent=2))
