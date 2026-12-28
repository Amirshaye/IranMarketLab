"""Convert independently acquired market-data-warehouse Parquet files. Optional pyarrow only; no API keys."""
import argparse,csv,hashlib
from pathlib import Path

def convert(src,dst):
    import pyarrow.parquet as pq
    tab=pq.read_table(src,columns=['date','open','high','low','adjClose','volume','yesterday','close','value','count']).to_pydict()
    dst=Path(dst);dst.parent.mkdir(parents=True,exist_ok=True)
    with dst.open('w',encoding='utf-8',newline='') as f:
        w=csv.writer(f);w.writerow(['date','open','high','low','close','volume','prev_close','last','value','count'])
        for i,d in enumerate(tab['date']):
            day=d.date() if hasattr(d,'date') else d
            w.writerow([day.isoformat(),*[tab[k][i] for k in ('open','high','low','adjClose','volume','yesterday','close','value','count')]])
    print('SHA256 source',hashlib.sha256(Path(src).read_bytes()).hexdigest())
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('source');p.add_argument('output');a=p.parse_args();convert(a.source,a.output)
