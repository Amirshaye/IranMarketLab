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
