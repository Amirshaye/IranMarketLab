# IranMarketLab v0.9.2

نسخهٔ پژوهشی بدون API هوش مصنوعی. [گزارش فارسی](MARKET-REPORT-0.9.2.md) و [راهنما](docs/RESEARCH-0.9.2.md).

[دانلود اسکیل](https://github.com/Amirshaye/IranMarketLab/releases/download/v0.9.2/IranMarketLab-Agent-Skill-v0.9.2.zip) · [دانلود پروژه](https://github.com/Amirshaye/IranMarketLab/releases/download/v0.9.2/IranMarketLab-v0.9.2.zip)

```sh
python -S review090.py examples/market-report-v0.9.2.json --symbol فولاد
```

وضعیت پژوهشی است. عملکرد آینده و اجرای سفارش تأیید نشده‌اند.

## نسخه‌های پیشین

# IranMarketLab v0.9.1

نسخهٔ پژوهشی بدون API هوش مصنوعی. [گزارش فارسی](MARKET-REPORT-0.9.1.md) و [راهنما](docs/RESEARCH-0.9.1.md).

[دانلود اسکیل](https://github.com/Amirshaye/IranMarketLab/releases/download/v0.9.1/IranMarketLab-Agent-Skill-v0.9.1.zip) · [دانلود پروژه](https://github.com/Amirshaye/IranMarketLab/releases/download/v0.9.1/IranMarketLab-v0.9.1.zip)

```sh
python -S review090.py examples/market-report-v0.9.1.json --symbol فولاد
```

وضعیت پژوهشی است. عملکرد آینده و اجرای سفارش تأیید نشده‌اند.

## نسخه‌های پیشین

# IranMarketLab v0.9.0

نسخهٔ پژوهشی بدون API هوش مصنوعی. [گزارش فارسی](MARKET-REPORT-0.9.0.md) و [راهنما](docs/RESEARCH-0.9.0.md).

[دانلود اسکیل](https://github.com/Amirshaye/IranMarketLab/releases/download/v0.9.0/IranMarketLab-Agent-Skill-v0.9.0.zip) · [دانلود پروژه](https://github.com/Amirshaye/IranMarketLab/releases/download/v0.9.0/IranMarketLab-v0.9.0.zip)

```sh
python -S review090.py examples/market-report-v0.9.0.json --symbol فولاد
```

وضعیت پژوهشی است. عملکرد آینده و اجرای سفارش تأیید نشده‌اند.

## نسخه‌های پیشین

# IranMarketLab v0.8.0

ابزار آفلاین تحلیل بورس ایران و فرابورس. خواندن گزارش با پایتون استاندارد انجام می‌شود و به API، کلید هوش مصنوعی یا حساب کارگزاری نیازی ندارد. برای آزمون دوباره، داده را از فایل محلی می‌خواند. دریافت فایل تازه از اینترنت جداگانه است.

[دریافت بستهٔ اسکیل](https://github.com/Amirshaye/IranMarketLab/releases/download/v0.8.0/IranMarketLab-Agent-Skill-v0.8.0.zip) · [دریافت پروژه](https://github.com/Amirshaye/IranMarketLab/releases/download/v0.8.0/IranMarketLab-v0.8.0.zip) · [گزارش فارسی](MARKET-REPORT-0.8.0.md) · [نتایج ۷۹۹ شناسه](examples/market-report-v0.8.0.json) · [تطبیق رویدادها](examples/action-audit-v0.8.0.json)

**وضعیت پژوهشی است و سفارش ارسال نمی‌شود.** در ۸۹۶ جلسه تا ۸ دی ۱۴۰۵، بازده فشار از ۴۴٫۱۶٪ به ۵۷٫۰۶٪ و افت فشار از ۱۹٫۶۷٪ به ۱۵٫۰۰٪ رسید. بازده پایه از ۱۵۷٫۷۶٪ به ۱۳۱٫۶۵٪ کاهش یافت. این ارقام با احتساب دارایی‌های باز و انتخاب تنظیمات روی دادهٔ تاریخی محاسبه شده‌اند. با دو مشاهده از دفتر سفارش فقط پنج موقعیت بسته شد و جمع آن‌ها زیان‌ده بود. برتری پایدار تأیید نشده است.

## شروع سریع

بستهٔ اسکیل را در محیط سازگار نصب کنید یا پوشهٔ iran-market-research را باز کنید. از دستیار بخواهید فایل SKILL.md را بخواند و فرمان زیر را از داخل همان پوشه اجرا کند. اجرای محلی کد به قابلیت میزبان بستگی دارد. پایتون ۳٫۱۰ یا جدیدتر برای خواندن گزارش کافی است.

~~~sh
python scripts/review080.py references/market-report-v0.8.0.json --symbol فولاد
~~~

نمونهٔ درخواست برای دستیار

> با IranMarketLab نسخهٔ ۰٫۸٫۰ وضعیت تاریخی فولاد را بررسی کن. تاریخ معامله و قیمت پایانی را از آخرین قیمت جدا کن. رشد سود و فروش را فقط با تاریخ معتبر بگو. جریان حقیقی، شواهد صف، نقدشوندگی و ریسک خروج را توضیح بده. سود بسته و باز را تفکیک کن و هر جای خالی داده را مشخص کن. دستور معامله صادر نکن.

در ریشهٔ پروژهٔ کامل این فرمان‌ها قابل اجرا هستند.

~~~sh
python review080.py examples/market-report-v0.8.0.json
python review080.py examples/market-report-v0.8.0.json --symbol 46348559193224090
python -m pip install -r requirements-080.txt
python -m unittest discover -s tests -v
python run080.py tse.sqlite prior.zip morning.zip close29.zip core.db output --filings statements --workers 3
~~~

[راهنمای داده‌ها و بازتولید](PROVENANCE.md) · [دفتر آزمایشی جلسات بعدی](docs/PAPER-PROTOCOL.md)

در تاریخ پایانی برای ۷۳۱ شناسه قیمت روز معتبر وجود داشت و ۶۸ شناسه آخرین معاملهٔ قدیمی داشتند. «غبهار» دو شناسه دارد. نتیجهٔ اسکن یا رتبه، پیش‌بینی قطعی نیست. داده‌های بنیادی محدودند. در نبود اصل سند، مبلغ سود نقدی یا افزایش سرمایه تأییدشده فرض نمی‌شود.

## راهنما و نتایج تاریخی ۰٫۷٫۰

فرمان‌ها و اعداد بخش زیر مربوط به داده و تاریخ قطع نسخهٔ پیشین هستند. برای مقایسهٔ هم‌دوره از گزارش بالای صفحه استفاده کنید.

ابزار محلی پژوهش بورس ایران و فرابورس برای ۷۹۹ شناسه. برای خواندن گزارش یا اجرای مدل‌ها به API هوش مصنوعی، کلید، اشتراک داده یا حساب کارگزاری نیاز ندارید. حالت آفلاین با فایل کار می‌کند. دریافت فایل‌های تازه از منابع عمومی به اینترنت نیاز دارد.

**پژوهشی و بدون ارسال سفارش**. در آزمون پایهٔ ۸۹۵ جلسه، بازده تجمعی سبد با موقعیت‌های باز ۱۵۶٫۱۲٪ و افت بیشینه ۶٫۱۱٪ بود. در سناریوی تعدیل محدود بازده ۸۴٫۲۴٪ و افت ۱۵٫۱۹٪ شد. برتری پایدار نسخهٔ جدید تأیید نشده است.

[گزارش فارسی](MARKET-REPORT-0.7.0.md) · [فایل نتیجهٔ ۷۹۹ شناسه](examples/market-report-v0.7.0.json) · [دانلود Skill](https://github.com/Amirshaye/IranMarketLab/releases/download/v0.7.0/IranMarketLab-Agent-Skill-v0.7.0.zip) · [دانلود پروژه](https://github.com/Amirshaye/IranMarketLab/releases/download/v0.7.0/IranMarketLab-v0.7.0.zip)

## شروع سریع

بستهٔ Skill را به میزبان سازگار بدهید یا پوشهٔ iran-market-research را به محل نصب اسکیل منتقل کنید. اگر محیط فقط امکان خواندن فایل دارد، بسته را باز کنید و SKILL.md و گزارش را به آن بدهید. اجرای کد یا نصب خودکار به قابلیت میزبان بستگی دارد. برای بررسی گزارش، پایتون ۳٫۱۰ به بالا با کتابخانهٔ استاندارد کافی است.

~~~sh
python review070.py examples/market-report-v0.7.0.json
python review070.py examples/market-report-v0.7.0.json --symbol فولاد
python review070.py examples/market-report-v0.7.0.json --symbol 46348559193224090
python macro070.py examples/SYNTHETIC-macro.json
~~~

در بستهٔ اسکیل، فایل‌های پایتون داخل scripts و گزارش‌ها داخل references قرار دارند. درخواست نمونه برای میزبان فارسی‌زبان

> ایران مارکت لب ۰٫۷٫۰ را از روی SKILL.md اجرا کن. برای فولاد تاریخ آخرین داده، شواهد بنیادی، جریان حقیقی، احتمال صف و ریسک خروج را جداگانه بررسی کن. نتیجهٔ مدیر ریسک و نقد مستقل را هم بنویس. اعداد گمشده را حدس نزن.

## اجرای پژوهش و دفتر آزمایشی

[راهنمای بازتولید و منابع](PROVENANCE.md) و [دفتر روزانه](docs/PAPER-PROTOCOL.md) را ببینید. برای اجرای کامل، وابستگی‌های محلی به پایتون ۳٫۱۲ و دادهٔ منطبق نیاز دارند. کد ارزیابی و مدل‌ها هیچ درخواستی به سرویس هوش مصنوعی نمی‌فرستند.

~~~sh
python -m pip install -r requirements-070.txt
python -m unittest discover -s tests -v
python run070.py tse.sqlite close.zip refresh.zip live.zip result.json --brent brent.csv --filing income.html --filing balance.html --jalali-cutoff "1405/10/08 09:20:31"
python codal070.py income.html balance.html --as-of "1405/10/08 09:20:31"
python paper070.py examples/market-report-v0.7.0.json paper.sqlite observe latest.csv
python paper070.py examples/market-report-v0.7.0.json paper.sqlite status
~~~

The dated replay uses four annual folds, 20-session label purging, three CPU gradient boosters, retail flow, leave-one-out sector rotation and an empirical two-sided queue model. Core stop, trailing, circuit breaker, review, liquidity and pending exits remain active. New ATR thresholds can tighten the previous limits. The included model scores are research ranks. Raw prices, expenses, execution delay, open holdings, the fixed universe and uncertain corporate actions materially affect results. Paper records remain local. This release does not schedule background jobs or enable trading.

The macro example uses explicit assumed net exposures in IRR for the scenario period, annual variable borrowing cost changes in percentage points and relative underlying price shocks. Avoid double-counting exposures, including FX embedded in commodities. It estimates changes to pre-tax amounts, with no stock-price conversion.

## Previous research and backward-compatible commands

Run the offline report on Python 3.10 or newer, without third-party libraries.

~~~sh
python review_market.py examples/full-market-report.json
python review_market.py examples/full-market-report.json --symbol فولاد
python review_market.py examples/full-market-report.json --symbol 46348559193224090
~~~

The repository root also contains the new market scripts and flat report copy. With a root checkout the report argument is full-market-report.json. Use the complete versioned project ZIP to run the following tests and examples.

## Reproduce the pinned audit

Use Python 3.12. Download the two archives described in PROVENANCE.md and retain both locally. Data is read without executing any third-party source files. Archive contents and broker data are excluded from the release. Use a new journal filename for every replay. A missing archive, bad hash, duplicate identifier, unverified history boundary or unsupported schema should stop the replay.

~~~sh
python -m pip install -r requirements-universe.txt
python -m unittest discover -s tests -v
python archive.py decompress tse.sqlite.zst tse.sqlite --compressed-sha b3dd903c31670ac2d74ab3e4899a7aa67da56868c77115987fbd823a80ba80fd --sqlite-sha 5baf6e5341248bfde6a0e1b6d92fc1c6dd8e54d40602121886096003566d9e16
python fresh_market.py tse.sqlite tse-data.zip --out replay.json --journal books.jsonl
python review_market.py replay.json
python universe_research.py db tse.sqlite --out base-only.json
python exit_sensitivity.py tse.sqlite --out exit-sensitivity.json
~~~

The base-only command ends on Dec 15. The final report requires the dated supplement. The December 16–28 continuation is a short retrospective comparison. The command uses four prior sessions where needed to verify continuity. The local top-of-book journal stores all 799 IDs per market session, including unavailable observations. No scheduler, account login or exchange order is involved.

## Interpretation

The 2016–22 screens selected low_vol with 20-session reviews and core_blend with 240-session reviews. The new sector rule retains the latter's exits. It uses leave-one-out sector strength and restricts weak-market entries. A 15% loss trigger, 20% trailing trigger and 12% portfolio circuit issue requests, which can remain blocked. Sector and instrument metadata are the latest snapshot. The target exposure and position limits refer to initial orders. Weights may drift. Execution uses prior budgets and prior 20-session volume caps. Reported OHLC and displayed liquidity can only veto or limit simulated fills. The session high/low is a retrospective feasibility screen. The daily and book simulations are separate.

The full series uses the reference ratio as a reinvestment proxy. Only a subset of reference changes agree with recorded adjustment pairs. Never treat this as verified dividends, shares received, settlement or inflation-adjusted wealth. The top-of-book proxy uses the first observation within 09:05–09:10 Tehran, maximum age 300 seconds, verified two-sided price bounds, best ask for buys, best bid for sells and participation caps. No queue priority or fill is proven. The strict mode has zero fills. Mean daily excess over core_blend has a 95% paired block interval spanning zero. Supplementary strategy and sizing decisions were made after prior results were observed. Tests on fresh future prices are needed.

## Original Codal reports

The archived notices identify candidate events by symbol and publication date, separately from numeric proof. Optional original documents can be verified with the --terms DIRECTORY option to fresh_market.py. For each reviewed static HTML table, save an identically named JSON mapping next to the HTML with ins_code, tracing, url, effective (first affected trading date in ISO format), kind (dividend or capital), unit (IRR), document_sha256, table, label_column, value_column and labels. Table and column indices are zero-based. Map dividend to the exact DPS row label. For an issue, map bonus_percent and cash_percent, plus subscription when paid rights exist. Values must be per share in IRR or percentage points as indicated. The archive URL and tracing number must correspond to a unique earlier publication. The module verifies the file digest, unambiguous rows and theoretical reference within one rial. It rejects future notices, missing values, duplicate candidates or complex layouts for automated adjustment. The archive_or_document scenario can incorporate matched figures. A file digest alone does not authenticate the publisher. No original terms were numerically confirmed for this run. The code never turns secondary reports into verified income.

## Historical results from v0.5.0 — Capital and execution research, fail-closed

**RESEARCH_ONLY_NO_TRADE** is the mandatory decision status. The previous direction model is retained for research only, not a buy/sell signal.

The previous `swing_research.py` evaluates six predefined multi-day rules across four holding periods (24 configurations per fold). Four chronological folds 2023–2026 select using the two preceding years only. At most two positions, initial allocation 20% each, 40% target exposure, prior-day volume based sizing, no leverage. Appreciation can raise marked exposure. Orders are scheduled from prior features; one-price sessions, missing/zero-volume bars, slippage outside range, and reference discontinuities restrict the hypothetical simulation. Unfilled sells remain open; no forced liquidation or assumed guaranteed stop-loss. Explicit strict mode refuses all fills when queue evidence is absent. Hypothetical costs 1%, 1.5%, 2.5% are stress assumptions, not verified market tariffs.

Selection requires at least 20 completed positions, positive net proxy return above a matched passive comparator, max drawdown no worse than -12%, no unresolved reference changes or open positions, and positive stressed results across both prior years. **None qualified in any of four folds.** Fixed trend/pullback diagnostic (10 sessions) on 2026-09-29 to 2026-12-27 had +14.28% marked proxy return at 1.5% hypothetical cost, -3.45% max drawdown, only 6 completed positions. Matched passive +6.65%. These are ex-post research comparisons on already observed data, not independent performance evidence. Strict mode blocked all 104 attempts; zero simulated fills and zero return. Do not select a rule based on these recent results.

```
python swing_research.py evaluate DATA1.csv DATA2.csv ...
python swing_research.py gate examples/swing-evaluation-2026.json
```

See `examples/swing-summary-2026.json` and full `examples/swing-evaluation-2026.json`. Initial capital, allocation, costs, and risk gates are conservative research design assumptions, not personal investment advice. Price/reference breaks are only heuristics, not an actual corporate-action ledger. Cash is uninvested with no assumed interest/inflation adjustment. Partial fills, opening auction, settlement, exact historical price bands and queue depth are not verified; same-day sell proceeds assume usable buying power. Missing/blocked fills can alter performance. This release intentionally does not issue actionable orders even if a diagnostic is positive. Prospective paper trading must be logged before decisions, persist no real order, observe subsequent actual public book/quote timestamps, record unfilled attempts, and independently compare after verified fees. The existing journal tracks direction only; it is not an execution journal. No prospective profitability completed.

## v0.4.0 research capabilities retained

- Walk-forward feature panel with daily breadth, market regime, dispersion, relative performance, trend and microstructure features. Compact native logistic regression, gradient boosted stumps and validation-selected ensemble. Portable JSON model inference (no pickle/LLM API).
- Optional locally trained XGBoost, LightGBM, CatBoost, LSTM and temporal attention experiment adapters. LSTM and attention tested; the three external booster dependencies were unavailable in this environment. The attention experiment is TFT-inspired, not a complete TFT. These optional models do not replace the frozen deployed model without independent validation.
- Read-only SQLite archive integrity checks / export, cross-source verified Rahavard table import, independent TSETMC and Codal connectors, live snapshot validation and cross-source checks. Raw source material not bundled. Source access limits respected.
- Point-in-time Codal statement table extraction with explicit period / scope / monetary units and exact labels, revision-aware ratios. Dynamic report layouts require verified export or manual column mapping; no invented financial data. Actual live Codal connectivity still unverified.
- Market snapshot screening, volume vs money flow, top-of-book / price limits / base volume diagnostics, evidence registry for FX, commodities, news and policy, local portfolio risk and paper forecast journal. Host uses its authorized web tools for source reading; no implicit automated macro or news NLP feed.
- Conservative execution research: original strict backtest refuses unknown queue flags. Separate illustrative same-session proxy and cost-aware experiment with validation gate; no strategy approved in this run.

## Earlier five-share results (chronological, five selected shares)

| Evaluation | N | Accuracy | Balanced accuracy |
|---|---:|---:|---:|
| Walk-forward 2023–2026 through 2026-09-28 | 3833 | 69.37% | 69.39% |
| Prior 2026 fold, through 2026-09-28 | 530 | 71.70% | see JSON |
| **Frozen model on fresh 2026-09-29 to 2026-12-27** | **293** | **69.62%** | **69.12%** |
| Fresh prior-day momentum | 293 | 60.75% | see JSON |
| Fresh always-up | 293 | 61.77% | 50% |

Five symbols: Foolad, Fameli, Khodro, Shepna, Vbmellat. 313 recent records read from authorized visible Rahavard365 trade tables. All 20 overlaps (4 per ticker, 7 compared fields) exactly match the old archive; 293 new records added. Latest full dated session used is 2026-12-27; 2026-12-28 live snapshot compared with Farabi at a different observation time, matching sign 5/5, not a predictive or automated feed test. Excluded live time-only row from training and scoring. See `examples/fresh-test-2026-12.json` and `examples/live-source-smoke.json`. Public bulk archive through Dec 15 (5.5M rows) identified but download incomplete; full-market validation is **not** claimed.

**Important:** this direction classifier predicts whether the next observed official closing price exceeds the reported reference price. It is not a trading return. The recent diagnostic open-to-last daily equal-weight proxy at hypothetical 0.5% round-trip costs produced **-35.86%**, with no verified fills; the separate cost-aware research gate selected *cash* (no validated strategy). No profit guarantee, no trade recommendation, no real order. Five selected surviving shares, correlated observations and unverified corporate action/queue history limit results. A true prospective paper test has not completed; the journal provides a way to begin one.

## CLI examples

```sh
python -m unittest discover -s tests -v
python research.py collect SYMBOL output --as-of YYYY-MM-DD
python market_engine.py screen DATA1.csv DATA2.csv ... --model examples/walk-forward-2026.json --as-of YYYY-MM-DD
python market_engine.py walk DATA1.csv DATA2.csv ...
python experimental_models.py DATA1.csv DATA2.csv ...
python strategy_research.py DATA1.csv DATA2.csv ...
python rahavard_import.py merge OLD.csv OBSERVED.txt MERGED.csv --as-of YYYY-MM-DD
python market_inputs.py snapshot observed.json --as-of 2026-12-28T12:35:00+03:30
python market_inputs.py flow flow.json
python market_inputs.py microstructure book.json
python market_inputs.py evidence news.json --as-of 2026-12-28T12:35:00+03:30
python fundamentals.py extract report.html metadata.json --as-of YYYY-MM-DD
python fundamentals.py ratios filings.json --as-of YYYY-MM-DD
python portfolio_risk.py weights.json DATA1.csv DATA2.csv --as-of YYYY-MM-DD
python journal.py add forecasts.sqlite SYMBOL YYYY-MM-DD SCORE THRESHOLD MODEL_SHA256 --mode paper
python journal.py evaluate forecasts.sqlite DATA1.csv DATA2.csv --as-of YYYY-MM-DD
```

CSV schema: `date,open,high,low,close,volume,prev_close,last` (ISO Gregorian date); `close` is official final and `last` the actual last trade. `prev_close` is the provider's reference. For execution-consistent OHLC use a separate price series; never confuse adjusted prices with executable values. Read `PROVENANCE.md`, `docs/INPUTS.md`, `skills/iran-market-research/SKILL.md`. For optional training install NumPy from its official registry; extra learners use packages from their official registries, no credentials. All 57 automated tests passed locally.
