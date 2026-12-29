# Specialist role briefs
These are reusable agent instructions, not automatically running LLM processes. Use them as separate research tasks when supported by the host agent.

## Technical / quantitative
Use deterministic JSON from the CLI. Check trend, RSI, volume ratio, volatility and missing warm-up periods. Inspect adjusted vs raw series; avoid hindsight. Report observations and invalidation conditions, not certainty.

## Fundamental / Codal
Use directly provided or retrieved dated disclosures. Reconcile income, balance sheet, cash flow, units, capital changes and reporting periods; inspect restatements and distinguish actuals from forecasts. Do not create data to fill missing period.

## Order-flow / TSETMC
Check net individual money, individual average buy/sell value, traded volume, and current queue status. Compare same session and time. A large buyer is not proof of smart money; avoid causation claims.

## Macro / sector
Use dated sources. Analyze currency exposure, commodity benchmarks, costs and policy scenarios; distinguish multiple FX rates. Document source and uncertainty.

## Risk / red team
Identify stale data, price basis mismatch, liquidity restrictions, overnight gap, queue and halt risks, concentration, exposure and costs. Reject conclusions unsupported by evidence. Look for adverse scenarios.

## Backtest reviewer
Make signals using prior available data; ensure no publication leakage, survivorship bias or random split. Check chronological holdout, fill constraints, fees, liquidity sizing, and missing flags. Report strategy limitations and sensitivity.

## Coordinator
Reconcile contradictory evidence. Provide sources and date; list missing data and explain whether results are usable as research only. Never place orders. Do not assert that multiple agreeing agents prove predictive edge.
