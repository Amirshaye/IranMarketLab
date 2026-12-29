"""Verified price and retail inputs. No account, broker, credentials or remote model."""
from __future__ import annotations
import hashlib
from collections import Counter
from contextlib import closing
from pathlib import Path
from zipfile import ZipFile
import json
import numpy as np
import archive
import evidence
from market_panel import read_db

REVISION='5ec8740282d1113956e4c82c2c515c56394a0446'
DIGEST='d00757248543d57fc83cfe4a7c47b158fed864a5cda160ce4813c011394aa340'
BEGIN='2015-01-01'
CLOSE_SHA='97a8082b49b4bda68018d8be7bf06a7b93012697da22d7a323c47de82e938aaf'
NEW_DIGEST='7665b81d4c92e0f5ebe06abeb284ca7ffdc1c3e61b57f23a62f38c984084e3ee'
END_DIGEST='499f35eea9c56733a22aa021fb4de8f2882f12a56e90dc8cdd3111fabf9db599'
MANIFESTS={
    END_DIGEST:('9cf1bc183f28f4e0168609b2040d0a41b8821af5','29374789ec22ea9f948537de4c129503f720ff876b8c1e3d55a5360de06d95d7'),
    NEW_DIGEST:('5078a46e6ccfa9e32e85ad2aece88bdace2e573f','7c8e4151110da6f480c80d959551ae0a274ae856e83c445f3fb70929ff6df685'),
    DIGEST:(REVISION,'016699186d861655526d46efe132ad6cc7c09fcf567c0b488687e388e7198762'),
    CLOSE_SHA:(evidence.REV,'a18d2db906d213f4f888b2f23a3d7a7980dcc54c0c8fa33d276bc2fb5eb72270')
}


def pinned(path,expected):
    # A GitHub commit ZIP can have a different top folder and timestamps from a branch ZIP.
    if archive.digest(path)==expected:
        return True
    commit,manifest=MANIFESTS[expected]
    h=hashlib.sha256()
    with ZipFile(path) as z:
        if z.comment.decode()!=commit or sum(i.file_size for i in z.infolist())>2_000_000_000:
            return False
        prefix=z.namelist()[0].split('/')[0]+'/'
        for inf in sorted(z.infolist(),key=lambda i:i.filename):
            if not inf.filename.startswith(prefix) or inf.file_size>30_000_000:
                return False
            if not inf.is_dir():
                h.update(inf.filename[len(prefix):].encode()+bytes([0])+hashlib.sha256(z.read(inf)).digest())
    return h.hexdigest()==manifest


def retail(buy,sell,nb,ns,volume):
    buy,sell,nb,ns,volume=map(float,(buy,sell,nb,ns,volume))
    if not (0 <= buy <= volume and 0 <= sell <= volume and volume>0 and
            0 <= nb <= buy and 0 <= ns <= sell and bool(nb)==bool(buy) and bool(ns)==bool(sell)):
        raise ValueError('Unreconciled retail volume')
    return ((buy-sell)/volume, np.log((buy/nb)/(sell/ns)) if nb and ns else np.nan)


def build(sqlite,close_zip,latest_zip,workers=3,*,refresh=False):
    expected=NEW_DIGEST if refresh else DIGEST
    if not pinned(latest_zip,expected) or not pinned(close_zip,CLOSE_SHA):
        raise ValueError('Refresh checksum mismatch')
    with ZipFile(latest_zip) as z:
        if z.comment.decode()!=MANIFESTS[expected][0]:
            raise ValueError('Unexpected refresh')
    p=read_db(sqlite,start=BEGIN)
    if len(p.ids)!=799:
        raise ValueError('Incomplete universe')
    books=evidence.process(latest_zip,p.ids,'2026-10-03',workers)
    p,details=evidence.extend(p,close_zip,books,latest_zip)
    p.stats['history_refresh']=MANIFESTS[expected][0]
    rates=np.full((*p.bars.shape[:2],2),np.nan,np.float32)
    idx={d:i for i,d in enumerate(p.days)}
    codes={c:j for j,c in enumerate(p.ids)}
    count=Counter()
    def put(i,j,r,source):
        try:
            rates[i,j]=retail(*r,p.bars[i,j,6])
            count[source]+=1
        except (ValueError,TypeError,ZeroDivisionError):
            count['rejected_'+source]+=1
    with closing(archive.connect(sqlite)) as db:
        for code,day,*r in db.execute('SELECT ins_code,date,buy_i_volume,sell_i_volume,buy_i_count,sell_i_count FROM client_types WHERE date>=?',(BEGIN,)):
            j=codes.get(str(code))
            if j is None or day not in idx:
                continue
            i=idx[day]
            if np.isfinite(rates[i,j,0]):
                raise ValueError('Duplicate client type')
            put(i,j,r,'client_types')
    for d,items in books.items():
        if d not in idx:
            continue
        i=idx[d]
        for c,r in items.pop('flows').items():
            j=codes[c]
            if not np.isfinite(rates[i,j,0]) and items['bars'][c][1][6]==p.bars[i,j,6]:
                put(i,j,r,'archive')
    p.stats['retail_rows']=dict(count)
    return p,rates,books,details
