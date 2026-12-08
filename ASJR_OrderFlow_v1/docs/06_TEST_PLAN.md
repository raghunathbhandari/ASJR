# 06 — Tests and acceptance

## Regression commands
```bash
cd /root/trading/ASJR/ASJR_OrderFlow_v1
P=/root/trading/venv_new/bin/python
$P -m unittest discover -s . -p 'test_*.py' -v
$P -m unittest discover -s tests -v
$P -m py_compile engine.py collector.py server.py gapfill.py referencefill.py tickbackfill.py swingprofile.py futuresfeed.py
# if node available:
for f in web/*.js; do node --check "$f" || break; done
```
Tests cover quote classification, volume/area, OHLCV merge, both tick streams and deduplication/live precedence, previous session schedule, reference chart history, swing volume conservation/anchor, watchlist migration/disable, expiry choice, CME date, futures history without live ticks, fixed references across restart. Python results not independently captured by AI; operator screenshots demonstrate deployment/live features, not proof every test passed. JS syntax/synthetic helper checks passed at respective code commits; full browser/device tests pending.

## Observed acceptance evidence — Dec 4 2026 UK
Operator screenshots/log excerpts (not independently queried by AI):
- COHR D0 OHLCV recovery 232m; D-1 RTH 390, post 240, D0 pre 330; later true overnight 470m; chart continuity restored. TV indicative feed vs IBKR minor price differences.
- MESZ6 live chart at 21:12: last trade 0.8s, earlier bar than delayed TV; not a latency benchmark. Real-time source difference likely. At 21:16 1440 trades, inferred +233 delta, 0.1% unknown; at 21:41 5943 trades, +197, 4.2% unknown; these are coverage samples, not accuracy measurements.
- MES at 21:40: RTH H 7383.75/L 7278.25 exact TV screenshot match. Fixed CME PDH 7431.75 / PDL 7315.50. Swing POC 7410.38 vs TV 7410.50; VAH 7423.50 vs 7425.25; VAL 7332.50 vs 7330.75. OHLCV 1329m, ticks 10m, pending 1319m; partial, not a full session.
- MES at 21:41: 23/24 bubbles visible when zoomed, user approved. Countdown and muted historical dots observed working. Stocks visually approved previously.
- No evidence MNQ live, overnight on other stocks, all-disable/re-enable across restart, expiry rollover, or prolonged stability verified.

## Remaining checks before research reliance
1. Full regression suite, startup, logs, reconnect and disable/re-enable; confirm disabled data row count stops increasing, preserved history and no new history job. Add duplicate root with Futures flag, select disabled ticker without subscribing, all disabled valid.
2. Compare matched minute/contract/timezone and TWS trades over a defined interval; verify volume and quote age. Chart can be complete while delta is partial. Historical tick pages, empty tail retry, pending count and data gaps must be visible.
3. Verify RTH lines before/after 16 ET, next CME date, restarts, weekend/holiday and early close; fixed PD levels not moved by late recovery. Validate overnight/anchor handling.
4. Compare swing estimate against same Pine settings and same cutoff/feed, not different continuous-contract adjustment. Confirm total-volume conservation. Compare side histogram only on matching tick interval.
5. Browser zoom/pan, price alignment, countdown, label separation, 1/5/15m, mobile, version links. No stock style changes. Check futures coverage label undefined issue.
6. Monitor disk, memory, CPU, SQLite WAL and historical pacing; verify entitlement, account-wide subscriptions, gateway upgrade and safe private access. No raw cleanup until retention implementation tested.
7. Research strategy with historical replay and out-of-sample sessions; no order placement until separately designed and approved.

Mobile security regression: `python -m unittest test_mobile_access -v` exercises actual ASGI host/origin gates without connecting to broker. Exact configured HTTPS hostname accepted; other hostnames/wildcards rejected, cross-origin/missing-origin writes rejected, existing loopback HTTP works, demo stays loopback-only. Operator test needed after deployment; do not claim mobile browser passed until verified.

## Dec 5 — Standard chart UI
Dec 5 UI: JavaScript syntax and simulated successful navigation/failed-selection rollback passed. Real browser tests pending: MES→COHR→MES fresh document and correct price/scale/profile, timeframe/view retained, no stale poll overwrite, watchlist add/retype, disabled ticker, watermark, diagnostics, phone sizing. Static changes do not require backend restart.

## Dec 6 — Mandatory IBKR latency and slippage acceptance gate (paper only)

Requested by operator for ASJR OrderFlow before live MES or stock execution. Initial MES plan: hard-coded one contract, 10-point SL, 10–15-point TP; quantity restriction is a separate implementation gate. This section is a requirement, not a claim of implementation or measured performance.

### Code review findings (main, Dec 6)
- visual_trading.py record()/finish() (lines 455–467 at review): SQLite journals request start epoch and latest state, but not exact per-broker-send/callback timestamps or fill/slippage history.
- ack()/cancel_wait() (474–494): 100 ms polling and 8 s timeout; observed application acknowledgement is not exact IBKR callback arrival. placeOrder() return is local, not evidence of broker acknowledgement or execution.
- command() (566–660): preflight reconciliation, individual parent/SL/TP sends, modification, cancel and close must be timed independently. Modification also has a 250 ms sleep and fresh broker snapshot; preserve this confirmation and all existing safety guards.
- server.py chart_health measures chart API processing latency, not broker order latency. activity_events.py currently exposes limited safe lifecycle events; these are not a persistent execution benchmark.

### Required private, persistent structured telemetry
- Every discrete outbound IBKR request (including connect, contract/history/positions/open/completed orders, subscriptions and cancellations, order submit/modify/cancel/close) and each correlated response/completion/error/timeout: record operation, client ID, request ID where available, unique correlation ID, contract/conId, order ID/permId/orderRef/parent ID and bracket leg where applicable, PAPER/LIVE mode, status and timestamp. For streaming subscriptions, record request, first callback, disconnect/reconnect/cancel and response counts; retain per-message receive timestamps in the relevant private market-data stream or bounded/rotated telemetry, not unbounded duplicate tick logs. Unsolicited callbacks must be labelled rather than assigned a false request. No account numbers, credentials or raw sensitive payloads in browser/Discord logs.
- Trade timeline: UI click (optional, client clock explicitly labelled), server receive, preflight start/end, exact outgoing send per leg, incoming openOrder/orderStatus and errors (distinguish local/synthetic events), confirmed broker working status, execDetails for each fill including broker-reported execution time separately from local receipt, commission callback, final response to UI. Log cancellation/modify acknowledgements and uncertain outcomes, duplicate events and late callbacks; do not infer fills from order status alone. A bracket acknowledgement is complete only when required legs have positive evidence per existing rules.
- UTC wall time to milliseconds or better, display Europe/London with offset; use monotonic_ns for elapsed durations on same process, never subtract independent clocks without synchronization. Retain persistent correlation across restarts; mark unavailable timings, don't invent them. Record send-to-first-broker-response, send-to-working, send-to-fill, fill-to-local-receipt only where clocks support it, and full server handling time separately. No polling-delay contamination of callback receipt measurements.
- At order decision/send record freshest bid, ask, last, quote timestamp/age, market/limit/stop order type, submitted price and side. For marketable orders use send-time ask for buys and bid for sells as executable benchmark; for limit orders record submitted limit and fill wait separately; for triggered stops report stop-trigger price and actual fill (also quote benchmark if available). Adverse slippage = fill minus reference for BUY, reference minus fill for SELL. MES points, ticks (0.25 point), USD ($5 per point per contract), commission separate; aggregate partial fills by weighted price. Missing/stale quotes labelled, no invented benchmark. Paper slippage is simulated, not evidence of live execution quality.
- Persist append-only event records outside transient activity buffer, bounded disk retention/rotation with preservation of full paper-trade audit and export. Logging failure, queue overflow, incomplete/unknown events must be visible; no silent loss of execution audit. Avoid blocking network callback paths; test logging overhead and disk/CPU use. UI/Discord get sanitized summaries only.

### Paper acceptance report
Per order leg and completed round trip: expected vs actual fill, request and first genuine broker response timestamps (UK), acknowledgement/fill latency ms, cancellation/modify latency, slippage points/ticks/USD, fees/net P&L, outcome, missing data. Aggregate count, p50/p95/p99/max, rejects/timeouts, uncertain/duplicate responses, missing-telemetry count and slippage distribution by action/order type/session. Separate limit resting time from communication latency. Include opening volatility and quiet periods. Test BUY, SHORT, SL, TP, manual CLOSE, modification, cancellation, repeated clicks, partial fills (where applicable), rejection, gateway disconnect/reconnect, delayed callbacks and restart reconciliation. No new live routing or relaxation of existing safeguards; live readiness requires measured paper evidence and separate operator approval. No numeric latency threshold assumed without measurement. No code change or paper benchmark completed as part of this review.

## Dec 6 — Institutional UI and paper safety acceptance
- Operator reports UI good so far. Prior source syntax, both-theme palette assertions and pure Renko tests passed; full browser/mobile and VPS regression not independently verified.
- Verify five picker options, correct icon/name/checkmark, keyboard and touch operation, persisted choice, neutral Manage Tickers. Verify Green/Purple and MONK directional semantics across linked displays; candle direction may differ from delta.
- Compare actual OHLC/Line with source bars, Balloon with captured trades, Footprint with source quantities/unknown/POC/delta. Renko tick-rounded size, two-box reversal, completed closes only, actual source-time mapping, empty state and no fabricated per-brick delta. Verify actual market price and order overlays/dragging across modes and no additional IBKR imports on switching.
- Dec 6 local MES BUY LIMIT draft quantity 1, TP/SL drag and OK validation passed. Submission correctly blocked by unresolved prior MES/unscoped request; no broker order sent. Fresh broker reconciliation necessary before further submission tests. Not evidence of broker acknowledgement, fill, latency or slippage. No test order without operator approval. Mandatory one-contract backend enforcement and audit still pending.

## Dec 6 — Controlled primary-Mobile coexistence acceptance
| Test | Observed outcome |
|---|---|
| Old entitlement, mobile logged out | COHR TRADES 100, BID_ASK 112; API handshake passed |
| Old entitlement, primary Mobile logged in | API connected; COHR TRADES 10187 explicit different-IP failure; BID_ASK not reported |
| New secondary entitlement shared to existing paper login, primary Mobile logged in | COHR TRADES 100, BID_ASK 112; no restart |
| Existing worker | 25 successful MES historical BID_ASK pages, advancing cursor, 349–493 ms per supplied response, ~25s pacing |
| Latest health | Zero FAIL; closed-hours live stream checks SKIP; API/backfill/paper PASS |

Operator-provided historical evidence, not independent AI execution. Pass for tested historical access, not live market, full coverage or order submission. Next actual CME open: verify fresh Last/BidAsk while primary Mobile logged in, active/desired symbols, session rollover, parallel history, actual missing data recovery and deduplication, CPU/RAM/disk, no competing codes. Existing unresolved journal remains blocked. No restart just to test. Future conflict regression: 10187 + different-IP text must classify as competing access rather than generic permission; 162 without that text may be other causes; 10197 handling and explicit recovery evidence, no false recovery from handshake alone. Dedicated mechanism not implemented.

## Dec 7 — Transaction Report UI and acceptance
Dedicated menu beside Paper Account Orders in Institutional V1, Visual Full and Visual V1. Defaults to today's UK calendar date on open; inclusive From/To date search (up to 366 days), Today reset, symbol table filter, 15 rows per page, per-currency realized gains/losses/net and reported fees above the execution table. Entry time/price and gross estimate when matched, exit/execution time/price, quantity, side and broker realized P&L. Unknown values use a dash; totals are available broker records, not guaranteed full daily statement; no fabricated win rate. Report is read-only and requires verified single DU connection. New files transaction_report.py, test_transaction_report.py, web/transaction-report.js; existing private visual_requests.sqlite stores execution data. Test date range, duplicates, cross-account exclusion, known MES gross and unknown prior cost; verify UI on desktop/mobile and compare actual fills to IBKR. Backend tests and broker/browser acceptance pending. No order actions or Gateway restart. Controlled BOT restart after tests and broker state verification. 

## Dec 7, 21:43 UK — Dedicated Transaction Report page
Replace report modal with a full-width responsive standalone /static/transaction-report.html (new browser tab from trading menu; original chart remains open). Shared transaction-report.js now mounts into page, dedicated stylesheet, back-to-chart link restricted to existing same-origin trading routes. Default UK today and inclusive From/To search; symbol search, per-currency P&L and fee summary, 20-row paging. Tabs: Closed trades (matched exits or non-null broker realized P&L, partial exits are separate records), All executions, Gains and Losses (broker-confirmed sign only). Table separates entry/exit and actual fill details, unknown values show dash. Date summary covers all symbols, tabs/symbol filter only the table; no claim of complete history. Existing API, private persistence, trading/order management and chart calculations untouched. Static-only deployment; hard refresh trading page, no BOT or Gateway restart if already on backend report release. Verify menu opens new tab, date defaults/search, tabs, back link, mobile table scroll and broker P&L against IBKR. Browser acceptance pending.

## Dec 7, 21:58 UK — Fix blank Order Management page
Confirmed root cause: an unescaped apostrophe in the single-quoted HTML string (Chart Orders title) causes a JavaScript SyntaxError before any UI can render. Removed the apostrophe; parsed repaired script successfully. Dedicated page now includes static headers, summary, tabs, table and disabled actions before JS initializes, avoiding a blank page and preventing action before a broker snapshot. Defaults to Running Positions; Working Orders, Filled Orders and all existing account-wide individual Close/Cancel, Cancel All, Close All and stale-request safeguards retained. Close is shown on current positions only, not historical fills. Filled history is broker-available, not guaranteed today-only; Transaction Report defaults to today's UK dates for historical closes/P&L. No backend or broker changes. Static asset cache-bust; no BOT/Gateway restart. Actual browser and broker acceptance pending.

## Dec 8 — P1a offline validation
Local `python -m unittest test_v2_state -v`: 7 passed; py_compile passed. Exact tested source blob hashes verified before commit. No runtime, browser, broker or full V1 regression tests performed; P0 baseline pending. See V2 plan.

## Dec 8 — Separate V2 project directory (operator requirement)
All new V2 implementation and tests live in `ASJR_OrderFlow_v2/`, a sibling of `ASJR_OrderFlow_v1/`. Preserve V1 as operational reference; V1 runtime code, static UI, service scripts, private data, existing port 8765, and IBKR connection owners remain unchanged. V2 uses a future explicitly approved integration boundary to reuse the existing collector and paper order owner; it must not launch a duplicate collector or broker execution connection. The current V2 files are offline only. The V2 plan in the new directory is authoritative; V1 documentation is historical with this relocation notice. Runtime integration and deployment remain pending testing. No VPS action or restart. Test from new directory: `python -m unittest test_v2_state -v`. Prior 7/7 offline test results are recorded; unchanged source and test blobs are relocated, not re-tested in this commit.
