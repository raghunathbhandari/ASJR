# ASJR OrderFlow V1.2 — Next-phase development requirements

**Status: DRAFT — collecting requirements; awaiting Raghu's explicit phase approval.**
**Opened:** 6 December 2026 (UK). This is the single working requirements register for the next development phase. Keep adding new requirements here before starting implementation. Existing technical documents remain supporting references. A documented requirement is not a deployed feature.

## 1. Objective and scope

Make our own ASJR OrderFlow platform reliable for manual IBKR MES futures and spot US stock trading, with mobile access, reliable order reconciliation, measurable execution performance and a paper-only validation gate. Preserve the approved Full Chart MONK interface and existing volume profile, delta and five-step ASJR VP/OrderFlow research workflow. Do not introduce automatic strategy execution in this phase.

## 2. Confirmed operator requirements

| ID | Requirement | Status |
| --- | --- | --- |
| R01 | Total planned capital USD 10,000: 25% (USD 2,500) in IBKR margin account for MES; 75% (USD 7,500) in IBKR cash account for spot stock buy/sell. Not yet confirmed funded. | Agreed; funding later |
| R02 | Manual MES BUY/SELL (long/short) and manual CLOSE. Stock BUY/SELL/CLOSE for long-only cash-account trading; selling must not unintentionally short. | Agreed; verify |
| R03 | Futures opening quantity hard-coded to exactly 1 contract, not editable. Enforce at backend submission and aggregate working/open exposure, including rapid/repeated clicks and overlapping requests. Protective and closing orders must reduce exposure, not open a reverse position. Do not restrict a necessary safe exit of an anomalous larger position; block new entries and require reconciliation. Stocks retain configurable quantity. MES is the initial live futures instrument; no expansion to other futures without approval. | Agreed; implement |
| R04 | Initial MES stop-loss 10 points (USD 50 gross planned risk); profit target 10–15 points (USD 50–75 gross). MES tick 0.25 points, USD 1.25/tick. Protective SL/TP on correct side for long and short. Risk can exceed planned amount due to gaps/slippage. | Agreed; verify/implement |
| R05 | No increase above one MES contract until at least 100 winning trades and positive aggregate net P&L after fees; scaling requires separate operator approval, never automatic. | Agreed |
| R06 | Log each IBKR request and correlated response with exact send and receive timestamps, elapsed latency, action, status and IDs; persist across restart. Capture execution and slippage for paper trades. UK time display, millisecond resolution or better. | Agreed; implement |
| R07 | Historical backtesting/replay and paper testing before live trading. Review execution latency, slippage and all safety/recovery scenarios. Begin live only after operator approval and margin/permission verification, using planned minimum capital and one MES contract. | Agreed |
| R08 | Collect all phase requirements in this document. Do not start phase implementation or deploy until operator explicitly confirms the complete requirements. | Agreed; current gate |

| R09 | Prioritize MES historical recovery first: obtain maximum available OHLCV and both TRADES/BID_ASK tick streams for the two displayed completed CME sessions, validate reference levels and report per-session coverage before Monday trading. Do not let COHR/MNQ failures starve MES. | Agreed; immediate operational priority / next-phase scheduler improvement |

## 3. Order management and safeguards

Proposed implementation/acceptance details supporting R02–R04 (review with operator before coding):
- Maintain manual limit and market orders, bracket entry/SL/TP, modification, cancellation and close controls. Use broker-side protective stop and verify actual broker state for each bracket leg. Never assume local placeOrder return is a broker acknowledgement.
- Preserve existing idempotent request IDs, serialized submission, contract/expiry checks, ownership checks, maintenance guards and positive-evidence reconciliation. Prevent repeated submissions and accidental reversal.
- Reconcile positions, open/completed orders and execution evidence on startup/reconnect, including orders entered outside ASJR. Block new orders when state is uncertain; do not retry ambiguous order submissions blindly. Verify cancel/fill race and emergency flatten behaviour without losing protection or over-closing.
- Preserve existing approved chart labels and manual interaction: BUY/SELL entry label with quantity, price and running P&L; SL/TP prices and estimated monetary P&L; individual cancellation/close controls with safe role-specific behavior. Do not remove the protective stop from an open position without an approved safe policy. UI and server must agree on broker-confirmed state.
- Explicit PAPER/LIVE mode and account identity/route validation. Current pilot connects to a single DU paper account through port 4002; no live route now. Future cash/margin account selection and separate risk checks must be validated before live approval. Futures must have sufficient current margin; cash stock orders must respect settled funds/T+1.
- Track gross and net realized P&L, running unrealized P&L, fees, trade count, winning trade count, drawdown and account risk. No assumed live prices or broker fees. Avoid using hypothetical account balances as real broker equity.

## 4. IBKR request/response and slippage audit

Full technical acceptance detail is already recorded in [06_TEST_PLAN.md](06_TEST_PLAN.md#dec-6--mandatory-ibkr-latency-and-slippage-acceptance-gate-paper-only). R06 is the governing requirement here.

Record each outbound API request and correlated response/completion/error/timeout. Include connection, historical and contract requests, subscriptions/cancellations, positions, open/completed orders, order submit/modify/cancel/close; for streams capture first response, lifecycle and counts and preserve incoming message timestamps in bounded/rotated telemetry. Distinguish unsolicited events and locally generated order states.

For every trade, record server request receipt, preflight time, each broker send (entry/SL/TP), first genuine broker response, working/ack status, fill receipt and broker execution time where provided, commission, final outcome and UI response. Use UTC timestamps plus Europe/London display with offset and monotonic elapsed time within a process. Never subtract unsynchronized clocks. Correlate request/order/permId/orderRef/contract IDs, including restarts and late callbacks. Keep private durable audit records, bounded/rotated and exportable; sanitized summaries in UI/Discord. Detect missing telemetry and logging failures.

Slippage: save decision/send-time bid, ask, last, quote timestamp/age, order type/side, submitted price and actual fill; for marketable orders compare to executable ask for buy/bid for sell; for limit orders separate resting time from latency; for stops compare trigger and execution. Adverse slippage = fill - reference for BUY, reference - fill for SELL; report points, ticks and USD. Fees separate; missing/stale references explicitly flagged. Paper fills/slippage are simulated and cannot guarantee live results.

Report per trade/leg: timestamps, ack and fill latency, expected vs actual fill, slippage, fees/net P&L, outcome. Aggregate average, median, p95/p99/max, rejects/timeouts, missing/uncertain events and slippage distribution; compare opening volatility and quiet sessions.

## 5. Testing and deployment gates

- G0 — Requirements approval: operator reviews this document and approves the phase scope. No phase coding/deployment before approval.
- G1 — Implementation/regression: unit and integration tests for fixed futures quantity, cash stock quantity, long/short bracket levels, ownership, account route, duplicate requests, modify/cancel/close, order/fill correlation, latency calculation, slippage arithmetic, persistence, redaction, reconnect and restart. No live routing.
- G2 — Historical replay/backtest: evaluate the existing five-step setup and 10-point SL/10–15-point targets on available MES data; document coverage, feed assumptions, fill model, fees and ambiguous intrabar ordering; avoid lookahead. Backtest results separate from actual paper results.
- G3 — Paper deployment and execution tests: deploy only after operator approval and regressions; existing DU account, simulate/track USD 2,500 MES risk budget. Test BUY, SHORT, TP, SL, CLOSE, modify/cancel, repeat clicks, rejection, late/duplicate callbacks, disconnect/reconnect, restart, and opening volatility. Verify phone interface, logs, broker positions/orders, margin preview and telemetry. Paper results are not live execution guarantees.
- G4 — Review measured evidence: reconciliation, safety, logging completeness, actual paper fill latency/slippage, net performance, failure recovery and VPS overhead. Obtain explicit operator acceptance. No arbitrary latency targets assumed.
- G5 — Live readiness (separate approval): verify IBKR permissions, account configuration, live market data, current margin and available funds, safe routing, stops and emergency process. Planned one MES contract; no scale-up until R05. Do not activate live merely because paper tests passed.

## 6. Existing code baseline (reviewed 6 Dec, main)

- [visual_trading.py](../visual_trading.py): manual paper-only client, single DU account, supported MES/MNQ/COHR, current generic quantity validator 1–100 and caller-provided quantity in brackets. One-contract futures requirement is not currently enforced by this validator. Current journal records request start epoch/latest state; acknowledgement loop polls at 100 ms with an 8 s timeout. Not exact callback latency.
- [server.py](../server.py): existing chart API latency measures application processing, not IBKR execution latency.
- [activity_events.py](../activity_events.py): limited sanitized paper lifecycle log, not complete persistent broker audit.
- [10_VISUAL_TRADING_V1.md](10_VISUAL_TRADING_V1.md): approved chart and trading baseline; actual paper and browser acceptance still pending.
- [06_TEST_PLAN.md](06_TEST_PLAN.md): existing regression plan and detailed timing/slippage acceptance requirements.

No new phase code or deployment performed by creating this document.

## 7. Open decisions for phase review

These are not blockers to collecting further requirements; do not assume approval:
- Whether 10–15 point TP is a default/range or fixed selectable preset; treatment of SL/TP distance from actual market fill versus requested entry and whether later manual changes are restricted.
- Paper sample size and minimum acceptable metrics before live, separate from 100 winning trades scaling milestone; definition/counting of eligible winning trades (paper vs live, net after costs).
- Daily loss limit, consecutive loss limits, session cut-off/overnight restrictions, and any additional margin buffer.
- Market data/latency log retention and reporting/export format; acceptable latency/slippage thresholds after paper baseline.
- Final live routing/account identifiers, broader stock universe, and emergency protection/flatten policy.
- Whether strategy checks should remain human confirmations or become software entry guards (no automatic execution approved).

## 8. MES historical recovery priority (R09)

- Immediate target: Sunday 6 Dec, prepare MES for Monday 7 Dec 2026. Keep MES enabled; if temporarily disabling COHR/MNQ via Manage Tickers, explicitly recognize that this pauses their data collection/recovery, not broker orders or positions. Do not interfere with order reconciliation or existing protection. No restart or deployment is required merely to change data-collection selection.
- Verify exact active CME contract/expiry and both previous displayed CME sessions (expected Dec 3 and 4 before Sunday reopening; verify using broker calendar). Recover official OHLCV first, then historical trades and quotes within IBKR pacing limits; continue resumably without overwriting live captures. Confirm previous-day high/low, available session/overnight levels, VP/POC/VAH/VAL and inferred delta with matching session and coverage. New session levels remain provisional until relevant data arrives.
- The current FUTFILL sessions=2 event indicates retrieved schedule/session metadata, not completed OHLCV or tick coverage. Use per-day coverage counters, actual completed-window events and fixed/pending reference status. Do not claim full data or accurate tick-derived profile if any required coverage is missing.
- Next phase: MES-first scheduling with bounded retries, progressive backoff and classification of transient/permanent failures; make sanitized IBKR error code/description and per-instrument progress visible. Keep fair scheduling after MES readiness so other symbols can recover; never fabricate or silently mark missing data complete. Retain IBKR pacing and existing safety guards.
- Observed Sunday logs: COHR OVERNIGHT BID_ASK and TRADES windows on Dec 4 at 08:35/08:40/08:45 GMT repeatedly fail with RequestError; actual broker reason remains unknown. MES and MNQ FUTFILL events do not establish completion. No VPS changes or download completion verified by this documentation update.


## Periodic health summary and error alerts (R10)

- Operator clarified 6 Dec: Discord is already used for error/action-required notifications. Retain existing watchdog fault/recovery notifications; do not send routine five-minute health messages to Discord.
- Publish a compact sanitized health summary of each activity every five minutes, including UK timestamp, overall/check status, Gateway/IBKR API, BOT/collector, Web API, database, resource usage, live streams, historical recovery by instrument (MES first: successful requests, received ticks/bars, response latency, pending coverage, error codes/retry), and paper connection/unresolved request count. Later include aggregated execution latency/slippage when implemented; no sensitive account/order details, prices, raw logs or secrets. Explicitly mark stale/unavailable data and distinguish idle/closed market from failure. Keep bounded summary history or use Git history; no raw tick data.
- Current implementation: watchdog timer checks approximately every 30 seconds; separate publisher timer checks approximately every 60 seconds, but incident_report.publish suppresses unchanged reports within the same hour. It only writes to a separately configured and verified private repository, not public ASJR. Five-minute routine checkpoints and detailed historical activity metrics are not yet implemented. Actual VPS timer and private destination configuration remain unverified.
- Preserve private-only publication and bounded retry/no interference with live trading; do not enable public repository publishing. This is a documented requirement awaiting implementation approval, not a deployed change.

## 9. Change log

- 2026-12-06: Initial consolidated draft, R01–R08, reviewed source baseline, paper telemetry requirement and approval gates. Awaiting further operator requirements and final confirmation. Documentation only.

- 2026-12-06 09:41 UK: R09 added; MES data recovery first and historical error/retry/coverage improvements. Documentation only.

- 2026-12-06 09:43 UK: Operator explicitly approved a limited MES history/logging improvement ahead of the broader phase. Code changes: MES-first eligible historical work, per-window progressive retry and route-level permission/unsupported cooldown, pacing cooldown, safe broker error code/category plus private diagnostic detail, page counts and elapsed request time, futures schedule/bar response counts. Existing chart coverage remains the readiness measure. No execution code or live routing changes. Broader phase remains awaiting approval. Regression tests added; VPS execution and deployment not verified.

- 2026-12-06 10:13 UK: R10 recorded: five-minute private Git health summaries; Discord remains for errors/action-required and recovery. No runtime changes.

- 2026-12-06 10:37 UK: Operator approved R10 limited reporting update. Publisher now uses five-minute checkpoint buckets plus status transitions, refuses stale health snapshots, includes observed bounded five-minute historical activity per symbol and current MES scheduled tick-job progress for up to two dates. The existing 60s publisher timer retries uploads; no change to Discord fault/recovery alerts or execution. No raw logs, account IDs or prices published. GitHub destination must be separately configured/verified private and connected to AI. Current coverage is scheduled windows, not total required market ticks; observed activity may be incomplete after restart/eviction. VPS deployment, actual timer and destination not verified; tests added. Remaining broader metrics (including order latency/slippage) await separate implementation.

## Institutional V1 workspace (R11)
- 6 Dec: operator approved separate G7FX-inspired charting workspace; default landing Visual Full (Charting & Trading); future versions in left navigation. Keep the approved shared visual-v1.js and visual_trading.py order workflow unchanged. New workspace reuses the existing chart state, reference level styles, exact futures base bins, inferred trade classification; visual grouping when zoomed out explicitly indicated. Light footprint (sell / thin OHLC / buy / per-price delta bars and numbers), bar delta strip, right captured volume profile, left estimated captured VWAP context and approved trade panel, captured live tape, read-only L1 ladder. No synthetic DOM depth; Level 2 requires separate entitlements/subscription and is deferred. Tape reads bounded recent captured trades/quotes only, not reconstructed historical tick tape. Missing footprint or depth is blank, not zero. No new strategy or trade signal implemented; no execution or quantity guard changes in this UI phase. Root route now redirects to default Visual Full; explicit legacy view query still opens original chart. Browser and VPS tests pending, new API/root require controlled BOT restart after checking active orders; Gateway restart unnecessary.

- 6 Dec 14:17 UK: Institutional V1 Dark/Light analytical theme approved; default Dark, per-browser persistence, same execution logic, no change to data calculations or broker API. See [Nepali reading and paper trading guide](12_INSTITUTIONAL_V1_GUIDE_NP.md). Static asset versions incremented; browser verification pending. No runtime restart needed.

- 6 Dec 14:34 UK: Institutional V1 top-right selected candle readout: OHLC, UK timestamp, signed open-to-close percentage; latest available bar by default, crosshair selection on actual candle, revert on pointer leave, refresh updates values, both themes. Read-only frontend, no trading logic/API changes; browser validation pending.

- 6 Dec 14:38 UK: Move Institutional theme selector from top toolbar into left ASJR menu immediately below Settings; keep saved preference and chart logic unchanged. Static UI only, no restart; browser verification pending.

- 6 Dec 14:44 UK: Institutional V1 candle palette selector below Theme in left menu, independent saved browser preference. Seven bullish/bearish presets including original green/red and Monk red/yellow. White/gold candles get contrast outlines on light theme. Only candle bodies/wicks change; analytical colours, order controls, data and backend unchanged. Browser acceptance testing pending; no restart needed.

- 6 Dec 14:51 UK: Correct MONK candle preset to bullish yellow (#e8c64d), bearish red (#db4b51). Menu label follows bullish/bearish order; saved preset key unchanged. Static renderer only; no restart needed. Browser verification pending.

- 6 Dec 14:54 UK: Expand saved Institutional candle scheme to full directional colour scheme (bullish/buy/positive and bearish/sell/negative). Apply to candles, footprint cells/quantities, row and candle delta, profile accents, DOM bid/ask, tape, OHLC change, delta metric, directional reference accents, selected BUY/SELL, TP/SL and P&L. Preserve neutral/structural colours and health/errors/pending semantics. Shared visual renderer only uses optional CSS variables with original defaults in other views. No trading logic/backend changes; browser verification pending; no restart.

## Dec 6 — 15:29 UK current checkpoint (requirements gate unchanged)
Institutional icon chart picker, Normal/Footprint/Balloon/Line/close-based Renko, corrected directional palettes, neutral Manage Tickers completed in source; user reports good so far. Latest local MES LIMIT draft and TP/SL drag validated but blocked at submission by prior unresolved MES/unscoped request; no broker order sent. This is a successful local safety gate, not an execution benchmark. Positive-evidence broker reconciliation before further paper submission tests. R03 fixed quantity, R06 complete telemetry, full paper/replay validation and live gates remain pending; no phase approval inferred from UI acceptance. Current detailed handover in 08_AI_SESSION_HANDOFF.md.

## Dec 6 — Separate pending-order setting (paper only)
Settings includes `Allow create multiple pending orders`, tick/untick, saved to existing SQLite visual_settings. Default ON preserves existing behavior. ON permits at most one confirmed active bracket per ticker, subject to the existing Multiple paper trades switch and positive-evidence request guards; OFF blocks new entry when a different ticker has a pending entry/orphan order or any unresolved journal request. Protective exits on a confirmed owned position are not themselves pending entries. Existing Multiple paper trades OFF remains stricter (one active order/position globally). No setting cancels existing orders, bypasses unknown requests, permits same-ticker stacking, or changes execution mode. Existing unresolved request issue remains separate. The future one-contract quantity hard lock remains a separate requirement. Backend and all three manual paper settings dialogs updated. JS syntax checked; Python regression tests added but VPS execution pending. Controlled BOT restart after tests and after verifying broker orders; no Gateway restart.

## Dec 6 — 20:43 checkpoint and proposed conflict recovery acceptance
Operator completed dedicated L1 data-user migration (four paid subscriptions, paper sharing via Client Portal); successful simultaneous primary Mobile historical tick test and existing MES backfill without restart. Current paper credentials and port remain unchanged. Primary paid subscriptions cancelled, billing overlap not verified. Validate concurrent live collection and backfill on next market open before marking live data coexistence complete.

Proposed reliability enhancement for review: explicit different-IP/competing-session classification including 10187, 162 with matching message and 10197; separate live/history status, bounded conflict retries with checkpoint preservation, no retry storm, no automatic Gateway restart, deduplicated alerts, and positive recovery evidence from actual data responses rather than handshake. Current 10187 classifier can mislabel conflict as permission. This is a requirement proposal, not implemented; no phase approval inferred. One-contract guard, journal reconciliation, measured paper execution and telemetry gates unchanged. Possible 1-year OHLCV research download separately scoped; not authorized to expand existing data jobs by this note.

## Dec 7 — Order journal reconciliation improvement (proposed)

- Reproduction case: Open Orders displays zero while Health Check still reports unresolved historical requests; Resolve & Recheck does not necessarily clear them. Treat the discrepancy as a reconciliation/diagnostic improvement, not proof that orders remain open or that they were cancelled.
- Next improvement: privately inspect each unresolved request, its action, scope, age and recorded broker identifiers; compare fresh open orders, completed orders and executions with exact ownership/account/contract identity. Show the reason each request remains unresolved and distinguish missing broker evidence from a reconciliation defect. Make the UI report before/after counts and a clear manual-review outcome when evidence is insufficient.
- Acceptance: resolve only requests supported by positive broker evidence; preserve audit history and execution safety gates for ambiguous requests. No blind resubmission, journal deletion, fabricated terminal status, or automatic cancellation. Test flat/no-open-order cases, stale PendingCancel, missing historical evidence and restart persistence; do not interfere with data collection.
- Documentation only; implementation and broker acceptance pending operator review. Keep actual operational counts, identifiers and raw evidence private.

## Dec 7 — ASJR VP mobile trade-review improvements (R12–R17, next release)

Requested by the operator on 7 Dec 2026, 14:35 UK after reviewing actual MES screenshots. Status: requirements collected for the next release; implementation and acceptance pending explicit phase approval under R08. Institutional V1 is the preferred workspace. These are chart inspection and data quality requirements, not automatic trade signals or authorization to change execution.

| ID | Requirement | Priority / status |
| --- | --- | --- |
| R12 | Candle-by-candle Delta: show signed per-bar inferred Delta in an aligned, readable panel/strip on mobile and desktop, for historical and forming candles. Keep cumulative Delta separately labelled. | First priority; verify existing strip and improve accessibility |
| R13 | Footprint visibility and inspection: show actual captured buy/sell quantities, row Delta and bar Delta when a historical or current candle is selected. Ensure the latest candle's footprint is not clipped by the right-side profile in mobile view. | High; verify and fix |
| R14 | Automatic HVN/LVN identification: identify high/low-volume zones using explicit reproducible rules on an identified profile scope. Clearly distinguish zones from exact price lines, and do not classify uncaptured price bins as LVNs. | Pending design and implementation |
| R15 | Tradable Range table: list adjacent distinct horizontal levels in price order, their distance in points/ticks and gross USD for one MES. Group coincident labels, show nearby zones and flag provisional/unavailable levels. | Pending implementation |
| R16 | Selected candle detail: show exact UK timestamp, timeframe, OHLC, total volume, inferred buy/sell/unknown quantities and Delta; selection must work by touch and remain readable. Ensure toolbar and watermark show the same actual timeframe. | Verify existing functionality and fix gaps |
| R17 | Independent data validation: reconcile MES OHLCV, Volume Profile, POC/VAH/VAL, per-bar Delta and footprint against a suitable independent CME tick provider on the identical dated contract, session, time buckets and price grouping. | High; validation pending |

### Acceptance details
- R12/R13/R16: use existing actual-trade aggregation, not invented historical footprints, candle-polarity proxies, or later cumulative Delta as entry-candle Delta. Distinguish incomplete, stale, forming and closed bars, and show unclassified volume. Maintain approved directional palettes, MONK theme and mobile usability. Test pan/zoom, latest candle, historical selection, both orientations, multiple timeframes, reconnect and missing coverage. Verify currently implemented features before duplicating them.
- R14: agree node detection thresholds, smoothing, bin grouping and profile window with operator before implementation. A true captured low-volume node is not the same as a missing-data gap. No automatic entries.
- R15: use actual chart levels (PDH/PDL, RTH H/L, VAH/VAL/POC and other applicable displayed levels; HVN/LVN boundaries once supported). Show proposed research bands below 15 points, 15 to below 20 points, and 20+ points, with an optional display toggle if approved. These bands are unvalidated filters, not trade recommendations. Distances are geometric room, not achievable profits; MES gross USD = points × 5 for one contract. Preserve existing risk rules.
- R17: compare actual captured tick VP separately from estimated two-session swing VP. Document matched time/contract, total contracts, per-price volume, bar totals, aggressor classification differences, unknown quantity, tick coverage and discrepancies. Verify internal sums before provider comparison. No claims of exact accuracy without evidence; independent feed access/cost and acceptable tolerances require operator review.
- Goal: support the real-chart five-check ASJR VP review (VP, Levels, Delta, Footprint, Entry) documented in 07_LEARNING.md and 08_AI_SESSION_HANDOFF.md. Keep actual screenshots, private runtime data, endpoint names and raw logs out of Git. Preserve paper-only execution and unresolved-order safeguards.

Documentation only; no code change, deployment or restart authorized.

## Dec 7 — shared ASJR VP review UI implementation (R12–R17)
Operator approved the chart inspection changes for this release. Shared static VP review panel across Institutional, Visual Full, Visual Trading, Futures and legacy chart versions: tap candle or use previous/next/latest, captured per-candle Delta strip, selected OHLC/UK timestamp/volume/buy/sell/unknown, exact base-bin footprint table, adjacent displayed reference distances with provisional 15/20-point research bands, and experimental HVN/LVN candidate table. Missing footprint is blank, not zero; Renko has no per-brick flow. Candidate rule is 5 contiguous observed positive bins, local extrema ≥1.5× or ≤0.5× mean of four neighbors; provisional research, not automatic signals. Thresholds, contiguous zone boundaries and chart markers still need operator review. MES range USD is geometric points × $5, not attainable P&L. Estimated off-tick levels are flagged in tick count. Institutional recent footprint fit reserves right lane; legacy footprint recent controls adjusted. Existing order and broker code unchanged. R17 independent-provider numerical validation remains pending, as does real mobile/browser acceptance. Pure JS totals/ranges/nodes smoke checks and syntax checks passed on the active chart scripts; no runtime or broker test performed. Static pull and hard refresh; no BOT/Gateway restart. Other phase requirements remain gated.

## Dec 8 — OrderFlow V2 MckV2.0 planning
Operator accepted updated UI concept and requested feature/performance plan. See [13_ORDERFLOW_V2_MCKV2_PLAN.md](13_ORDERFLOW_V2_MCKV2_PLAN.md): one shared market stream, cached session/timeframe calculations, three independent renderers plus quote table, trade panel left of footprint, native child page links, themes/levels preserved, no VP overlay text, resize/persist layout. Full depth requires entitlement verification; existing top-of-book only. Paper-only execution reuse, measured performance budget and staged documentation/acceptance gates. Planning only; no runtime changes, no restart. Implementation scope approval and baseline profiling pending.
