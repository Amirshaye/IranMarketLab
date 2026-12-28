"""Read-only adapter for the Tehran Stocks daily archive. No credentials."""
from __future__ import annotations
from collections import Counter, defaultdict
from contextlib import closing
from dataclasses import dataclass
from datetime import date
from pathlib import Path
import re
import numpy as np
import archive

COMPRESSED_SHA = 'b3dd903c31670ac2d74ab3e4899a7aa67da56868c77115987fbd823a80ba80fd'
SQLITE_SHA = '5baf6e5341248bfde6a0e1b6d92fc1c6dd8e54d40602121886096003566d9e16'
SOURCE = 'https://github.com/ghodsizadeh/tehran-stocks/releases/tag/data-latest'
BOARDS = {'IRO1': ('TSE', '1'), 'IRO3': ('IFB3', '2'),
          'IRO5': ('IFB5', '2'), 'IRO7': ('IFB_BASE', '4')}
FIELDS = ('open','high','low','close','last','prev_close','volume')


def classify(ins):
    code, symbol, name, isin, secondary, flow, sector = ins
    key = str(isin or '').strip().upper()
    other = str(secondary or '').strip().upper()
    if not str(code).isascii() or not str(code).isdecimal() or not str(symbol or '').strip():
        return 'bad_identity'
    if key[:4] not in BOARDS:
        return 'other_instrument'
    # The pinned snapshot uses empty instrument_id for EVERY row.
    # Only the primary board suffix, including the observed 0011 variant.
    if not re.fullmatch(r'IRO[1357][A-Z0-9]{4}00[01]1', key):
        return 'secondary_board_or_unknown_suffix'
    if other and other != key:
        return 'conflicting_id'
    if str(flow) != BOARDS[key[:4]][1]:
        return 'inconsistent_flow'
    if re.search(r'^(?:حق\s*تقدم|صندوق\s|اوراق\s|اختیار\s)', str(name).strip()):
        return 'non_share_name'
    return 'equity_candidate'


@dataclass
class Panel:
    days: np.ndarray
    bars: np.ndarray
    ids: list
    sectors: list
    names: list
    boards: list
    stats: dict
    events: dict | None = None


def clean(a):
    o,h,l,c,last,ref,v = a.T
    return (np.isfinite(a).all(axis=1) & (l > 0) & (c > 0) & (ref > 0) &
            (v > 0) & (l <= o) & (o <= h) & (l <= last) & (last <= h))


def read_db(path, start='2001-01-01', end='2026-12-15', sha=SQLITE_SHA):
    if date.fromisoformat(start) > date.fromisoformat(end):
        raise ValueError('Bad dates')
    digest = archive.digest(path)
    if not sha or digest != sha.lower():
        raise ValueError('SQLite SHA mismatch')
    with closing(archive.connect(path)) as db:
        if db.execute('PRAGMA quick_check').fetchone()[0] != 'ok':
            raise ValueError('SQLite integrity failed')
        sc = archive.schema(db)
        meta = list(db.execute('SELECT ins_code,symbol,name,isin,instrument_id,flow,sector_code '
                               'FROM instruments ORDER BY ins_code'))
        classes = Counter(map(classify,meta))
        chosen = [r for r in meta if classify(r)=='equity_candidate']
        if not chosen or any(len({r[i] for r in chosen}) != len(chosen) for i in (0,3)):
            raise ValueError('No distinct ordinary-equity identities')
        codes = [str(r[0]) for r in chosen]
        names = [r[1] for r in chosen]
        boards = [BOARDS[r[3][:4]][0] for r in chosen]
        sectors = [str(r[6] or 'unknown') for r in chosen]
        mp = archive.map_columns(sc['daily_prices'])
        ident = lambda k: archive.identifier(mp[k])
        fields = ','.join(map(ident,('date',)+FIELDS))
        col = ident('date')
        sql = (f'SELECT {fields} FROM daily_prices WHERE {ident("code")}=? '
               f'AND {col} BETWEEN ? AND ? ORDER BY {col}')
        calendar = [r[0] for r in db.execute(f'SELECT DISTINCT {col} FROM daily_prices '
                    f'WHERE {col} BETWEEN ? AND ? ORDER BY {col}',(start,end))]
        if not calendar or any(date.fromisoformat(s).isoformat()!=s for s in calendar):
            raise ValueError('No ISO calendar')
        loc = {day:i for i,day in enumerate(calendar)}
        bars = np.full((len(calendar),len(codes),7),np.nan,np.float64)
        counts = Counter()
        for j,code in enumerate(codes):
            rows = db.execute(sql,(code,start,end)).fetchall()
            if not rows:
                continue
            idx = np.array([loc[r[0]] for r in rows])
            if np.any(np.diff(idx)<=0):
                raise ValueError('Duplicate or unordered observations')
            ar = np.asarray([r[1:] for r in rows],dtype=float)
            valid = clean(ar)
            counts['rows_in_scope'] += len(rows)
            counts['zero_volume_rows'] += int((ar[:,-1]==0).sum())
            counts['invalid_rows_in_window'] += int(((ar[:,-1]!=0)&~valid).sum())
            counts['valid_rows_in_window'] += int(valid.sum())
            bars[idx[valid],j] = ar[valid]
        extra = {t:db.execute('SELECT count(*) FROM '+archive.identifier(t)).fetchone()[0]
                 for t in ('daily_prices','price_adjustments','share_changes') if t in sc}
        events = defaultdict(list)
        if 'price_adjustments' in sc:
            for code,dt,adj,raw in db.execute('SELECT ins_code,date,adjusted_close,unadjusted_close '
                                              'FROM price_adjustments ORDER BY date'):
                events[str(code)].append((dt,adj,raw))
    if digest == SQLITE_SHA and (len(codes)!=799 or len(meta)!=5660 or
                                  extra.get('daily_prices')!=5504212):
        raise ValueError('Pinned archive coverage regression')
    stats = dict(counts,source=SOURCE if digest==SQLITE_SHA else 'custom snapshot',
                 sha256=digest,archive_instruments=len(meta),archive_rows=extra,
                 classification=dict(classes),accepted_candidates=len(codes),
                 boards=dict(Counter(boards)),distinct_names=len(set(names)),
                 missing_secondary_ids=sum(not str(r[4] or '').strip() for r in meta),
                 scope='Snapshot metadata. Historical membership and delisted names not verified.')
    result = panel(calendar,bars,codes,sectors,names,boards,stats)
    result.events = dict(events)
    return result


def panel(calendar,bars,codes,sectors,names,boards,stats):
    active = np.isfinite(bars[:,:,0])
    keep = active.any(axis=1)
    if not keep.any():
        raise ValueError('No eligible price data')
    days = np.array(calendar)[keep]
    stats.update(priced_candidates=int(active.any(axis=0).sum()),sessions=len(days),
                 actual_first_day=str(days[0]),actual_last_day=str(days[-1]),
                 median_traded_per_day=float(np.median(active[keep].sum(axis=1))),
                 yearly_traded_unique={str(y):int(active[keep][np.char.startswith(days,str(y))].any(axis=0).sum())
                    for y in range(int(days[0][:4]),int(days[-1][:4])+1)})
    return Panel(days,bars[keep],codes,sectors,names,boards,stats)


def read_csv(files):
    import quant_model as q
    names = [Path(f).name.split('.')[0] for f in files]
    if len(set(names))!=len(names):
        raise ValueError('Repeated names')
    data = {}
    invalid = 0
    for j,f in enumerate(files):
        rows,bad = q.load(f)
        invalid += bad
        for dt,o,h,l,c,v,ref,last in rows:
            bar = np.array([[o,h,l,c,last,ref,v]],float)
            if not clean(bar)[0]:
                invalid += 1
                continue
            if str(dt) not in data:
                data[str(dt)] = np.full((len(names),7),np.nan)
            if np.isfinite(data[str(dt)][j,0]):
                raise ValueError('Repeated date')
            data[str(dt)][j] = bar[0]
    days = sorted(data)
    stats = dict(source='user CSV subset',scope='No market coverage claim',
                 valid_rows_in_window=sum(int(np.isfinite(d[:,0]).sum()) for d in data.values()),
                 invalid_rows_in_window=invalid,sha256_inputs={Path(f).name:archive.digest(f) for f in files})
    return panel(days,np.stack([data[d] for d in days]),names,['unknown']*len(names),
                 names,['unknown']*len(names),stats)
