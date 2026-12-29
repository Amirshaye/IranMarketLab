"""Optional local-model research. Unavailable dependencies are reported, not silently replaced.
No external AI endpoint; sequence attention is TFT-inspired, not a full TFT implementation.
"""
import argparse,json,math,importlib.util,collections
from pathlib import Path
import market_engine as me
import quant_model as q

def evaluate_model(name,rows,train,validation,test):
    import numpy as np
    x,y=me.matrix(train);vx,vy=me.matrix(validation);tx,ty=me.matrix(test)
    if name in ('xgboost','lightgbm','catboost'):
        if importlib.util.find_spec(name) is None:return {'status':'dependency_unavailable','package':name}
        if name=='xgboost':
            from xgboost import XGBClassifier
            model=XGBClassifier(n_estimators=100,max_depth=3,learning_rate=.06,subsample=.8,colsample_bytree=.8,n_jobs=2,random_state=42,eval_metric='logloss')
        elif name=='lightgbm':
            from lightgbm import LGBMClassifier
            model=LGBMClassifier(n_estimators=100,num_leaves=15,max_depth=4,learning_rate=.06,verbosity=-1,n_jobs=2,random_state=42)
        else:
            from catboost import CatBoostClassifier
            model=CatBoostClassifier(iterations=100,depth=4,learning_rate=.06,verbose=False,thread_count=2,random_seed=42,allow_writing_files=False)
        model.fit(x,y);vp=model.predict_proba(vx)[:,1].tolist();tp=model.predict_proba(tx)[:,1].tolist()
    else:
        if importlib.util.find_spec('torch') is None:return {'status':'dependency_unavailable','package':'torch'}
        import torch
        from torch import nn
        torch.manual_seed(42);torch.set_num_threads(2)
        # Sequence windows include only the current feature observation and earlier observations of the same symbol.
        history=collections.defaultdict(list);sequences={};window=12
        for r in sorted(rows,key=lambda a:(a['feature_date'],a['symbol'])):
            h=history[r['symbol']];h.append(r['x']);h=h[-window:];history[r['symbol']]=h
            sequences[(r['symbol'],r['feature_date'])]=[h[0]]*(window-len(h))+h
        mean=x.mean(axis=0);sd=np.maximum(x.std(axis=0),1e-8)
        def seq(rr):return torch.from_numpy(np.clip((np.array([sequences[(r['symbol'],r['feature_date'])] for r in rr])-mean)/sd,-6,6).astype('float32'))
        xx,vv,tt=seq(train),seq(validation),seq(test);yy=torch.from_numpy(y.astype('float32'))
        class Sequence(nn.Module):
            def __init__(self):
                super().__init__();n=x.shape[1];self.proj=nn.Linear(n,24);self.var_gate=nn.Linear(n,n);self.lstm=nn.LSTM(24,24,batch_first=True);self.attn=nn.MultiheadAttention(24,4,batch_first=True);self.gate=nn.Linear(24,24);self.norm=nn.LayerNorm(24);self.final=nn.Linear(24,1)
            def forward(self,z):
                if name=='temporal_attention':z=z*torch.sigmoid(self.var_gate(z))
                p=torch.tanh(self.proj(z));h,_=self.lstm(p)
                if name=='temporal_attention':
                    # Last-token query sees only historical input within the window; gated fusion.
                    a,_=self.attn(h[:,-1:,:],h,h,need_weights=False);last=h[:,-1,:];v=self.norm(last+torch.sigmoid(self.gate(last))*a[:,0,:])
                else:v=h[:,-1,:]
                return self.final(v).squeeze(-1)
        net=Sequence();opt=torch.optim.AdamW(net.parameters(),lr=.002,weight_decay=.01);loss=nn.BCEWithLogitsLoss();best=None;bestloss=float('inf');gen=torch.Generator().manual_seed(42)
        for epoch in range(10):
            net.train()
            for i in torch.randperm(len(xx),generator=gen).split(256):
                opt.zero_grad();l=loss(net(xx[i]),yy[i]);l.backward();torch.nn.utils.clip_grad_norm_(net.parameters(),1.0);opt.step()
            net.eval()
            with torch.no_grad():val=float(loss(net(vv),torch.from_numpy(vy.astype('float32'))))
            if val<bestloss:bestloss=val;best={k:v.detach().clone() for k,v in net.state_dict().items()}
        net.load_state_dict(best);net.eval()
        with torch.no_grad():vp=torch.sigmoid(net(vv)).tolist();tp=torch.sigmoid(net(tt)).tolist()
    opts=[]
    for t in (.45,.475,.5,.525,.55):
        m=me.metric(validation,vp,t);opts.append(((m['balanced_accuracy'] or 0,m['accuracy']),t,m))
    _,t,vm=max(opts,key=lambda x:x[0]);return {'status':'tested','threshold':t,'validation':vm,'holdout':me.metric(test,tp,t),'note':'Retrospective experiment; not chosen or deployed by holdout performance.'}

def run(files,names,year):
    rows,_,prov,_=me.panel(files);rows=[r for r in rows if r['date']>='2017-01-01'];tr=[r for r in rows if r['date']<f'{year-1}-01-01'];va=[r for r in rows if f'{year-1}-01-01'<=r['feature_date'] and r['date']<f'{year}-01-01'];te=[r for r in rows if f'{year}-01-01'<=r['feature_date'] and r['date']<f'{year+1}-01-01'];
    if min(len(tr),len(va),len(te))<100:raise ValueError('Insufficient chronological examples')
    result={}
    for n in names:
        try:result[n]=evaluate_model(n,rows,tr,va,te)
        except Exception as e:result[n]={'status':'error','reason':f'{type(e).__name__}: {e}'}
    return {'train':len(tr),'validation':len(va),'holdout':len(te),'year':year,'models':result,'warning':'All model scores are retrospective, not guaranteed profit; temporal_attention is a compact TFT-inspired experiment, not full Temporal Fusion Transformer. Missing dependencies are not tested.'}
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('files',nargs='+');p.add_argument('--models',nargs='+',choices=['xgboost','lightgbm','catboost','lstm','temporal_attention'],default=['xgboost','lightgbm','catboost','lstm','temporal_attention']);p.add_argument('--year',type=int,default=2026);a=p.parse_args();print(json.dumps(run(a.files,a.models,a.year),indent=2,allow_nan=False))
