# IranMarketLab 0.5.0 — Iran equity research / ابزار پژوهش بورس ایران

Portable, read-only Agent Skill for ChatGPT / Codex, Claude Code, Gemini CLI and compatible agent hosts. **No AI API key, broker credentials, paid LLM endpoint, or automated orders.** The host assistant performs the research roles. Core calculations and JSON inference run on Python 3.10+ standard library; optional local NumPy is required only for training. Public data endpoints and user-authorized browser/export data require legitimate access, not an AI API subscription.

## Install

Download the release asset `IranMarketLab-Agent-Skill-v0.5.0.zip`, extract the `iran-market-research` folder and install it using your host's supported skill mechanism. For ChatGPT with Skills enabled, use Plugins > Skills > Add > Upload from your computer; otherwise upload the ZIP into the current conversation and ask the host to read SKILL.md. Persistent skills, Python and browser tools depend on host permissions. In coding agents install in the supported project/user skills directory. Ask the host to inspect the scripts and use the workflow before any financial research.

## v0.5.0 — Capital and execution research, fail-closed

**RESEARCH_ONLY_NO_TRADE** is the mandatory decision status. The previous direction model is retained for research only, not a buy/sell signal.

New `swing_research.py` evaluates six predefined multi-day rules across four holding periods (24 configurations per fold). Four chronological folds 2023–2026 select using the two preceding years only. At most two positions, initial allocation 20% each, 40% target exposure, prior-day volume based sizing, no leverage. Appreciation can raise marked exposure. Orders are scheduled from prior features; one-price sessions, missing/zero-volume bars, slippage outside range, and reference discontinuities restrict the hypothetical simulation. Unfilled sells remain open; no forced liquidation or assumed guaranteed stop-loss. Explicit strict mode refuses all fills when queue evidence is absent. Hypothetical costs 1%, 1.5%, 2.5% are stress assumptions, not verified market tariffs.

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

## Verified results (chronological, five selected shares)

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
