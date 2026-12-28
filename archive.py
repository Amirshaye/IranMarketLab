"""Read-only full-universe archive adapter. No credentials. Check the source schema, do not infer price basis."""
from __future__ import annotations
import argparse,csv,hashlib,json,sqlite3,re
from datetime import date,datetime
from pathlib import Path

def digest(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''): h.update(b)
    return h.hexdigest()

def connect(path):
    p=Path(path).resolve(strict=True)
    return sqlite3.connect(p.as_uri()+'?mode=ro',uri=True)

def identifier(s):
    if not re.fullmatch(r'[A-Za-z_][A-Za-z_0-9]*',s):raise ValueError('Unsafe column/table name')
    return '"'+s+'"'

def schema(db):
    tables=[r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
    return {t:[r[1] for r in db.execute(f'PRAGMA table_info({identifier(t)})')] for t in tables if re.fullmatch(r'[A-Za-z_][A-Za-z_0-9]*',t)}

# Mapping only accepts explicit known raw-price semantic aliases. If ambiguous, supply mapping JSON.
ALIASES={'code':('ins_code','insCode','inscode'),'date':('date','d_even','dEven'),'open':('open','price_first','priceFirst'),'high':('high','price_max','priceMax'),'low':('low','price_min','priceMin'),'close':('p_closing','pClosing','closing_price','close'), 'last':('last','last_price','p_dr_cot_val','pDrCotVal','last_trade_price'), 'prev_close':('yesterday','price_yesterday','priceYesterday','prev_close','previous_close'),'volume':('volume','q_tot_tran_5j','qTotTran5J'),'value':('value','trade_value','q_tot_cap'),'count':('count','trade_count','z_tot_tran')}
REQUIRED=('code','date','open','high','low','close','last','prev_close','volume')
def map_columns(columns,explicit=None):
    result={}
    for k,names in ALIASES.items():
        matches=[x for x in names if x in columns]; v=(explicit or {}).get(k)
        if v is not None:
            if v not in columns:raise ValueError('Unknown mapped column '+v)
            result[k]=v
        elif len(matches)==1:result[k]=matches[0]
        elif k in REQUIRED:raise ValueError(f'Provide explicit column mapping for {k}: {matches}')
    if len(set(result.values()))!=len(result):raise ValueError('Mapped columns must be distinct')
    return result

def iso(value):
    v=str(value)
    if re.fullmatch(r'\d{8}',v):return datetime.strptime(v,'%Y%m%d').date().isoformat()
    return date.fromisoformat(v[:10]).isoformat()

def export(path,dest,*,codes=None,all_instruments=False,mapping=None,expected_sha256=None,start='2000-01-01',end='2100-01-01'):
    if not codes and not all_instruments:raise ValueError('Specify verified equity codes or explicitly export mixed universe')
    start=date.fromisoformat(start).isoformat(); end=date.fromisoformat(end).isoformat()
    if start>end:raise ValueError('Invalid dates')
    sha=digest(path)
    if expected_sha256 and sha.lower()!=expected_sha256.lower():raise ValueError('Archive SHA256 mismatch')
    dest=Path(dest);dest.mkdir(parents=True,exist_ok=True)
    with connect(path) as db:
        if db.execute('PRAGMA quick_check').fetchone()[0]!='ok':raise ValueError('Database integrity failed')
        sc=schema(db)
        if 'daily_prices' not in sc:raise ValueError('daily_prices missing')
        mp=map_columns(sc['daily_prices'],mapping); cols=list(mp); names=','.join(identifier(mp[k]) for k in cols)
        codecol=identifier(mp['code']); datecol=identifier(mp['date']); query=f'SELECT {names} FROM daily_prices ORDER BY {codecol},{datecol}'
        wanted=set(str(x) for x in codes or []); handle=None; writer=None; previous=None; counts={};invalid=0
        try:
            for row in db.execute(query):
                item=dict(zip(cols,row)); code=str(item.pop('code'))
                if wanted and code not in wanted:continue
                if not code.isdecimal():invalid+=1;continue
                try:day=iso(item['date'])
                except ValueError:invalid+=1;continue
                if not start<=day<=end:continue
                item['date']=day
                if code!=previous:
                    if handle:handle.close()
                    previous=code;handle=(dest/(code+'.csv')).open('w',encoding='utf-8',newline='');writer=csv.DictWriter(handle,fieldnames=[k for k in cols if k!='code']);writer.writeheader()
                writer.writerow(item);counts[code]=counts.get(code,0)+1
        finally:
            if handle:handle.close()
    report={'source':'tehran-stocks SQLite archive; verify independently','sha256':sha,'schema_mapping':mp,'symbols':len(counts),'rows':sum(counts.values()),'per_code':counts,'invalid_date_or_code':invalid,'start':start,'end':end,'universe':'mixed instruments; filter before equity research' if all_instruments else 'explicit user-selected codes','warning':'Source raw field semantics must be verified; export is not a live feed. No raw archive redistributed.'}
    (dest/'archive-provenance.json').write_text(json.dumps(report,indent=2),encoding='utf-8');return report

def decompress(src,dst,compressed_sha,sqlite_sha):
    if digest(src)!=compressed_sha.lower():raise ValueError('Compressed archive hash mismatch; never use partial download')
    try:from compression import zstd
    except ImportError:import zstandard as zstd
    src=Path(src); dst=Path(dst);tmp=dst.with_suffix(dst.suffix+'.partial')
    with zstd.open(src,'rb') as f,tmp.open('wb') as out:
        n=0
        for chunk in iter(lambda:f.read(1024*1024),b''):
            n+=len(chunk)
            if n>5*1024**3:raise ValueError('Decompressed archive exceeds 5 GiB')
            out.write(chunk)
    if digest(tmp)!=sqlite_sha.lower():raise ValueError('SQLite archive hash mismatch')
    with connect(tmp) as db:
        if db.execute('PRAGMA quick_check').fetchone()[0]!='ok':raise ValueError('SQLite integrity check failed')
    tmp.replace(dst); return {'file':str(dst),'sha256':sqlite_sha,'bytes':n}

def main():
    p=argparse.ArgumentParser(description=__doc__);s=p.add_subparsers(dest='cmd',required=True)
    i=s.add_parser('inspect');i.add_argument('db')
    d=s.add_parser('decompress');d.add_argument('source');d.add_argument('destination');d.add_argument('--compressed-sha',required=True);d.add_argument('--sqlite-sha',required=True)
    x=s.add_parser('export');x.add_argument('db');x.add_argument('dest');x.add_argument('--codes',nargs='+');x.add_argument('--all-instruments',action='store_true');x.add_argument('--mapping');x.add_argument('--sha256');x.add_argument('--start',default='2000-01-01');x.add_argument('--end',default='2100-01-01')
    a=p.parse_args()
    if a.cmd=='inspect':
        with connect(a.db) as db:result=schema(db)
    elif a.cmd=='decompress':result=decompress(a.source,a.destination,a.compressed_sha,a.sqlite_sha)
    else:result=export(a.db,a.dest,codes=a.codes,all_instruments=a.all_instruments,mapping=json.loads(Path(a.mapping).read_text(encoding='utf-8-sig')) if a.mapping else None,expected_sha256=a.sha256,start=a.start,end=a.end)
    print(json.dumps(result,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
