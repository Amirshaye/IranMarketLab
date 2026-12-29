"""Package validated research results. Fails closed if any audit is incomplete."""
import json,shutil,hashlib,subprocess
from pathlib import Path
from zipfile import ZipFile,ZIP_DEFLATED
from review090 import review

root=Path(__file__).parent.resolve()
results=root/'results'
report=results/'market-report-v0.9.1.json'
r=json.loads(report.read_text(encoding='utf-8'))
review(report)
assert r['snapshot']['revision']=='72d25de83ffbfe03ce97fce60f93071b1a3a015f'
assert r['sessions']>=896 and r['historical_holdout_reused'] is True
assert len(r['calibration'])==20 and all(x['train_last']<x['calibration_last']<x['test_first'] for x in r['calibration'])
assert len(r['selection'])==12
for version in ('v070','v080','v090'):
    assert sum(r['coverage'][version].values())==799
    assert sum(x[version+'_entries'] for x in r['per_security'])==r['details'][version]['continuous']['entries']
    assert r['details'][version]['continuous']['risk']
    assert r['comparison'][version]['mc']['paths']==100000
snapshot=json.loads((root/'examples/snapshot-audit-v0.9.0.json').read_text(encoding='utf-8'))
assert snapshot['source_revision']==r['snapshot']['revision'] and snapshot['status']==r['snapshot']['counts']
def pct(x):
    return 'نامشخص' if x is None else f'{100*x:.2f}٪'
def row(name,case,key,absolute=False):
    a=[r['comparison'][v][case][key] for v in ('v070','v080','v090')]
    return '| '+name+' | '+' | '.join(pct(abs(x) if absolute and x is not None else x) for x in a)+' |'
lines=['# گزارش پژوهشی IranMarketLab 0.9.1','',
  'آخرین دادهٔ ثبت‌شده ۲۹ دسامبر ۲۰۲۶ ساعت ۱۵:۵۰:۴۶ تهران. تعداد جلسات '+str(r['sessions'])+' و تعداد شناسه‌ها ۷۹۹ است.',
  'در تطبیق مستقل ۷۳۱ شناسه قیمت همان روز داشتند و ۶۸ شناسه قدیمی بودند. یک اصلاح قیمت پایانی برای چکاوه ثبت شد.',
  '', '| معیار | ۰٫۷ | ۰٫۸ | ۰٫۹ |','|---|---:|---:|---:|',
  row('بازده تجمعی','base','return'),row('افت بیشینه','base','drawdown',True),
  row('نرخ برد موقعیت‌های بسته','base','win_rate'),row('بازده فشار ترکیبی','combined','return'),
  row('افت فشار ترکیبی','combined','drawdown',True),row('بازده دفتر سفارش دو مشاهده','strict_book','return'),
  '', '| آزمون زمانی از ۲۰۲۵ | ۰٫۷ | ۰٫۸ | ۰٫۹ |','|---|---:|---:|---:|']
for label,key in [('بازده پایه','return'),('افت بیشینه','drawdown')]:
    lines.append('| '+label+' | '+' | '.join(pct(abs(r['comparison'][v]['holdout']['base'][key]) if key=='drawdown' else r['comparison'][v]['holdout']['base'][key]) for v in ('v070','v080','v090'))+' |')
lines+=['','## محدودیت‌ها','',
  'پیش‌بینی‌های ۱، ۳، ۵، ۱۰ و ۲۰ جلسه‌ای با دادهٔ آموزشی قدیمی‌تر و کالیبراسیون جداگانه محاسبه شده‌اند. انتخاب تنظیمات جدید روی دورهٔ ۲۰۲۳–۲۰۲۴ بود. سال‌های ۲۰۲۵ و ۲۰۲۶ در نسخه‌های قبلی دیده شده‌اند و آزمون آینده‌نگر مستقل نیستند.',
  '۱۰۰ هزار مسیر بازنمونه‌گیری‌شده برای هر مدل با بلوک ۲۰ جلسه و افق ۲۴۰ جلسه محاسبه شد. نتایج به سابقه و فرض‌ها وابسته‌اند.',
  'بازده‌ها اسمی و تجمعی‌اند و سود موقعیت‌های باز را شامل می‌شوند. نبود سفارش قابل اجرا، تأخیر، صف و تغییر قیمت مرجع ممکن است زیان واقعی را بیشتر کند. شواهد مالکیت واقعی، کدبه‌کد و معاملات بلوکی کافی نیستند. اطلاعات شناوری معتبر به همهٔ نمادها نمی‌رسد.',
  'آرشیو CODAL ثانویه به معنی دسترسی کامل به اصل اسناد نیست. تأیید مبالغ اصلی رویدادها: '+str(r['original_actions']['monetary_documents'])+' از '+str(r['original_actions']['events'])+'. دریافت مستقیم جدید با خطای ۴۲۹ مواجه بود.',
  'نتیجهٔ روش فعلی پژوهشی باقی می‌ماند. نسخهٔ ۰٫۹ به‌صورت خودکار جایگزین ۰٫۸ نمی‌شود. هیچ معاملهٔ واقعی یا سودآوری آینده تأیید نشده است.',
  '', '## آزمون‌های انتخاب مدل','']
for k,v in r['checks'].items():lines.append('- '+k+' — '+('موفق' if v else 'تأیید نشد'))
lines+=['','[منبع دادهٔ عمومی](https://github.com/alitamizi/tse-data/tree/72d25de83ffbfe03ce97fce60f93071b1a3a015f)','[راهنمای اجرا](docs/RESEARCH-0.9.1.md)','']
prior=json.loads((root/'examples/market-report-v0.9.0.json').read_text(encoding='utf-8'))
lines+=['## ممیزی باگ و مقایسهٔ واپسگرایی','',
        'همان ورودی ثابت نسخهٔ ۰٫۹٫۰ برای آزمون کنترل‌شده استفاده شد.',
        '| معیار | ۰٫۹٫۰ | ۰٫۹٫۱ |','|---|---:|---:|']
for label,case,key in [('بازده پایه','base','return'),('افت پایه','base','drawdown'),('بازده فشار ترکیبی','combined','return'),('افت فشار ترکیبی','combined','drawdown'),('بازده دفتر سفارش','strict_book','return')]:
    lines.append('| '+label+' | '+pct(prior['comparison']['v090'][case][key])+' | '+pct(r['comparison']['v090'][case][key])+' |')
lines+=['','[جزئیات رفع خطاها](docs/BUG-AUDIT-0.9.1.md)','']
md='\n'.join(lines)
(root/'MARKET-REPORT-0.9.1.md').write_text(md,encoding='utf-8')
for name in ('market-report-v0.9.1.json','action-audit-v0.9.1.json','summary.json'):
    shutil.copy(results/name,root/'examples'/('summary-v0.9.1.json' if name=='summary.json' else name))
skill=root/'skills/iran-market-research'
for name in ('review090.py','strategy090.py','run090.py','universe_research.py','depth080.py'):
    shutil.copy(root/name,skill/'scripts'/name)
for f in [root/'MARKET-REPORT-0.9.1.md',root/'docs/RESEARCH-0.9.1.md',root/'docs/BUG-AUDIT-0.9.1.md',root/'examples/market-report-v0.9.1.json',
          root/'examples/snapshot-audit-v0.9.0.json',root/'examples/bootstrap-prior-v0.9.0.json']:
    shutil.copy(f,skill/'references'/f.name)
p=skill/'SKILL.md'
p.write_text(p.read_text(encoding='utf-8').replace('# IranMarketLab v0.8.0','# IranMarketLab v0.9.1',1)+
    '\nUse python scripts/review090.py references/market-report-v0.9.1.json --symbol NAME_OR_ID for the validated research release.\n',encoding='utf-8')
p=root/'README.md'
intro='''# IranMarketLab v0.9.1

نسخهٔ پژوهشی بدون API هوش مصنوعی. [گزارش فارسی](MARKET-REPORT-0.9.1.md) و [راهنما](docs/RESEARCH-0.9.1.md).

[دانلود اسکیل](https://github.com/Amirshaye/IranMarketLab/releases/download/v0.9.1/IranMarketLab-Agent-Skill-v0.9.1.zip) · [دانلود پروژه](https://github.com/Amirshaye/IranMarketLab/releases/download/v0.9.1/IranMarketLab-v0.9.1.zip)

```sh
python -S review090.py examples/market-report-v0.9.1.json --symbol فولاد
```

وضعیت پژوهشی است. عملکرد آینده و اجرای سفارش تأیید نشده‌اند.

## نسخه‌های پیشین

'''
p.write_text(intro+p.read_text(encoding='utf-8'),encoding='utf-8')
p=root/'CHANGELOG.md'
p.write_text('# v0.9.1\n\n- Bugfix-only: report integrity, packaged reference resolution, malformed order book inputs, chronology and simulation guards. Previous risk controls retained. See MARKET-REPORT-0.9.1.md.\n\n'+p.read_text(encoding='utf-8'),encoding='utf-8')
dest=root/'release091';dest.mkdir(exist_ok=True)
tracked=[root/f for f in subprocess.check_output(['git','ls-files'],text=True).splitlines()]
tracked += list((root/'examples').glob('*v0.9.1.json'))+[root/'MARKET-REPORT-0.9.1.md']+list(skill.rglob('*'))
for name,prefix,files,base in [('IranMarketLab-v0.9.1.zip','IranMarketLab',tracked,root),
      ('IranMarketLab-Agent-Skill-v0.9.1.zip','iran-market-research',list(skill.rglob('*')),skill)]:
    with ZipFile(dest/name,'w',ZIP_DEFLATED) as z:
        for f in sorted(set(files)):
            if f.is_file() and f.suffix not in ('.zip','.pyc','.sqlite','.zst') and not any(k in f.parts for k in ('.github','.git','__pycache__')):
                z.write(f,str(Path(prefix)/f.relative_to(base)))
for f in [report,results/'action-audit-v0.9.1.json',root/'MARKET-REPORT-0.9.1.md',root/'docs/BUG-AUDIT-0.9.1.md',root/'examples/snapshot-audit-v0.9.0.json']:
    shutil.copy(f,dest/f.name)
(dest/'SHA256SUMS-v0.9.1.txt').write_text(''.join(hashlib.sha256(f.read_bytes()).hexdigest()+'  '+f.name+'\n' for f in sorted(dest.iterdir())),encoding='utf-8')
print(md)
