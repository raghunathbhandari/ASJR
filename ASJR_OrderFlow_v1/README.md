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

## Historical tick recovery (today only)
The same lazy backfill worker uses client 184 serially for historical trades and BidAsk ticks in completed five-minute windows containing missing OHLCV minutes. It persists raw pages, stream cursors and derived minute aggregates separately in SQLite; only minutes absent from live capture are merged. Requests are paced at least 25 seconds apart, with a five-minute retry cooldown for empty/unverified responses. Both streams must reach the window boundary before publishing. Quote-rule inference uses strictly earlier quotes within two seconds. Recovered OHLCV is not replaced by historical tick volume; volume profile, delta and bubbles reflect available ticks, which IBKR may filter. Set OF_TICK_BACKFILL=0 to disable. No prior-day requests. Existing historical preview remains off. Tests: python -m unittest test_gapfill test_tickbackfill.

## Editable watchlist and regular-session backfill
The + toolbar opens a one-symbol dialog. POST /api/watchlist validates and atomically persists the ticker, selects it and refreshes the dropdown. The default live CSV is runtime/live/TodayWatchlist.csv, seeded once from the repository CSV (demo uses its own copy). No Git changes are needed for watchlist updates. Limit 5 saved symbols, 2 simultaneous live streams. Newly selected tickers begin recovery from today's 09:30 New York regular-session open, or earlier if live premarket capture already exists. Recovery runs after first live trade; only missing completed minutes before the latest captured minute are filled. OHLCV first; tick data follows at existing paced intervals. No previous-day requests. No remove control yet. Test: python -m unittest test_watchlist test_gapfill test_tickbackfill.

## D-1 and D0 reference backfill
Client 184 serially obtains IBKR RTH schedule metadata (10 calendar days only to identify D-1), then previous session RTH and postmarket minute OHLCV and current-day premarket. Caches windows in private SQLite; no D-2 market-data downloads. Actual prior session including holidays/early close is used. PDH/PDL and OVH/OVL use returned bar extremes; OV levels withheld until both extended segments return through the current regular open. D-1 VP uses minute WAP-weighted volume, explicitly approximate (~ labels); D0 developing VP and delta still use captured/recovered ticks. Prior-day chart candles are stored separately, not mixed into today's chart. No previous-day tick recovery by default. D0 tick recovery remains best-effort. No synthetic bubbles. Test: python -m unittest test_referencefill test_watchlist test_gapfill test_tickbackfill.

## Two-session chart display
The existing reference_bars table now supplies D-1 regular/postmarket and D0 premarket OHLCV to the chart at the selected timeframe. Live/recovered D0 candle buckets take precedence over matching reference buckets. Profile, delta, trade totals and bubbles are unchanged; historical reference candles have no fabricated footprint. The first available history fits the chart automatically; subsequent refreshes preserve zoom. Fit chart includes both sessions; zoom in for individual bubbles. No extra historical downloads for this display change.

## True overnight chart recovery
D-1 and D0 trading dates now also request overnight OHLCV via a copied contract with exchange OVERNIGHT, and D-1 premarket via SMART. Regular overnight bounds are 20:00–03:50 ET; Monday queries Sunday from 18:00 to cover any earlier Sunday trades. No synthetic candles or delta. OVH/OVL withheld if the true overnight request has not returned data. Historical OVERNIGHT access depends on IBKR and has not been verified on this paper account. Source: https://www.interactivebrokers.com/campus/?p=201561 and https://www.interactivebrokers.com/en/trading/us-overnight-trading.php .

## TradingView full-swing VP level parity
Port of ASJR Order Flow Tracking Pine v1.7 default total-volume profile: anchor previous RTH open, include all available extended hours and D0 through last closed selected-timeframe bar, 100 adaptive $0.01-rounded rows, distribute each positive-volume minute proportionally over its high-low range, 70% contiguous VA with upward tie preference and edge VAH/VAL. Metrics and reference VP labels use this estimate; side volume/delta histograms and bubbles still use actual available ticks (different coverage). No artificial price adjustment or guarantee of exact match across data feeds. Test: python -m unittest test_swingprofile.

## Watchlist enable / disable
The private CSV accepts legacy ticker-only format (all enabled), and on edit saves ticker,enabled (1/0). The + popup lists saved tickers with Enable/Disable; disabled symbols stay selectable, but never occupy live stream slots or initiate new historical jobs. In-flight recovery tasks are cancelled on disable; stored rows are untouched. All-disabled is valid. Existing two-stream cap remains, and extra enabled tickers are queued based on chart selection. Disabled chart loads the latest captured day and available cached reference history without broker requests. Re-enable resumes normal D-1/D0 recovery. No history deletion. Test: python -m unittest test_watchlist.

## MES/MNQ futures pilot
Futures checkbox persists a third CSV column; adding an existing root updates its instrument type, without deleting existing data. Dated CME contract resolved to nearest unexpired quarterly expiry (not volume-based roll), checked on connection and NY date change. Tick storage uses FUT:root:conId to avoid mixing expiry/stock data. CME broker schedule drives two-session minute OHLCV; stock overnight exchange is not used. 0.25 futures tick, session date rolls at 18 ET. Historical futures tick delta/bubbles and equity OVH/OVL not implemented; live quote-rule delta only. Futures history is best effort; missing interior historical bars can remain. No order submission. Existing stock subscriptions unchanged. Test: python -m unittest test_futuresfeed test_watchlist.

## Futures-friendly bubbles and tick recovery
Separate /static/futures.html defaults to a saved futures root; existing views use instrument-specific sizes when futures selected. MES threshold 20 contracts, MNQ 10, configurable OF_MES_BIG_CONTRACTS / OF_MNQ_BIG_CONTRACTS; stock settings unchanged. Contract-specific historical tick/quote recovery shares stock worker pacing but uses latest available CME session's missing minutes only, including before first live tick. OHLCV remains authoritative for recovered minutes; incomplete windows remain pending; no guaranteed full tick coverage, no historical delta fabricated. Test python -m unittest test_futures_tick test_tickbackfill test_futuresfeed.

## Fixed futures reference levels
PDH/PDL are previous full CME session levels, persisted per current CME trading date once the broker's prior session windows have finished. They do not move intraday or on restart. Separate gold RTH H/RTH L use latest completed 09:30–16:00 ET regular-hours window, as in Pine's after-close reference, latched once 390 official minute bars are present. Incomplete RTH is withheld and eligible for targeted recovery; shortened sessions may not publish this equity-style 390-minute reference. Stock levels unchanged. No hardcoded prices. Test: python -m unittest test_futuresfeed.
