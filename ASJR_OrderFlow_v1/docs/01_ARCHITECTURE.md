# 01 — Architecture

## Data flow
IB Gateway paper API (loopback 4002) → collector.py (read-only 182) → private SQLite and Flow → gapfill.py (serial on-demand read-only 184) → referencefill.py / futuresfeed.py / tickbackfill.py → merged state → FastAPI (loopback 8765) → Lightweight Charts 5.0.8 + Canvas.

- Live collector subscribes BidAsk then Last with per-symbol request spacing ≥16s. Two subscriptions per instrument, default two instruments active. Account-wide entitlement and tick-line limits still apply. No trade execution.
- Live process is isolated in detached tmux orderflow_bot; separate ibgateway session. Legacy systemd unit not concurrent. Existing trading bot is deliberately off during pilot; message bot independent.
- Historical worker is asynchronous but shares SQLite/event loop; network fetch does not block live tick reception. One historical request at a time, bounded retries. Tick pages globally paced ≥25s. Disable cancels outstanding ticker job; reconnect cancels worker.
- Stock flow is keyed by symbol and NY calendar day; futures by FUT:root:conId and CME-style date rolling at 18:00 ET. Nearest unexpired quarterly expiry is selected; this is not a liquidity-based continuous contract.
- Chart history and tick metrics are separate. Display last two relevant sessions of OHLCV; current flow plus recovered tick minutes drives observed VP/delta/footprints. Swing VP is an OHLCV estimate with its own coverage.
- UI polls /api/state every second; canvas redraw 100ms; chart generation invalidates stale responses on symbol/timeframe changes. One operator; selection shared across browsers. All market data endpoints loopback-only and state-changing requests same-origin.
- Watchlist configuration persisted atomically outside repo. Legacy CSV accepted. Selection prioritizes enabled symbol; remaining slots follow CSV order. Enabled but queued symbols not guaranteed uninterrupted recovery.
- Browser chart in Europe/London, computations in exchange timezone, timestamps UTC seconds. Avoid hardcoded UK conversions across US/UK DST transition weeks.

## Boundaries
Git holds code, docs and seed CSV only. No real tick data, account IDs, credentials or raw logs in Git. Raw local disk retention pending. No public API, orders, strategies or auto execution.

## Dec 6 — Data ownership and independent jobs (current)
Primary live user uses IBKR Mobile/Web; secondary live user owns paid L1 entitlements, shared to existing paper Gateway username via Client Portal. Paper login and port 4002 unchanged. Operator confirmed historical access while primary Mobile connected after migration. Collector 182 and serial asynchronous history worker 184 remain independent jobs within the same BOT process/event loop; execution 185 is manual paper only. New session live capture need not wait for prior-session history; existing deduplication/live precedence, maintenance/resource guards and pacing apply. Dedicated session-conflict status and coordinated recovery remain proposed. This supersedes earlier chart-only/no-order descriptions; no live execution.
