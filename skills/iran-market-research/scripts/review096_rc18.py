"""Inspect the RC18 research replay locally. Python standard library only."""
import argparse,hashlib,json,math,sys
from pathlib import Path

SOURCE=Path(__file__).resolve().parents[1]/'references'/'validation-096-rc18.json'
OBJECT_ID='a91eb58f1ae8def21d15fa40cfc61b3d8b8d59aa'
KEYS=('base','combined','temporal','temporal_stress')

def require(ok,why):
    if not ok:raise ValueError(why)

def inspect_book(b):
    rows=b['closed_trades']
    pnl=[row['pnl'] for row in rows]
    require(len(rows)==b['metrics']['book']['completed'] and
            len(rows)==sum(b['book_exits'].values()),'Closed trade count differs')
    require(all(math.isfinite(x) for x in pnl) and
            abs(math.fsum(pnl)-b['closed_book_irr'])<=(len(rows)+1)*.00501,'Closed cash mismatch')
    worst=min(pnl,default=None)
    require(b['worst_closed_irr']==worst,'Wrong minimum trade')
    gross=-sum(min(v,0.) for v in pnl)
    # Sensitivity only. No deletion from the official score.
    return dict(closed=len(pnl),closed_irr=b['closed_book_irr'],worst_irr=worst,
                largest_loss_fraction=max(0.,-worst)/gross if gross else None,
                positive_after_every_single_omission=len(pnl)>1 and math.fsum(pnl)-max(pnl)>0,
                pending=b['book_stats']['pending'],exit_waits=b['book_stats']['wait'])

def verify(r):
    require(r['version']=='0.9.6-rc18' and r['reference']=='0.9.2' and
            r['decision']=='ABSTAIN' and r['promoted'] is False and
            r['historical_holdout_reused'] is True,'Wrong experiment')
    snap=r['snapshot']
    require(snap['ids']==sum(snap['counts'].values())==sum(r['coverage'].values())==799
            and r['latest_input']['post_close'] is True
            and all(snap[k]==r['latest_input'][k] for k in ('revision','as_of','sha256_csv','ids'))
            and all(all(q.values()) for q in r['prefix'].values()),'Missing observations or prefix')
    ref=r['baseline']
    checks={}
    reports={}
    for name in ('baseline','rc17','rc18'):
        m=r[name]
        require(m['strict_entries']==0 and m['sessions']==ref['sessions']
                and m['metrics']['mc']['paths']==100000 and
                all(m['mc_stress'][k]['paths']==100000 for k in ('2023','2025')),'Simulation mismatch')
        for k in KEYS:
            v=m['metrics'][k]
            require(math.isfinite(v['return']) and v['return']>-1 and -1<v['drawdown']<=0,'Invalid metrics')
        reports[name]=dict(periods={k:[m['metrics'][k]['return'],m['metrics'][k]['drawdown']] for k in KEYS},
                           stress_loss_share=m['mc_stress']['2023']['loss_share'])
        if name=='baseline':continue
        reports[name]['book']=inspect_book(m)
        years=list(m['annual'].values())
        require(len(years)==4 and sum(t['days'] for t in years)==m['sessions'] and
                abs(sum(t['days']*t['mean_bp'] for t in years)/m['sessions']-
                    m['paired']['mean_daily_excess_bp'])<1e-8,'Paired period mismatch')
        reports[name]['annual_bp']=m['annual']
        reports[name]['interval95_bp']=m['paired']['interval95_bp']
    candidate=r['rc18']
    for label,case in [('holdout','temporal'),('stress','temporal_stress')]:
        a=ref['metrics'][case];b=candidate['metrics'][case]
        checks[label+'_gain']=b['return']>a['return']
        checks[label+'_risk']=b['drawdown']>=a['drawdown']
    evidence=r['independent_evidence']
    require(evidence['accepted'] is False and evidence['verified_fills']==0
            and r['prospective']['verified_fills']==0,'Unreviewed forward claim')
    events=r['original_actions']
    checks.update(paired_positive=candidate['paired']['interval95_bp'][0]>0,
                  book_positive=candidate['closed_book_irr']>0,independent_forward=evidence['accepted'],
                  original_action_complete=events['events']>0 and events['documented']==events['events'])
    require(checks==candidate['checks']==r['checks'],'Gate mismatch')
    return dict(version=r['version'],decision=r['decision'],as_of=snap['as_of'],session_counts=snap['counts'],
                checks=checks,passed=sum(checks.values()),documented=events['documented'],
                events=events['events'],historical_holdout_reused=True,models=reports)

def review(path=SOURCE):
    raw=Path(path).read_bytes().replace(b'\r\n',b'\n')
    header=('blob %d\0'%len(raw)).encode()
    require(hashlib.sha1(header+raw,usedforsecurity=False).hexdigest()==OBJECT_ID,'Changed RC18 report')
    return verify(json.loads(raw))

def persian(result):
    rows=['گزارش پژوهشی RC18 — پرهیز از معامله (ABSTAIN)',
          f"تاریخ داده {result['as_of']} | {result['passed']} معیار از 8 معیار تأیید شد.",
          'بازده تجمعی و اندازهٔ افت سرمایه در بازپخش تاریخی']
    for label,key in [('عادی از 2025','temporal'),('بحرانی از 2025','temporal_stress'),
                      ('عادی از 2023','base'),('بحرانی از 2023','combined')]:
        rows.append(label)
        for tag,name in [('0.9.2','baseline'),('RC17','rc17'),('RC18','rc18')]:
            gain,dd=result['models'][name]['periods'][key]
            rows.append(f'{tag} | بازده {gain:.2%} | افت {-dd:.2%}')
    b=result['models']['rc18']['book']
    lo,hi=result['models']['rc18']['interval95_bp']
    counts=result['session_counts']
    rows.extend([f"از 799 شناسه، {counts['priced']} معاملهٔ معتبر در روز جاری، {counts['older_day']} سابقهٔ قدیمی‌تر و {counts.get('invalid_trade',0)} رکورد نامعتبر داشتند.",
                 f"{b['closed']} موقعیت بسته شد. خالص شبیه‌سازی دفتر سفارش {b['closed_irr']:,.2f} ریال.",
                 f"تعداد خروج‌های معطل در پایان دوره {b['pending']} بود.",
                 f"بازهٔ 95 درصدی اختلاف روزانه از {lo:.3f} تا {hi:.3f} واحد پایه است و صفر را در بر می‌گیرد.",
                 f"تعداد موارد مستند به اصل سند {result['documented']} از {result['events']} است.",
                 "اجرای مستقل تأیید نشده است. دوره‌های قبلی دوباره استفاده شده‌اند."])
    return '\n'.join(rows).translate(str.maketrans('0123456789%,.', '۰۱۲۳۴۵۶۷۸۹٪٬٫'))

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--fa',action='store_true',help='Persian summary')
    args=parser.parse_args()
    result=review()
    if hasattr(sys.stdout,'reconfigure'):sys.stdout.reconfigure(encoding='utf-8')
    print(persian(result) if args.fa else json.dumps(result,ensure_ascii=False,indent=2))
