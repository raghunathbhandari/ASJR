# ASJR_OrderFlow_v1
Private, read-only US equity order-flow dashboard. V1 = COHR live-data proof of concept, up to 5 symbols in Today's Watchlist CSV, maximum 2 fully subscribed at once by default. No brokerage orders, no changes to the existing trading bot.
 
## Steps
1. [Architecture and page layout](docs/01_ARCHITECTURE.md)
2. [IBKR data collection](docs/02_DATA.md)
3. [Order-flow calculations](docs/03_ENGINE.md)
4. [Web UI](docs/04_UI.md)
5. [VPS setup and bot controls](docs/05_VPS_BOT.md)
6. [Acceptance tests](docs/06_TEST_PLAN.md)

Git stores code, the watchlist CSV and documentation. Private data and logs stay on the VPS outside the repository. Default gateway 127.0.0.1:4002, client ID 182 (verify unused). Web server binds to 127.0.0.1:8765 only. Use SSH forwarding; do not expose market data or API publicly. See deployment instructions before running. No automatic start on git pull.

Status: initial implementation, live permissions and VPS/browser acceptance tests pending. Data derived from the received trades, not guaranteed complete exchange order flow. No historical backfill in V1; profiles are for the captured NY calendar day in the current process, not a complete session or prior-day profile. Paper Gateway is a connection mode, not a guarantee of real-time entitlement.

Preferred live lifecycle: existing Discord admin commands → detached VPS tmux orderflow_bot; gateway-start/status separate. Existing systemd OrderFlow unit is legacy only; use orderflow-migrate once. See VPS guide. No public raw market data or portfolio logs.

## V2 footprint UI (live)
Same project directory, Gateway, port 8765 and database. Red sell × green buy per candle/price bin; unclassified volume remains separate. Default $0.10 bins, grouped automatically by screen zoom; zoom in or use Recent candles for readable rows. Classic view available. Historical preview retains original V1 template. Existing live SQLite trades for the current NY day are reloaded on restart, not a complete session or gap-free history. Run bash deploy_v2.sh after safe git fast-forward. No history requests or dependency installations. V2 is an inferred footprint, not exchange-provided aggressor classification. Browser/live validation pending.

## Lazy candle gap recovery
Enabled by default (OF_GAPFILL=0 disables). Separate asyncio worker with on-demand read-only client 184 on the existing paper Gateway. It checks interior completed same-NY-day minutes after live capture begins; only missing bars are stored in candle_backfill in local SQLite. Requests are serial with a five-minute per-symbol retry cooldown. Normal MONK candle colours are retained; small gold dots above candles indicate historical or mixed OHLCV, not recovered tick-level order flow. Daily profiles, delta and individual bubbles remain captured-trade-only. Partial live minutes, overnight gaps, prior days and missing edge minutes are not recovered. Tests: python -m unittest test_gapfill. No historical tick download is started.
