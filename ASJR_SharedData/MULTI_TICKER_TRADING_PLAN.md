# ASJR Multi-Ticker Trading Upgrade — agreed scope, 9 December 2026 UK

Status: requirements agreed in principle; development and validation pending. Documentation only; existing V2.0.36 and running V1 importer unchanged. No shared cutover, live execution or VPS changes authorized.

## A. Capacity and registry
- Primary configured: MES, COHR, MNQ; initially MES/COHR active, max two simultaneous full tick streams (BidAsk + Last, four tick subscriptions). Verify account entitlement before subscription; third is alternative, not automatic extra stream.
- Secondary: initial maximum five active candle-only tickers, backend-configurable after measured soak (10/15/20 future targets, not promises). Proposed first scope US stocks and ETFs; confirm any additional futures scope before enabling it.
- Primary/secondary mutually exclusive by qualified instrument identity; do not let chart selection change import subscriptions. Persist registry and explicit enabled states atomically; validate qualified contract, exchange, currency, price increments, permissions and multiplier; never use arbitrary text as executable instrument identity.
- No deletion of historical data on Remove. Block removal when position, working or unresolved order exists or account state cannot be verified. Separate data enable from order eligibility; preserve management of existing orders when a stream is disabled.

## B. Shared data import
- Extend isolated ASJR_SharedData candidate, retaining one live owner (182), one serialized historical owner (184), execution owner (185), existing runtime DB, write ownership, maintenance and recovery fences. Do not activate parallel legacy/shared owners. Keep existing V1 tick ingestion untouched until explicit reviewed cutover.
- Two logical live workers: full tick data and persistent one-minute OHLCV subscription via reqHistoricalData keepUpToDate=True; no historical polling every minute. Live candle updates approx 4–6 seconds when available; upsert developing candle in memory, persist final minute once, handle revisions/reconnect using identity+timestamp idempotency and existing write queue. Verify streaming subscription support, entitlement and request limits against broker before release.
- On Add: qualify; queue deduplicated D-1 and D0 recovery, begin live stream when permitted to avoid gap, reconcile overlap before ready. One historical request/job at a time, shared conservative pacing (25s initial policy, honor stricter existing limits/backoff), priority order acknowledgments/live ticks/live candles before historical recovery. Manual backfill joins same queue, double-click deduplication. Every five minutes check expected closed-minute gaps using exchange calendar; distinguish market closure, no trades and unverified history; recover only missing data. Handle 1100/1101/1102 and bar subscription resets without duplicates. No unsupported overnight assumptions; stock pre/RTH/post where available.
- Reuse central minute data for all supported timeframes, daily/weekly references, OHLCV-estimated VP/VWAP, normal/line/Renko charts as applicable. Label coverage, estimates and stale data. Never manufacture trade-side, Delta, CVD, footprint, imbalance or absorption for candle-only data. D-1/D0 alone cannot guarantee previous-week levels; optional deeper history is later scope.

## C. UI
- Existing Ticker Setup: distinct primary section (enable/disable) and secondary section (add/remove, live enable/disable, per-ticker backfill, progress/status, capacity). Persist settings; validate errors and duplicate requests. No automatic deletion.
- Existing middle trading block becomes two tabs in same location: Watchlist (default; groups Primary then Secondary) and Trading (retain current controls/order workflow). Show ticker, last price, change percent with defined prior-close reference, data freshness/readiness, selected symbol. Clicking ticker loads all three charts without interrupting other streams; preserve existing draft-discard/working-order safety. Do not auto-submit trades on tab/selection. No new chart panel. Tab UI mock example symbols are not subscribed automatically.

## D. Dynamic PAPER trading
- Enable qualified secondary instruments for existing BUY/SELL, LIMIT/MARKET, draggable entry/SL/TP, confirm/cancel/close workflows after contract and readiness verification. Update fixed allowlists, metadata-driven price rounding, quantity/multiplier/P&L, backend authorization and reconciliation; no general free-text orders. Subscribe fresh L1 bid/ask for trading and managed positions subject to capacity; stale/unknown broker/market state blocks new entries. Maintain broker-side protective orders and management independently of selected ticker. MES remains hard-capped at one contract; stock quantity configurable under validated risk/buying power. No live activation or changes to existing execution ownership.

## E. Phases and acceptance
1. Registry, limits and migration fixtures; preserve legacy settings.
2. Candle worker, shared scheduling, recovery, deduplication, coverage and health.
3. Candle-only chart adapter, dynamic metadata, watchlist/trading tabs and setup screen.
4. Dynamic PAPER execution authorization, orders, fills and reconciliation tests.
5. Isolated CI + regression + actual VPS/market-open soak: monitor CPU, RAM, queue, database latency, stream freshness, IBKR pacing, order acknowledgment latency, reconnects. Do not claim capacity from fixture results alone. Review explicit shared importer cutover/rollback separately. Increase secondary cap only after measured evidence and operator approval.

Each phase update development/acceptance docs and session handover. No runtime release or restart required for this requirements document. 
