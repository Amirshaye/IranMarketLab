# Reproducing 0.8.0

The published JSON and the report reader are standalone. No API, credentials or network calls are involved in offline analysis. The optional full refit uses local copies of the following third-party files, which are not redistributed. Use the exact versions where available. Releases called latest can move. A different database is rejected to protect universe identity.

| Local path | Public source and scope |
|---|---|
| tse.sqlite | [Tehran Stocks snapshot](https://github.com/ghodsizadeh/tehran-stocks/releases/tag/data-latest) through 2026-12-15. The exact uncompressed SHA-256 is 5baf6e5341248bfde6a0e1b6d92fc1c6dd8e54d40602121886096003566d9e16. See the archive command below. |
| prior.zip | [December 28 close](https://codeload.github.com/alitamizi/tse-data/zip/ad17aa69af3cc2abddda27c4c3fc9cc678b8d97b) |
| morning.zip | [December 29, 09:38:29 Tehran](https://codeload.github.com/alitamizi/tse-data/zip/5078a46e6ccfa9e32e85ad2aece88bdace2e573f). Historical daily records, client types and books. |
| close29.zip | [December 29, 15:04:14 Tehran](https://codeload.github.com/alitamizi/tse-data/zip/9cf1bc183f28f4e0168609b2040d0a41b8821af5). The post-session snapshot supersedes the opening-day observations. |
| core.db | [Secondary Codal archive](https://github.com/naser0931/codal-dashboard/blob/763c14f74dfb26d6b420a9d20788adb76c1ae37e/database/codal_core_v2.db). Save the raw SQLite file. SHA-256 5abf287facedeec16fb8314cbe48a53c7f00c1d3ac6c44614ec7190dc52295a1. |
| statements/1612323/ | Save the two original archived HTML sheets [income](https://raw.githubusercontent.com/sepehr071/codal-mcp/ace3e81db645b3ca003cfa4aa7838d579e6ec065/tests/fixtures/decision_1612323.html) and [balance](https://raw.githubusercontent.com/sepehr071/codal-mcp/ace3e81db645b3ca003cfa4aa7838d579e6ec065/tests/fixtures/decision_1612323_sheet0.html) here. The filing for فولاد is standalone and unaudited. |

~~~sh
python -m pip install -r requirements-080.txt
python archive.py decompress tse.sqlite.zst tse.sqlite --compressed-sha b3dd903c31670ac2d74ab3e4899a7aa67da56868c77115987fbd823a80ba80fd --sqlite-sha 5baf6e5341248bfde6a0e1b6d92fc1c6dd8e54d40602121886096003566d9e16
python run080.py tse.sqlite prior.zip morning.zip close29.zip core.db output --filings statements --workers 3
python -S review080.py output/market-report-v0.8.0.json --symbol فولاد
~~~

Local training was tested on Linux, Python 3.12, NumPy 2.3.5, scikit-learn 1.8.0 and the CPU boosters listed in requirements-080.txt. The ZIP fingerprints in data070.py accept a matching commit and sorted member digests when the archive prefix changes. Source and model version details are also in the JSON. Hardware and library differences may change floating point rounding.

Inputs span 2015-01-03 to 2026-12-29. The 799 IDs form a fixed snapshot with survivor and industry-classification bias. Each annual fold excludes labels crossing its training boundary. The warning model has a five-session horizon and a separate purge. The 20-session ranking models are local. The prior strategy supplies lagged exit outcomes. Flow and valuation comparisons exclude the issuer. Only publication dates earlier than the session qualify. Sales and statement growth expire after 75 and 130 days respectively. EPS from the public tape is a separate observation. The Codal sales archive has no active sales growth values on the last day.

Selection is retrospective. The JSON contains the 48 candidate variants, the separate 18-profile 2023–24 selection, removal tests, 10,000 paired bootstrap replicates and 50,000 resampled paths for each base scenario. The earlier model was rerun through the same close. The daily opening proxy uses realized volume and one-price days as ex-post fill constraints. It cannot establish queue priority. The separate book experiment uses the first observation from 09:05 to 09:20 and the next observation at least 30 seconds later, within ten minutes and by 09:30. A missing or invalid observation blocks a fill.

For optional original monetary evidence, add --terms DIRECTORY to the refit. Each reviewed static Codal HTML table needs a matching JSON sidecar with ins_code, effective (ISO day), tracing, url, document_sha256, kind, unit (IRR), zero-based table, label_column, value_column and labels. For dividend, map dividend to the exact row label. For capital, map bonus_percent, cash_percent and, when paid rights exist, subscription. Use one record per kind and event. The URL and tracing must match a prior archived announcement for a unique issuer. The theoretical price must agree within one rial. Direct Codal access failed during this run. No original monetary event amounts qualified. The action audit and the documentary sensitivity never credit unverified payouts. Base returns instead assume fractional reinvestment of reference changes. No time-to-payment or rights-sale model is established.

Older version-specific inputs and results follow for reproducibility.

# v0.7.0 reproducibility

The offline report and eight research views run without an API key or internet. The full experiment reads local files. It was run on Linux with Python 3.12, NumPy 2.3.5, XGBoost CPU 3.5.0, LightGBM 4.7.0 and CatBoost 1.2.10. Optional online adapters for older commands stay separate. Use only data you are entitled to access. No raw vendor dump is bundled.

| Input | Source and recorded cutoff |
|---|---|
| tse.sqlite | [Tehran Stocks archive](https://github.com/ghodsizadeh/tehran-stocks/releases/tag/data-latest), through 2026-12-15. Uncompressed SHA256 5baf6e5341248bfde6a0e1b6d92fc1c6dd8e54d40602121886096003566d9e16 |
| close.zip | [December 28 end-of-day snapshot](https://codeload.github.com/alitamizi/tse-data/zip/ad17aa69af3cc2abddda27c4c3fc9cc678b8d97b), 23:55:51 Tehran |
| refresh.zip | [Price history, historical books, client types](https://codeload.github.com/alitamizi/tse-data/zip/5ec8740282d1113956e4c82c2c515c56394a0446), 2026-12-29 09:11:15 Tehran |
| live.zip | [Same-day observation](https://codeload.github.com/alitamizi/tse-data/zip/ac10931c593360fcbde9d5b5fdc817652426f5f4), 09:20:31 Tehran |
| brent.csv | [EIA Brent via FRED](https://fred.stlouisfed.org/graph/fredgraph.csv?id=DCOILBRENTEU), last available observation 2026-12-22. Derivative context only |
| income.html and balance.html | [Archived original Codal income](https://raw.githubusercontent.com/sepehr071/codal-mcp/ace3e81db645b3ca003cfa4aa7838d579e6ec065/tests/fixtures/decision_1612323.html) and [balance sheet](https://raw.githubusercontent.com/sepehr071/codal-mcp/ace3e81db645b3ca003cfa4aa7838d579e6ec065/tests/fixtures/decision_1612323_sheet0.html), tracing 1612323, standalone, unaudited |
| FX, gold, interest and announcements | Embedded TGJU snapshots, Codal notifications and news in live.zip. Interest is a secondary headline observation, item news-a15fbe5daf787a8d published December 14 and captured December 15. These are outside the return calculation |

Original file digests and derived evidence are recorded in data070.py and examples/market-report-v0.7.0.json. The two price archives accept a hash of all member names and contents plus the same Git commit when GitHub repackages a branch ZIP under a different directory name. The live digest in the report identifies the ZIP actually used. Upstream latest assets can change, historical revisions can disappear, and vendor publication is outside this project's control. Preserve private local copies when reproducing. Unknown snapshots fail closed. Omit the optional Brent and filing arguments as a group for the portfolio-only result. Cross-vendor instrument mapping uses numeric insCode and consistency checks. The dated universe and sector assignments carry survivor bias.

Training begins in 2015. The label measures next open to last trade of session 20, with 0.75% each way. It requires a continuous, comparable-price path. The final 20 sessions of each evaluation fold without an in-fold label are excluded from scoring. Each estimator uses the same random subset of prior eligible rows, with explicitly weighted examples of prior baseline failures. Fold-level seeds are fixed. Equal averaging is used. The 2023–24 development sweep scores median and worst net log growth after a drawdown penalty, across base, cost, delay, and adjustment scenarios. Preliminary overlay comparisons and past versions also used this market history. All tests are exploratory. The risk-matched comparison scales both daily paths to the lower of their previous 60-session volatilities with cash. Monte Carlo uses circular 20-session blocks.

Daily historical calculations use last trades to mark positions and separate close/reference ratios to account for changes. The report includes synthetic fractional reinvestment, raw and archive-matched alternatives. Paper observations require an eligible quoted bid and ask and cap filled size. Strict verified execution count remains zero. The passive basket ignores execution constraints. The 0.6 reference and 0.7 candidate share identical refreshed dates, identifiers and assumptions.

# v0.3.0 data provenance

Source: https://github.com/amirmohamadazimi/market-data-warehouse/tree/main/data/sample/tse/2026-09-28 ; underlying provider described as pytse-client. Source Git blobs retrieved and verified, normalized locally. These are externally archived daily observations, not direct live-exchange verified data. Source `adjClose` is official final price (not assumed adjusted), `close` is last trade and `yesterday` is reference. Source SHA256:

| File | Rows | SHA256 |
|---|---:|---|
| fameli.parquet |4296|ffa1017d791acba36da7a8737105d6cef2967ae349729bbf0678623d841ad249|
| foolad.parquet |4234|76a0d03626ee7f5a4066b40516357d9baaf32c1a4f06bcf74d81abf4ca50098b|
| khodro.parquet |5289|fee92c1f4071488af9cb86c2a4abec90fbbe33b2fd82633ad8a6130fdc0d9c1d|
| shepna.parquet |3476|4a126ca81ec1c964c44e873216e0a2fb5a3f7ccdf334d089bf842a29aa9feed9|
| vbmellat.parquet |3691|22752a66ecff4d277f78aaffd6d19088a556f7fd43a37303e0d76d01638107d0|

Original data not redistributed. Download these files separately, verify hashes; use `python snapshot_import.py FILE.parquet SYMBOL.recent.csv` (optional pyarrow; this convenience converter was not exercised here, the benchmark used an independently verified local decoder). Run `python quant_model.py foolad.recent.csv fameli.recent.csv khodro.recent.csv shepna.recent.csv vbmellat.recent.csv`. The output contains normalized CSV hashes from the actual run; alternate CSV serialization can change byte hashes. A newer December archive was found but download did not complete; no December data was evaluated. Direct public TSETMC and Codal connectivity attempts failed in this environment. No claim of production readiness.

# v0.4.0 supplement: December validation and sources

Actual visible source: https://rahavard365.com/asset/167/trades (Khodro), /asset/484/trades (Shepna), /asset/462/trades (Vbmellat), /asset/453/trades (Foolad), /asset/451/trades (Fameli). User authorized access and signed in independently. The public market data was read from the visible tables, not private account data or undocumented authenticated APIs. Raw observations are not redistributed. Exact FNV-1a checks across browser-read data and local short-term working copies verified transcription: khodro c90fd270, shepna 2ec8c376, vbmellat 2e2b2f27, foolad f717382d, fameli 99de9e91. SHA256 input and merged hashes, counts and source coverage are in examples/fresh-test-2026-12.json. References derived from official closing delta and checked independently against last delta. All 20 overlap sessions exactly match prior archive (open, high, low, official close, volume, reference and last). 293 new rows through Dec 27, no current day time-only row. Frozen v0.4 model selection used only prior archive before these observations were read; no retuning on new data. 2026 prior period previously examined, and all tests retrospective rather than true paper-trading. The user signed into Rahavard solely for permitted viewing; no credentials, account identifiers or holdings retained or published. See aggregate live-source-smoke.json.

Other source: https://github.com/ghodsizadeh/tehran-stocks/releases/tag/data-latest Dec 16 manifest: 5,504,212 daily rows, last Dec 15; 202.35 MiB zstd. Download incomplete; never used. Direct Python TSETMC, Codal, GitHub and PyPI connections refused in this environment. Direct live adapters remain unverified. Golden subscription required for Rahavard's official bulk export; no purchase or bypass attempted. Optional XGBoost/LightGBM/CatBoost were not runnable due missing packages and blocked PyPI access.

# v0.5.0
Same normalized five-equity dataset through 2026-12-27 as v0.4.0; no new observation claimed. Four retrospective folds and fixed validation rules, known 2026 period; results in examples/swing-evaluation-2026.json. No queue, verified fee, corporate-action ledger or actual fills.

# v0.6.0 sources and reproducibility

The previous failed download was superseded. This release used both sources. The latest snapshot time was 2026-12-28 23:55:51 Tehran.

1. [Tehran Stocks public SQLite](https://github.com/ghodsizadeh/tehran-stocks/releases/tag/data-latest) updated Dec 16, 2026, through Dec 15. Download [tse.sqlite.zst](https://github.com/ghodsizadeh/tehran-stocks/releases/download/data-latest/tse.sqlite.zst). The link rolls over, so verify the hashes in README. File size was 212178585 compressed and 948948992 expanded. SQLite quick_check passed. 5,504,212 price rows across mixed instruments, 2,379,266 base rows for 799 IDs, 490,451 zero volume, 1,783 invalid and 1,887,032 valid. Snapshot instrument_id is blank for all 5,660 records. Use primary ISIN suffixes only. The same name may belong to more than one code.
2. [tse-data](https://github.com/alitamizi/tse-data/tree/ad17aa69af3cc2abddda27c4c3fc9cc678b8d97b) at Git commit ad17aa69af3cc2abddda27c4c3fc9cc678b8d97b. Download the [source ZIP](https://github.com/alitamizi/tse-data/archive/ad17aa69af3cc2abddda27c4c3fc9cc678b8d97b.zip) as tse-data.zip. The downloaded main-branch ZIP had SHA256 6da1b964817d88d1b8aea46127de99b688537b30ca68d9360467be3d2973492a. GitHub can change archive wrapping or revise branch history. Verify the commit in the ZIP comment. Only history_raw, archived market, price bands, notice lists and the dated latest snapshot are parsed. No source code is executed. This snapshot adds 5,268 valid rows for a combined 1,892,300 observations. The publisher's history can roll over. Historical availability of these two downloads is outside the project.
3. The archived links for the three secondary checks refer to Codal notices 1658244, 1659567 and 1656177. Sources for the independent arithmetic checks are listed below. The first two are DPS and the third is an issue from retained earnings. Differences of 5, 0 and 3 IRR were observed respectively. These checks do not substitute for original table validation. Never infer a dividend from a drop alone.
4. The fixed order minimum scenarios are stress assumptions. Reference material includes [ordinary orders](https://t.me/s/Agah_Yar/4307) and [base board](https://www.chn.ir/stock-exchange-and-forex/192553/). We have no point-in-time schedule of actual charges or board rules. A 5 billion IRR simulation is independent of any user's funds.
5. The offline tests include synthetic cases. Reported market results use the two archives, no generated price history. The published report and local raw journal are different artifacts. Only aggregated observations and instrument-level research results are distributed. No live account data is included.

- [بگیلان](https://telegram.me/s/NoavaranCodal?after=442776&q=%23%D8%AE%D9%84%D8%A7%D8%B5%D9%87_%D8%AA%D8%B5%D9%85%DB%8C%D9%85%D8%A7%D8%AA_%D9%85%D8%AC%D9%85%D8%B9_%D8%B9%D9%85%D9%88%D9%85%DB%8C_%D8%B9%D8%A7%D8%AF%DB%8C_%D8%B3%D8%A7%D9%84%DB%8C%D8%A7%D9%86%D9%87)
- [شلیا](https://telegram.me/s/Codal360_ir?q=%23%D9%85%D9%88%D8%A7%D8%AF_%D9%88%DB%8C%DA%98%D9%87_%D9%84%DB%8C%D8%A7)
- [دعبید](https://petrochemiha.ir/%D8%A7%D9%81%D8%B2%D8%A7%DB%8C%D8%B4-%D8%B3%D8%B1%D9%85%D8%A7%DB%8C%D9%87-%DB%B4%DB%B3-%D8%AF%D8%B1%D8%B5%D8%AF%DB%8C-%D8%AF%D8%A7%D8%B1%D9%88%D8%B3%D8%A7%D8%B2%DB%8C-%D8%B9%D8%A8%DB%8C%D8%AF%DB%8C/)
