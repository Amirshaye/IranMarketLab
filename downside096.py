"""One prespecified entry-only challenger. No search on paired or book results."""
from dataclasses import replace
import numpy as np
from run095 import percentile

def rank(ids,forecasts):
    """Use only the already-calibrated distribution at the signal close."""
    if len(ids)<2:return ids
    scores=[]
    for p in forecasts:
        # Mean net of costs, penalized by downside relative to the conditional mean.
        mu=p[:,1]
        scores.append(mu-.5*np.maximum(0.,mu-p[:,2]))
    values=np.median(scores,axis=0)
    # A missing forecast cannot improve its own rank.
    penalty=np.where(np.isfinite(values),1.-percentile(values),1.)
    adjusted=np.arange(len(ids))+min(10.,.10*len(ids))*penalty
    return ids[np.argsort(adjusted,kind='stable')]

def challenger(pair,pred):
    model,guard=pair
    ranks=[]
    for i,ids in enumerate(model.order['industry']):
        if guard.ctx.stress[i] or guard.base.regime[i]<0:
            ranks.append(ids)
        else:
            ranks.append(rank(ids,[pred[h][i,ids] for h in (5,10,20)]))
    return replace(model,order={**model.order,'industry':ranks}),guard
