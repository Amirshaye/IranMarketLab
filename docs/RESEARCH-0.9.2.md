# راهنمای پژوهشی ۰٫۹٫۲
بدون کلید API هوش مصنوعی. انتشار برای پژوهش است.
```sh
python -m pip install -r requirements-080.txt
python -m unittest discover -s tests -v
python run092.py tse.sqlite prior.zip morning.zip latest.zip core.db results --filings statements
python -S review090.py results/market-report-v0.9.2.json --symbol فولاد
```
برای بازسازی، هش و زمان واقعی گزارش را ببینید. آرشیو اولیه ثابت است؛ برای روزهای بعد باید دادهٔ بینابینی معتبر فراهم شود. ثبت آینده‌نگر فقط با گزارش تازه: `python forward092.py freeze REPORT JOURNAL.sqlite`. ارزیابی با `python forward092.py score JOURNAL.sqlite SOURCE SIGNAL_DATE NEXT_SESSION` پس از تأیید مستقل جلسهٔ بعدی. پروندهٔ محلی اثبات بیرونی زمان ثبت نیست و به سفارش واقعی متصل نمی‌شود.
