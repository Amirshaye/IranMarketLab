# IranMarketLab v0.2.0 — Iran equity research

Iran-focused research system inspired by TradingAgents, Vibe-Trading, tradermonty trading skills and quantitative risk/backtesting practices. Original implementation, not a fork or a live trade execution service.

## Quick start
Python 3.10+; core, connectors, benchmark and optional multi-agent runner use the Python standard library.

    python -m unittest discover -s tests -v
    python iran_market.py analyze examples/SYNTHETIC.csv --symbol SYNTHETIC --kind synthetic
    python iran_market.py backtest examples/SYNTHETIC.csv
    python iran_market.py holdout examples/SYNTHETIC.csv

The synthetic fixtures demonstrate operation, not predictive performance.

## TSETMC and Codal: live connections (network required)

    python live_data.py collect "فولاد" data/foolad --as-of 2026-12-27
    python live_data.py codal "فولاد" --as-of 2026-12-27 --pages 5
    python live_data.py report "https://codal.ir/Reports/..."

Provide the last *completed* trading date; intraday completeness is not guaranteed. When ticker resolution is ambiguous, specify --inscode NUMERIC_ID.

The adapter gets the instrument ID, daily OHLCV history, latest historical individual investor buy/sell values and counts, and dated Codal disclosure metadata. It saves data/history.csv and research.json under the selected output directory. Codal supports both JSON and XML responses and restricts report links to Codal. The report command retrieves a static HTML text excerpt; dynamic statements/PDFs may need manual extraction. No financial values are invented from disclosure titles.

**Live verification status:** both network requests failed with connection refused (WinError 10061) in the development execution environment on 2026-12-28. Parsing and failure behavior were tested offline; actual service connectivity, dynamic Codal statement extraction and accuracy of live output remain unverified. Run in an environment legitimately able to access the public services. No API credentials, trading accounts or bypasses are included.

Optional legacy importer: install finpy-tse in a compatible Python environment and run:

    python fetch_tse.py "فولاد" 1402-01-01 1405-09-01 foolad.csv
    python iran_market.py analyze foolad.csv --symbol "فولاد" --price-basis raw

## Agent workflow

Use skills/iran-market-research/SKILL.md and agents/roles.md with Claude Code, Codex or a compatible agent harness. The CLI provides auditable evidence. Optional independent LLM specialists (technical, fundamental, order flow, macro, risk, review) plus coordinator use an explicitly configured OpenAI-compatible HTTPS endpoint. Review the report for private information before sending it to the provider. Set IRANMARKET_LLM_API_KEY in your environment; use no credentials in code or command arguments.

    python llm_agents.py data/foolad/research.json data/foolad/agents.json --model MODEL_ID --endpoint https://YOUR_TRUSTED_PROVIDER/v1/chat/completions

The optional live LLM requests are untested; there is no evidence that LLM opinions improve accuracy. Missing sources are reported rather than silently extrapolated. Macro/news collection remains user-supplied; an agent can use its authorized retrieval tools.

## Historical validation (actual archived data)

Five Iranian equity files from the research dataset [DeepNet-dataset](https://github.com/alireza-jafari/DeepNet-dataset) (Alireza Jafari and Saman Haratizadeh, 2022, Predicting the direction of stock price movement using a directed graph attention network). Raw archive is not redistributed. The source is external research, not a current exchange feed. The sample covers 2017-01-01 to 2021-06-30, with a fixed chronological holdout starting 2020-02-20. Source file names and SHA identifiers are in examples/benchmark-provenance.json.

Download the five source CSV files independently from the cited repository, then run:

    python normalize_archive.py PATH_TO_SOURCE_FILES data/validation
    python benchmark.py data/validation/series0.csv data/validation/series1.csv data/validation/series2.csv data/validation/series3.csv data/validation/series4.csv

Fixed prior-session SMA20/50 directional research model: pooled holdout 1395 predictions; 55.05% direction accuracy vs 49.89% training-majority baseline. This is historical direction classification, NOT a tradeable strategy result, not a forecast guarantee, and not a test of the LLM agents. Historical source price reference/adjustment basis is not independently verified. Survivorship, selected universe and non-independence can distort the results; no claim of generalization or statistical significance. See examples/historical-benchmark.json for all metrics.

## Offline data and conservative backtests

UTF-8 CSV: date (Gregorian ISO), open, high, low, close, volume. Optional: prev_close (benchmark only), buy_blocked, sell_blocked (true/false; missing = unknown), real_buy_value, real_sell_value, real_buy_count, real_sell_count. Check IRR vs toman and price basis; for executable backtests use appropriate raw prices and independent corporate-action accounting. Adjusted prices are not executable.

    python iran_market.py screen data --as-of 2026-12-27
    python iran_market.py analyze foolad.csv --symbol "فولاد" --fundamentals context.json --macro macro.json
    python iran_market.py holdout foolad.csv

Optional JSON facts: {"published_date":"2026-12-01","source":"source URL","facts":{"metric":"value with units"}}.

Execution simulation uses prior close / next observed open, explicit fee and slippage assumptions, participation caps, range validation and optional queue-block flags. Strict default refuses fills with unknown queue state. --allow-unknown-execution is illustrative, never a confirmation of liquidity. Default fees are hypothetical, not official. No actual historical queue position, authoritative price limit/halts/calendar engine, dividend/split, delisting, tax, multi-asset portfolio, or real orders. Maintain separate validation before use.

## Source documentation & inspiration

- https://github.com/TauricResearch/TradingAgents
- https://github.com/HKUDS/Vibe-Trading
- https://github.com/tradermonty/claude-trading-skills
- https://github.com/wshobson/agents
- https://github.com/ARahimiQuant/finpy-tse
- https://github.com/Glyphack/pytse-client
- https://github.com/solitraderbusiness/tsetmc-mcp/blob/main/docs/endpoints.md
- https://github.com/amirziveh/codal-skill
- https://www.tsetmc.com/
- https://codal.ir/
- https://github.com/alireza-jafari/DeepNet-dataset

## Scope and safety
Research only. No account connection, credential collection or automatic orders. Code can be improved and tested with verified current data; no claim of profitability. This is a research release, not a production-ready financial advice tool.

## GitHub bundle
The full directory layout, tests and agent skills are in IranMarketLab-v0.2.0.zip. Extract it before running commands requiring examples/, tests/, skills/, or agents/. Core Python source is also available individually.
