# Local paper journal for 0.8.0

The full project accepts a local post-session ZIP from the same public market archive after 14:00 Tehran and within 15 minutes of its synchronized timestamp. Use only sessions after December 29, 2026. The current post-close file must contain the whole 799-ID snapshot. At least 400 valid trades are required. An older snapshot, a repeated date or a changed profile is rejected. The journal reads only market records. Keep it private and preserve a separate copy of the last digest.

~~~sh
python paper080.py examples/market-report-v0.8.0.json paper080.sqlite close new-session.zip
python paper080.py examples/market-report-v0.8.0.json paper080.sqlite status
python paper080.py examples/market-report-v0.8.0.json paper080.sqlite shadow tse.sqlite prior.zip morning.zip close29.zip core.db --filings statements
~~~

Repeat close with a fresh ZIP each trading day. Shadow begins both paper portfolios in cash using the same post-study sessions, frozen ranking profile and previous session signals. It requires the historical files listed in PROVENANCE.md. Missing quotes cannot fill. It retains the opening observations and the two-snapshot execution check separately. Missing days distort the calendar. Only the recorded dates enter the replay. It uses conservative matched adjustments and extends the last trained models, with no new annual fit and no automatic switch to live use. EPS is updated from recorded days. Other filing inputs remain frozen or expire.

The source tape is checked after the session. This is a local retrospective paper comparison, with zero independently verified trades. No future paper results are included in the release. No order, schedule, authentication or network request is performed. Do not use an old journal with the new version.

# Local recording for 0.7.0

Supply a dated public tape ZIP or a local latest.csv with the matching meta.json from the same capture. Run these commands locally with the full project and dependencies. The clock must be accurate. The bundled historical report cannot substitute for a new tape.

~~~sh
python paper070.py examples/market-report-v0.7.0.json paper.sqlite open morning.zip
python paper070.py examples/market-report-v0.7.0.json paper.sqlite close closing.zip
python paper070.py examples/market-report-v0.7.0.json paper.sqlite status
python paper070.py examples/market-report-v0.7.0.json paper.sqlite shadow tse.sqlite close.zip refresh.zip
~~~

Record the first valid public quote from 09:05 to 09:10 and use a session close from 12:40 Tehran or later. Keep a separate observe entry for an intraday check. The open window rejects reception delays over two minutes. The other modes reject delays over fifteen minutes. Missing quotes cannot fill. The SQLite log rejects repeated or out-of-order snapshots and stores a digest chain. Preserve its last digest independently to detect truncation. Do not upload your journal. No background task runs by default.

Shadow recomputes both portfolios with the recorded daily observations, 2026 training cutoff, prior-close plans, real quote caps and carried exits. The log stores source evidence and a frozen policy, not independently attested fills. Unrecorded days can distort the calendar. Replays, incomplete sessions and missing confirmations do not satisfy the prospective gate. A separate documented independent review is necessary. Current status remains RESEARCH_ONLY_NO_TRADE.

# Next-stage independent paper protocol
No order placement, no broker credentials or personal portfolio access. Maintain a chronological local file with timestamp/time zone, input SHA256, exact rule/version, intended session, hypothetical limit/quantity, allocation, source timestamps, and abstention reason. Freeze a research rule and policy before observing future sessions; if not qualified (current result), record abstention instead. During a permitted future paper experiment, record public quote/book evidence at intended time, queue/limit eligibility, volume, actual subsequent prices, verified fees and realistic slippage. Unknown execution means unfilled, not a win. Track blocked exits and corporate actions with official records. Do not revise previous decisions; mark corrections separately. Evaluate over at least 60 future sessions and 100 independently evidenced completed hypothetical positions across a broad point-in-time universe with a fixed comparison and stress costs. These are minimum research checks, not guarantees. Never use live orders as a test. Existing journal verifies direction timestamps only, not this full protocol. No independent prospective evidence was available when v0.5.0 was released.
