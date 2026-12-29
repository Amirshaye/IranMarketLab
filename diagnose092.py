"""Replay the actual tagged code with stage fingerprints, on identical inputs."""
import sys,os,hashlib,json
from pathlib import Path
from types import SimpleNamespace
import numpy as np
sys.path.insert(0,str(Path(sys.argv[1]).resolve()))
import run090 as m
import ensemble070 as e
out={}
def fp(a):
    a=np.asarray(a)
    if a.dtype.kind=='f':
        a=a.copy();a[np.isnan(a)]=np.nan
    return hashlib.sha256(a.tobytes()).hexdigest()
def rank(z):return fp(np.concatenate(z.order['industry']))
def wrap(mod,name,fn):
    orig=getattr(mod,name)
    def inner(*args,**kw):
        v=orig(*args,**kw);out[name]=fn(v);return v
    setattr(mod,name,inner)
wrap(m,'append_close',lambda z:[fp(z[0].bars),fp(z[1])])
wrap(m,'prepare',lambda z:[fp(z.eligible),rank(z)])
wrap(m,'features',lambda x:[fp(x[:,:,i]) for i in range(x.shape[2])])
wrap(m,'walk',lambda x:fp(x[0]))
wrap(m,'queue_model',lambda x:fp(x[0]))
wrap(m,'prepare_variant',lambda x:rank(x[0]))
wrap(m,'walk090',lambda x:[fp(v) for v in x[0].values()])
if os.getenv('SCALAR_LOG'):
    import math
    orig=np.log
    def scalar(a,*args,**kwargs):
        if isinstance(a,np.ndarray) and a.ndim==2 and a.dtype==np.float64 and not args and not kwargs:
            v=orig(a);ok=np.isfinite(a)&(a>0)
            v[ok]=np.fromiter(map(math.log,a[ok]),dtype=float)
            return v
        return orig(a,*args,**kwargs)
    np.log=scalar
a=SimpleNamespace(sqlite=Path('inputs/tse.sqlite'),prior=Path('inputs/prior.zip'),morning=Path('inputs/morning.zip'),latest=Path('inputs/baseline.zip'),monthly=Path('inputs/core.db'),filings=Path('inputs/statements'),workers=3)
z,base,legacy,old,lim,x,pred,cal,books,depth,*_=m.collect(a)
profile,_=m.choose(old,lim,x,pred)
new,guard=m.route(old,lim,x,pred,profile)
out['results']={}
for k,model,l in [('v070',base,legacy),('v080',old,lim),('v090',new,guard)]:
    result=m.evaluate(model,l,trace=True)
    out['results'][k]=[result['return'],result['drawdown'],fp(result['path'])]
print('DIAG',json.dumps(out),flush=True)
Path(sys.argv[2]).write_text(json.dumps(out,indent=2))
