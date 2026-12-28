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
