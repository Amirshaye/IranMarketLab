"""Optional verification of public reporting coverage. No trading inputs."""
import json,sqlite3,sys,hashlib,time
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import build_opener,HTTPRedirectHandler,Request
from urllib.error import HTTPError
from evidence import notices
from contextlib import closing

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args):return None

def probe(path):
    letters=notices(path/'latest.zip')
    result=[]
    for symbol,items in letters.items():
        for r in items:
            if str(r['tracing']) not in ('1658244','1659567','1656177'):continue
            u=urlsplit(r['url'])
            if u.scheme!='https' or u.netloc not in ('codal.ir','www.codal.ir') or not u.path.startswith('/Reports/'):continue
            item=dict(symbol=symbol,tracing=r['tracing'],status='unavailable')
            result.append(item)
            try:
                with build_opener(NoRedirect()).open(Request(r['url']),timeout=10) as response:
                    data=response.read(12_000_001)
                    if len(data)<=12_000_000:
                        item.update(status='received_unreviewed',size=len(data),sha=hashlib.sha256(data).hexdigest())
            except HTTPError as e:
                item['status']=str(e.code)
                if e.code in (403,429):return result
            except OSError as e:item['status']=str(e)[:120]
            if len(result)>=3:return result
            time.sleep(2)
    return result

def inspect(folder):
    with closing(sqlite3.connect((folder/'tse.sqlite').resolve().as_uri()+'?mode=ro',uri=True)) as db:
        data={}
        for sym in ['ونیکی','خراسان','سفارس','شبندر','حفارس']:
            codes=db.execute('SELECT ins_code FROM instruments WHERE symbol=?',(sym,)).fetchall()
            for code, in codes:
                data[sym+str(code)]=[db.execute('SELECT date,old_shares,new_shares FROM share_changes WHERE ins_code=? AND date>=? ORDER BY date',(code,'2024-01-01')).fetchall()[:12],db.execute('SELECT date,unadjusted_close,adjusted_close FROM price_adjustments WHERE ins_code=? AND date>=? ORDER BY date',(code,'2024-01-01')).fetchall()[:12]]
        tables=[v[0] for v in db.execute("SELECT name FROM sqlite_master WHERE type='table'")]
    print('RESULT098 '+json.dumps(dict(data=data,tables=tables,probe=probe(folder)),ensure_ascii=False))
if __name__=='__main__':inspect(Path(sys.argv[1]))
