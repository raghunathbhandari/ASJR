# MainChart — V2.0.61 source review and implementation contract

## Release 2.0.25 — Portfolio and independent paper brackets

- MainChart and Scanner menus include Portfolio: a read-only IBKR positions view, with manual refresh, account, symbol, currency, signed quantity and broker average cost; L1 mark and estimated unrealised P&L only where a matching fresh chart quote exists. Other marks stay blank. Reuses the same account snapshot/report window, with Reports switching back to full report tabs. No trade submission or modification from Portfolio.
- Multiple paper brackets can coexist across tickers and on the same ticker in the same direction, with unique parent/child IDs, per-bracket status, fills and audit correlation. Working chart labels carry parent ID; drag and X messages carry exact leg order ID, including same-price labels. Existing orders stay visible while a new draft is created; only the confirmed chosen bracket's leg is modified. Opposite-direction brackets on an active same symbol are blocked because positions are netted, not independent long and short holdings.
- A market-close X cancels only the selected tracked bracket's exits, validates the aggregate position against all tracked same-direction brackets and verifies no unexpected working orders, then submits only its own remaining quantity. Existing other brackets are not cancelled. One close workflow at a time; unresolved same-ticker brackets block further entries. No order adoption across restart, no live submission. A separate existing broker position or unresolved external working order can block chart close; use Gateway.
- 2.0.24 source commit b8642f7211f7895055f473f4a9b0e0c358a0f36f passed Windows CI run 52383070036 (Release build, deterministic self-tests, offline checks). 2.0.25 requires independent Windows and paper integration testing; no orders were submitted by automated tests.


## Release 2.0.24 — paper visual order management (28 December 2026)

- Owner paper test of 2.0.23 showed ANT long one share, average fill 155.17, with TP working and SL pre-submitted; filled entry disappeared and working exits could not be dragged. This confirms a paper entry fill, not the entire lifecycle.
- Preserve the filled entry at IBKR-reported average execution price while the tracked position remains open. BUY green, SELL red; TP green, SL red. Larger solid labels and X at the left end of the order segment near the latest candle; main chart only. Working exits can be dragged directly after fill; OK and confirmation send a modification of one working order ID. Filled entry is locked.
- X on unfilled entry cancels it; X on working TP/SL requires explicit confirmation (removing protection may cancel a sibling). X on a fully filled tracked entry requests a confirmed paper market close: obtain fresh broker position/open-order/execution snapshots, cancel remaining owned exits sequentially, wait for terminal acknowledgement, repeat snapshots and verify remaining quantity, then send a single opposite-side regular-hours market order. Any mismatch, rejected/uncertain order or disconnect blocks retry; inspect Gateway. Cancellation can expose the position without protection. No global cancellation, no automatic order submission.
- Activity below Trading confirmation records UK received time, requested limit/stop or market reference, actual execution/average price, quantity, broker time and execution ID when supplied; append-only MainChartOrderActivity.jsonl. Historical observed execution request prices are unknown.
- Paper Gateway 4002 with one verified DU account only. Existing/restarted orders are not adopted: refreshed broker positions can show a read-only average snapshot; manage pre-update orders through Gateway. No live route. Chromium fixture checks labels, X bridge and working stop drag; Node core checks passed. Windows build and actual paper exit/modify/cancellation lifecycle must be verified separately.


Source review: repository main, `ASJR_OrderFlow_v2/web/index.html` (version 2.0.61); this is the scanner's own C# integration, not a second Python order executor.

**Previous verified baseline (28 December 2026, UK): Release 2.0.23.** Application-source commit `196e2b113f226018df36efb2b43af58754bff71f`; [Windows CI run 52379909839](https://github.com/raghunathbhandari/ASJR/actions/runs/52379909839) completed successfully (Release build, C# deterministic self-tests, offline Python market/calendar checks). Node chart/core and live-minute merge tests and real Chromium synthetic-fixture rendering/scroll/ticker-switch/order-line tests passed. The owner previously confirmed that the corrected 2.0.22 chart looked good; 2.0.23 Windows UI acceptance and actual Gateway order-lifecycle validation remain pending. Development tests submitted no broker orders; the live route is disabled.

## Reviewed code and lessons

| Source | Reusable behavior |
| --- | --- |
| ASJR_OrderFlow_v2/web/chart-core.js | Dark palette, chart geometry, independent timeframes, reference levels, chart order overlays |
| ASJR_OrderFlow_v2/web/chart-panel.js | Independent panel instances; local pan, zoom and history display; no broker ownership in chart rendering |
| ASJR_OrderFlow_v2/web/app.js | Shared ticker, separate chart settings, stale feed checks, directional draft, explicit confirmation |
| ASJR_OrderFlow_v2/web/order-handles.js | Price snapping, preview vs confirmed order lines, pending modifications |
| ASJR_OrderFlow_v2/web/paper-view.js | Account/contract matching, state revision, risk calculation, no action when state is stale or uncertain |
| ASJR_OrderFlow_v2/web/workspace-tools.js | Read-only L1 ladder with unknown depth left blank |
| ASJR_OrderFlow_v2/preview.py | V2 delegates execution to the V1 paper owner, not a second competing execution owner |
| ASJR_OrderFlow_v1/visual_trading.py | Single verified DU paper account, broker order IDs, parent/child bracket, explicit lifecycle and reconciliation |
| ASJR_OrderFlow_v1/docs/10_VISUAL_TRADING_V1.md | Duplicate order-ID prevention, cancel/close and linked protective order handling |
| ASJR_OrderFlow_v1/test_visual_trading.py | Existing paper executor deterministic safety tests |


The legacy V1 Python executor is paper-specific; the scanner reuses the web chart components, not the Python broker owner. Do not change a port to make this implementation live.

## Current MainChart

- Default screen is MainChart. The Scanner menu returns to the existing scanner, whose MainChart menu reopens the chart. Existing AutoConnect setting controls whether the connection starts. Last successfully resolved ticker is saved as `MainChart.lastTicker.txt` and restored on the next open; if connecting, its lookup waits for handshake. Type a US stock/ETF directly or select a unique discovered ticker; no scan prerequisite.
- One WinForms-hosted WebView2 workspace, local Lightweight Charts 5.0.8 / reused ASJR OrderFlow V2.0.61 renderer; 1H and 15m context panes plus 1m main by default, independent timeframe controls (1/5/15/30/60m), chart scroll/zoom and Latest. Context panes are analysis-only. The main chart has Candle/Line/Renko, levels/labels, VWAP, fixed VP, RTH filter, resizable independent Volume and Volume Delta panels and no historical gold dot markers. Renko hides time-based volume/delta. L1 DOM only (best bid/ask; blank depth unknown), no Level 2, footprint, balloon or historical CVD.
- Solid Entry/SL/TP lines run from the latest visible candle to the right axis, only in MainChart; no full-width trade lines in context charts. Dotted L1/close mark stays separate. Profile bars are gold Yesterday (exact previous ET calendar date) and blue Today; both have a common cached price grid/height, shared maximum volume width, and overlay the candle plot. The separate Reports window is available from both menus; Trade and DOM panels may be shown or hidden.
- L1 bid/ask/last and one live Last tick-by-tick subscription start after the chart renders candles; zero tick backfill, cancel on ticker switch/close/disconnect. All three chart panes merge observed live forming minutes with authoritative completed cache data. No historical volume/delta invented: observed buy minus sell at a fresh spread is a partial classified delta; unknown trades count only toward observed volume. The VP/VWAP estimates still use completed 1m OHLCV.

## Implemented paper order route (2.0.23)

- **Connection gate:** current-date mode, connected/ready API, IB Gateway port 4002, exactly one broker-reported DU account (DU followed by digits), resolved SMART/USD STK conId, matching real-time bid/ask no older than 15 seconds, valid quantity/price sides. No live transmission or Backdate trading. The configured port alone is not sufficient.
- **Order flow:** Choose BUY/SELL, quantity, LIMIT/MARKET, SL/TP percentages. Preview or drag Entry/SL/TP on the main chart only; Market entry is a moving, non-draggable quote reference. OK opens an explicit confirmation; C# revalidates selection, account and price. No order is transmitted by a chart drag or scanner match.
- **IBKR bracket:** reserve three contiguous order IDs at or above the broker nextValidId and above observed order/request high-water marks. Construct all legs before sending: DAY parent (LMT or MKT); opposite-side GTC target LMT and stop STP, both attached by ParentId, transmit flags false/false/true, OutsideRth=false. The final leg triggers bracket transmission. OrderRef is ASJR-PAPER-{parentId}. Market fills can differ from the preview. The full contract market-rule/minTick is not yet queried; the app rounds to cents and the broker may reject a price not valid for that contract.
- **Acknowledgement:** correlate openOrder by account, conId, client ID, parent/child identity, action and reserved order ID; orderStatus updates broker state and filled quantity. Beep only after all legs have confirmed broker callbacks or a confirmed price modification; acknowledgement is not fill. Order-specific errors and missing/incomplete acknowledgements (30s while status is evaluated) block further submission, with explicit uncertainty and no automatic retry. Inspect Reports and Gateway/TWS.
- **Modify / cancel:** use Modify working order, change exactly one price, then OK again. Uses the original broker order ID and callback order object; entry modification requires an unfilled working limit entry. SL/TP edits require working unfilled legs and fresh spread validation. Before entry fills, exits must bracket the entry; after fill a stop may move through entry if it remains valid against live spread/target. Cancel unfilled entry explicitly requests cancellation of the confirmed parent only; a fill can race cancellation, so verify attached exits. Cancel (preview) simply clears the draft. No automatic cancellation of protective exits.
- **2.0.23 limits (historical, see 2.0.24 above):** one tracked bracket per connection, with no durable order adoption/reconstruction after restart or reconnect; no automatic entries, no independent exit cancellation, no manual/partial position-close command, no full broker market-rule validation or mock transport lifecycle suite yet. Existing broker orders/positions and uncertain/partial-fill cases are handled through Gateway/TWS and independent reports. Live remains disabled until deliberate later development and verified paper acceptance.

Broker API references: [bracket order transmit pattern](https://interactivebrokers.github.io/tws-api/bracket_order.html), [order submission / nextValidId](https://interactivebrokers.github.io/tws-api/order_submission.html), [EWrapper callback interface](https://interactivebrokers.github.io/tws-api/interfaceIBApi_1_1EWrapper.html).

## Reports and persistence

Reports are opened in a separate window from MainChart or Scanner: Positions, Working Orders, Executions, Trade History (broker P&L), Daily Summary (observed fills), UK received-date range, refresh and CSV. Account snapshots and execution query windows are limited; unknown broker timestamps retained raw, UK receipt timestamps shown. Stored execution/commission records keyed by account and execution ID in MainChartExecutions.json are not a durable order-state reconstruction. Account marks only for exact subscribed conId. Backdate does not request current account data. No inferred all-account win rate, complete account-equity curve or fabricated fills.

## Still required before broad adoption or live execution

- Owner tests in actual Gateway paper with local SDK: both sides, market and limit bracket, working price amendments, parent cancel, exit/sibling behavior, rejection, partial fill, cancellation race and disconnect. Check broker orders and actual fill details rather than trusting the drawing or beep.
- Add deterministic mock transport tests (order ID reservation and callbacks, side effects, repeated OK, malformed/stale account/quote, partially sent bracket, cancellation/modify races). Verify the actual instrument market rules / minimum tick and supported order settings; do not assume cent price is universally valid.
- Add explicit durable order ownership and pre-entry broker reconciliation, restart recovery and safe existing-order adoption, verified partial/filled quantity management, position close/partial close and protective-exit handling. Current implementation only manages the in-memory tracked bracket. Do not treat a restarted app as proof that broker orders disappeared.
- Define and verify a separate live release gate. The current port/account check deliberately blocks live; no automatic switches, no autonomous trading and no hidden submissions. Do not enable by removal of a single guard.

For the current implementation/source map, status, tests and Windows update script see [AI_HANDOVER.md](AI_HANDOVER.md). Historic 2.0.16–2.0.22 preview-only behavior remains recorded in [README.md](README.md).
