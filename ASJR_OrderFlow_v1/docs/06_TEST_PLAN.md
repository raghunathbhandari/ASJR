# Step 6 — Acceptance
1. Unit test suite for side classification, volume conservation, POC and CSV validation; syntax check Python and browser JS (node --check web/app.js if installed).
2. Demo: verify banner DEMO, chart candles/overlays, timeframe and fit, browser refresh, no real gateway dependency, separate database. Synthetic data is NOT a performance or feed quality test.
3. COHR live: check Gateway, unused client ID, data entitlements, first BidAsk then Last after 16s, received quotes and trades, state RECEIVING only when fresh; no data is not success. Compare time/price/size and total trade volume vs TWS Time & Sales over a defined interval; record unknown-side ratio and coverage. Verify user market data rights. 
4. Add COIN to CSV, verify two concurrent full feeds after pacing; then add up to five and switch, verify paused names have no fabricated trades, maximum four tick streams, no impact on existing bots.
5. Stop/restart isolated service, test connection drop, stale UI, invalid watchlist, permission errors, disk growth, and security from a non-local host. Restart does not backfill previous ticks; confirm gaps clearly labelled.
6. Compare UI with reference chart at desktop and mobile widths. Verify POC/VAH/VAL and bubble positions. Accept data quality before adding strategy signals or execution.

Initial implementation only; these tests must be run and recorded on VPS/browser. No live test claimed here.
