"""Package validated research results. Fails closed if any audit is incomplete."""
import json,shutil,hashlib,subprocess
from pathlib import Path
from zipfile import ZipFile,ZIP_DEFLATED
from review090 import review

root=Path(__file__).parent.resolve()
results=root/'results'
report=results/'market-report-v0.9.2.json'
r=json.loads(report.read_text(encoding='utf-8'))
review(report)
assert r['snapshot']['revision']=='40597294d9d5fff6e3d7ed16176583710ae8706d'
assert r['sessions']>=896 and r['historical_holdout_reused'] is True
assert len(r['calibration'])==20 and all(x['train_last']<x['calibration_last']<x['test_first'] for x in r['calibration'])
assert len(r['selection'])==12
for version in ('v070','v080','v090'):
    assert sum(r['coverage'][version].values())==799
    assert sum(x[version+'_entries'] for x in r['per_security'])==r['details'][version]['continuous']['entries']
    assert r['details'][version]['continuous']['risk']
    assert r['comparison'][version]['mc']['paths']==100000
probe=json.loads((results/'codal-probe-v0.9.2.json').read_text(encoding='utf-8'))
assert probe['monetary_verified']==0
def pct(x):
    return 'نامشخص' if x is None else f'{100*x:.2f}٪'
def row(name,case,key,absolute=False):
    a=[r['comparison'][v][case][key] for v in ('v070','v080','v090')]
    return '| '+name+' | '+' | '.join(pct(abs(x) if absolute and x is not None else x) for x in a)+' |'
lines=['# گزارش پژوهشی IranMarketLab 0.9.2','',
  'زمان آخرین نمونهٔ عمومی: '+r['snapshot']['as_of']+'. جلسات: '+str(r['sessions'])+'؛ شناسه‌ها: '+str(r['snapshot']['ids'])+'.',
  'پوشش: '+str(r['snapshot']['counts'])+'. قیمت قدیمی به تنهایی دلیل توقف نیست.',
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
  'آرشیو CODAL ثانویه به معنی دسترسی کامل به اصل اسناد نیست. تأیید مبالغ اصلی رویدادها: '+str(r['original_actions']['monetary_documents'])+' از '+str(r['original_actions']['events'])+'. نتیجهٔ نمونه‌گیری جاری در codal-probe-v0.9.2.json است؛ عدم دسترسی یا سند تأییدنشده به معنی مبلغ صفر نیست.',
  'نتیجهٔ روش فعلی پژوهشی باقی می‌ماند. نسخهٔ ۰٫۹ به‌صورت خودکار جایگزین ۰٫۸ نمی‌شود. هیچ معاملهٔ واقعی یا سودآوری آینده تأیید نشده است.',
  '', '## آزمون‌های انتخاب مدل','']
for k,v in r['checks'].items():lines.append('- '+k+' — '+('موفق' if v else 'تأیید نشد'))
lines+=['','[منبع دادهٔ عمومی](https://github.com/alitamizi/tse-data/tree/40597294d9d5fff6e3d7ed16176583710ae8706d)','[راهنمای اجرا](docs/RESEARCH-0.9.2.md)','']
prior=json.loads((root/'examples/market-report-v0.9.1.json').read_text(encoding='utf-8'))
lines+=['## ممیزی باگ و مقایسهٔ واپسگرایی','',
        'نسخهٔ جدید از نمونهٔ عمومی جدیدتر همان روز استفاده می‌کند. آزمون کنترل‌شده با نمونهٔ قبلی جداگانه انجام می‌شود.',
        '| معیار | ۰٫۹٫۱ | ۰٫۹٫۲ |','|---|---:|---:|']
for label,case,key in [('بازده پایه','base','return'),('افت پایه','base','drawdown'),('بازده فشار ترکیبی','combined','return'),('افت فشار ترکیبی','combined','drawdown'),('بازده دفتر سفارش','strict_book','return')]:
    lines.append('| '+label+' | '+pct(prior['comparison']['v090'][case][key])+' | '+pct(r['comparison']['v090'][case][key])+' |')
lines+=['','## علت اختلاف و آزمون تکرارپذیری','',
        'روی دادهٔ ثابت، اجرای برداری لگاریتم و اجرای اسکالر به بازده‌های متفاوت ۱۳۸٫۹۰٪ و ۱۲۵٫۱۱٪ رسیدند. دادهٔ بازار و ترتیب اولیه یکسان بود. اختلاف از جمع بازده‌های لگاریتمی ۵، ۲۰ و ۶۰ جلسه‌ای و علامت بازده در پهنای بازار به آموزش و رتبه‌بندی رسید.',
        'برای ده شناسه، تبدیل معکوس لگاریتم در نسبت سرانه تا ۳٫۵۶ در ده به توان منفی ۱۵ اختلاف داشت. نسبت اکنون مستقیماً از حجم و تعداد محاسبه می‌شود. نسخهٔ جدید لگاریتم نسبت قیمت را در مسیر ثابت math.log محاسبه می‌کند. آزمون انتشار تطابق دو اجرای مستقل، مسیرهای روزانه، گزارش ۷۹۹ شناسه، کنترل‌های ریسک و نتایج مونت‌کارلو را بررسی می‌کند. جزئیات در repro-diagnostic-v0.9.2.json است.',
        'آخرین دریافت موفق منبع ساعت ۱۹:۲۰ تهران بود. تلاش بعدی منبع با خطای ۵۰۰ مواجه شد. ۶۸ شناسه فاقد معاملهٔ همان روزند. هیچ قیمت جایگزینی به عنوان معاملهٔ تازه ثبت نشده است.',
        'نتیجهٔ محقق‌شده با احتساب فروش‌های جزئی در شبیه‌سازی دفتر سفارش به ریال برابر است با '+str(r['comparison']['v090']['strict_book']['realized_including_partial_irr'])+'.']
lines+=['','## دسترسی مستقیم کدال','',*['- '+a['symbol']+': '+a['status']+' '+a.get('error','') for a in probe['attempts']], 'آزمون آینده‌نگر هنوز نتیجه ندارد؛ ثبت محلی نباید به‌عنوان سود قطعی یا اجرای واقعی تلقی شود.','']
lines+=['','[جزئیات رفع خطاها](docs/BUG-AUDIT-0.9.2.md)','']
md='\n'.join(lines)
(root/'MARKET-REPORT-0.9.2.md').write_text(md,encoding='utf-8')
for name in ('market-report-v0.9.2.json','action-audit-v0.9.2.json','codal-probe-v0.9.2.json','repro-diagnostic-v0.9.2.json','summary.json'):
    shutil.copy(results/name,root/'examples'/('summary-v0.9.2.json' if name=='summary.json' else name))
skill=root/'skills/iran-market-research'
for name in ('review090.py','strategy090.py','run090.py','run092.py','snapshot080.py','universe_research.py','depth080.py','forward092.py','codal_probe092.py','ensemble070.py','monitor070.py'):
    shutil.copy(root/name,skill/'scripts'/name)
for f in [root/'MARKET-REPORT-0.9.2.md',root/'docs/RESEARCH-0.9.2.md',root/'docs/BUG-AUDIT-0.9.2.md',root/'examples/market-report-v0.9.2.json',
          root/'examples/snapshot-audit-v0.9.0.json',root/'examples/bootstrap-prior-v0.9.0.json']:
    shutil.copy(f,skill/'references'/f.name)
p=root/'README.md'
intro='''# IranMarketLab v0.9.2

نسخهٔ پژوهشی بدون API هوش مصنوعی. [گزارش فارسی](MARKET-REPORT-0.9.2.md) و [راهنما](docs/RESEARCH-0.9.2.md).

[دانلود اسکیل](https://github.com/Amirshaye/IranMarketLab/releases/download/v0.9.2/IranMarketLab-Agent-Skill-v0.9.2.zip) · [دانلود پروژه](https://github.com/Amirshaye/IranMarketLab/releases/download/v0.9.2/IranMarketLab-v0.9.2.zip)

```sh
python -S review090.py examples/market-report-v0.9.2.json --symbol فولاد
```

وضعیت پژوهشی است. عملکرد آینده و اجرای سفارش تأیید نشده‌اند.

## نسخه‌های پیشین

'''
p.write_text(intro+p.read_text(encoding='utf-8'),encoding='utf-8')
p=root/'CHANGELOG.md'
p.write_text('# v0.9.2\n\n- Data provenance, malformed book guards, report integrity, fresh paper forecast journal and cross-platform validation. Previous risk controls retained. See MARKET-REPORT-0.9.2.md.\n\n'+p.read_text(encoding='utf-8'),encoding='utf-8')
dest=root/'release092';dest.mkdir(exist_ok=True)
tracked=[root/f for f in subprocess.check_output(['git','ls-files'],text=True).splitlines()]
tracked += list((root/'examples').glob('*v0.9.2.json'))+[root/'MARKET-REPORT-0.9.2.md']+list(skill.rglob('*'))
for name,prefix,files,base in [('IranMarketLab-v0.9.2.zip','IranMarketLab',tracked,root),
      ('IranMarketLab-Agent-Skill-v0.9.2.zip','iran-market-research',list(skill.rglob('*')),skill)]:
    with ZipFile(dest/name,'w',ZIP_DEFLATED) as z:
        for f in sorted(set(files)):
            if f.is_file() and f.suffix not in ('.zip','.pyc','.sqlite','.zst') and not any(k in f.parts for k in ('.github','.git','__pycache__')):
                z.write(f,str(Path(prefix)/f.relative_to(base)))
for f in [report,results/'action-audit-v0.9.2.json',root/'MARKET-REPORT-0.9.2.md',root/'docs/BUG-AUDIT-0.9.2.md',root/'examples/snapshot-audit-v0.9.0.json',results/'codal-probe-v0.9.2.json',results/'repro-diagnostic-v0.9.2.json']:
    shutil.copy(f,dest/f.name)
(dest/'SHA256SUMS-v0.9.2.txt').write_text(''.join(hashlib.sha256(f.read_bytes()).hexdigest()+'  '+f.name+'\n' for f in sorted(dest.iterdir())),encoding='utf-8')
print(md)
