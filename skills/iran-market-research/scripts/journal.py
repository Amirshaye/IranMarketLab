"""Local append-only research forecast journal and later observed direction evaluation."""
import argparse,hashlib,json,sqlite3,math
from datetime import date,datetime,timezone
from pathlib import Path
import quant_model as q

def add(dbpath,symbol,feature_date,score,threshold,model_hash,mode='paper'):
    day=date.fromisoformat(feature_date);now=datetime.now(timezone.utc)
    if day>now.date():raise ValueError('Future feature date')
    if not symbol or any(not math.isfinite(x) or not 0<=x<=1 for x in (score,threshold)):raise ValueError('Invalid score')
    if len(model_hash)!=64 or any(c not in '0123456789abcdef' for c in model_hash.lower()):raise ValueError('Require model SHA256')
    if mode not in ('paper','historical'):raise ValueError('Invalid mode')
    if mode=='paper' and (now.date()-day).days>7:raise ValueError('Paper entry requires recent feature date')
    key=hashlib.sha256(json.dumps([symbol,feature_date,model_hash,mode],sort_keys=True).encode()).hexdigest()
    with sqlite3.connect(dbpath) as db:
        db.execute('CREATE TABLE IF NOT EXISTS forecasts(id TEXT PRIMARY KEY, symbol TEXT, feature_date TEXT, created_utc TEXT, score REAL, threshold REAL, model_hash TEXT, mode TEXT)')
        db.execute('INSERT INTO forecasts VALUES(?,?,?,?,?,?,?,?)',(key,symbol,feature_date,now.isoformat(),score,threshold,model_hash,mode))
    return {'id':key,'mode':mode,'created_utc':now.isoformat(),'warning':'Paper observation only; no order placed.'}

def evaluate(dbpath,files,as_of):
    cutoff=date.fromisoformat(as_of);lookup={Path(f).name.split('.')[0]:q.load(f)[0] for f in files};results=[];pending=0
    with sqlite3.connect(Path(dbpath).resolve().as_uri()+'?mode=ro',uri=True) as db:
        for key,symbol,fd,ct,p,t,m,mode in db.execute('SELECT * FROM forecasts ORDER BY feature_date,symbol'):
            nextbar=next((x for x in lookup.get(symbol,[]) if date.fromisoformat(fd)<x[0]<=cutoff and x[5]>0),None)
            if nextbar is None:pending+=1;continue
            # A paper prediction made after the target session cannot count as prospective evidence.
            created=datetime.fromisoformat(ct);eligible=mode=='paper' and created.date()<=date.fromisoformat(fd)
            results.append({'id':key,'symbol':symbol,'target_date':str(nextbar[0]),'actual':int(nextbar[4]>nextbar[6]),'predicted':int(p>=t),'score':p,'mode':mode,'prospective_eligible':eligible})
    prospective=[r for r in results if r['prospective_eligible']]
    return {'as_of':as_of,'evaluated':len(results),'pending':pending,'prospective':q.scores([r['actual'] for r in prospective],[r['predicted'] for r in prospective],[r['score'] for r in prospective]),'all_diagnostic':q.scores([r['actual'] for r in results],[r['predicted'] for r in results],[r['score'] for r in results]),'results':results,'warning':'Historical/late entries excluded from prospective metrics; no actual trades or profitability.'}

def main():
    p=argparse.ArgumentParser(description=__doc__);s=p.add_subparsers(dest='cmd',required=True);a=s.add_parser('add');a.add_argument('db');a.add_argument('symbol');a.add_argument('feature_date');a.add_argument('score',type=float);a.add_argument('threshold',type=float);a.add_argument('model_hash');a.add_argument('--mode',choices=('paper','historical'),default='paper');e=s.add_parser('evaluate');e.add_argument('db');e.add_argument('files',nargs='+');e.add_argument('--as-of',required=True);v=p.parse_args();obj=add(v.db,v.symbol,v.feature_date,v.score,v.threshold,v.model_hash,v.mode) if v.cmd=='add' else evaluate(v.db,v.files,v.as_of);print(json.dumps(obj,indent=2,allow_nan=False))
if __name__=='__main__':main()
