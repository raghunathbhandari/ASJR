# 09 — Source and script inventory

| Source | Responsibility |
|---|---|
| engine.py | Flow, day_et, quote classification, tick-based value area, 1m aggregates |
| collector.py | Watchlist CSV, live subscriptions, replay raw ticks, instrument flags, snapshots |
| gapfill.py | Serial historical worker client 184, stock OHLCV merge, dispatch futures/reference/tick jobs |
| referencefill.py | Broker D-1 schedule, stock RTH/pre/post/overnight minutes, chart history, swing profile anchor |
| swingprofile.py | Pure 100-row adaptive OHLCV overlap allocation and 70% value area |
| tickbackfill.py | Historical tick page cursors, pacing, both-stream completion, minute payloads, merge |
| futuresfeed.py | CME dated contracts, date/session bounds, OHLCV, latest-session tick inputs, fixed levels |
| server.py | FastAPI lifespan, static pages, state/select/watchlist API, private loopback, demo |
| health.py | Operational-only status, no raw price output |
| history.py | Legacy separate historical COHR downloader/preview |
| tick_probe.py | Standalone live Last/BidAsk diagnostic |
| discord_adapter.py | Optional fixed command adapter, not wired here |
| requirements.txt | ib_insync, FastAPI, Uvicorn |
| TodayWatchlist.csv | Seed only, not live configuration |

| Script | Use |
|---|---|
| bot.sh | start/migrate/off/status/logs; detached tmux guard |
| run_tmux.sh | Python process, env, private log |
| gateway.sh | status/start; refuse duplicate |
| run_gateway_tmux.sh | IBC paper 1045, Xvfb, memory scope |
| probe.sh | start/status (requires other collectors stopped) |
| history.sh | start/status/off separate preview; normally off |
| deploy_v2.sh | Older deployment helper; prefer current safe pull/test/restart runbook |
| asjr-orderflow-v1.service | Legacy systemd unit, not concurrent |

Web: v1/v1.1/v1.2 HTML + corresponding bubbles JS; v2/v2.1 footprint HTML/JS; index.html + footprint.js V3 modes; futures.html uses V1.2 renderer with market default. Shared watchlist.js, timeframe.js, price-labels.js, style.css. Legacy app.js/history.js/history_index.html for earlier preview; vendor Lightweight Charts locally served. Tests: tests/test_engine.py, test_gapfill.py, test_referencefill.py, test_tickbackfill.py, test_swingprofile.py, test_watchlist.py, test_futuresfeed.py, test_futures_tick.py.

## API contract
GET /api/state?symbol=COHR&minutes=5 (1/5/15); returns status, watchlist, enabled/futures maps, selected/active/desired, contract, big_trade_min, volume_unit, age, bars, profile, levels, reference_levels, swing_profile, bubbles and coverage. GET /api/watchlist for settings; POST /api/watchlist JSON {symbol, futures} add/type update or {symbol, enabled} toggle; POST /api/select JSON {symbol}. State changes require matching Origin and JSON. No order API. Runtime config persisted outside Git.

## Change procedure
Inspect exact current source, keep stock paths unchanged where possible, add targeted tests, run syntax/test validation and document limitations. Atomic Git commit on latest expected main SHA, never force push. User deploys on VPS with safe fast-forward and restarts only if Python changed. Check code map and handoff after substantial changes.

`server.py` optionally reads runtime-root `mobile_https_host` (live only); exact Tailscale hostname, HTTPS origin guard, unchanged loopback bind. `test_mobile_access.py` exercises host and POST-origin isolation without starting collector.

## Dec 5 — Standard chart UI
web/chart-view.js: shared URL state, full document navigation after confirmed POST select, watermark; loaded before live renderers. Watchlist add/type update also reloads.

## Dec 6 — Current additions and superseding API notes
| Source | Responsibility |
|---|---|
| web/institutional-v1.html / .js / .css | Institutional workspace, theme/palette, icon chart picker, footprint, captured context/tape/L1 |
| web/chart-modes.js | Pure close-based Renko, mode list, tick-rounded brick size |
| web/visual-v1.js | Shared paper orders, draft, reconciliation display and chart handles |
| web/visual-full.js / .css | Full workspace and menus |
| visual_trading.py | Paper execution and positive-evidence reconciliation |
| diagnostics.py / recovery.py | Health Check and Resolve & Recheck |
| maintenance.py / resource_guard.py | Scheduled pause and resource throttling |
| watchdog.py / watchdog.sh | Independent timer, guarded startup and configured notifications |
| incident_report.py | Local status and optional private-only publishing |

State API also accepts 60/240 minutes. Current server includes private paper execution GET /api/visual/state, GET/POST /api/visual/settings, POST /api/visual/order; diagnostics/recovery and GET /api/institutional/tape. Earlier 'No order API' applies to older chart-only baseline. Paper and same-origin constraints remain.

## Dec 7 — Transaction Report UI and acceptance
Dedicated menu beside Paper Account Orders in Institutional V1, Visual Full and Visual V1. Defaults to today's UK calendar date on open; inclusive From/To date search (up to 366 days), Today reset, symbol table filter, 15 rows per page, per-currency realized gains/losses/net and reported fees above the execution table. Entry time/price and gross estimate when matched, exit/execution time/price, quantity, side and broker realized P&L. Unknown values use a dash; totals are available broker records, not guaranteed full daily statement; no fabricated win rate. Report is read-only and requires verified single DU connection. New files transaction_report.py, test_transaction_report.py, web/transaction-report.js; existing private visual_requests.sqlite stores execution data. Test date range, duplicates, cross-account exclusion, known MES gross and unknown prior cost; verify UI on desktop/mobile and compare actual fills to IBKR. Backend tests and broker/browser acceptance pending. No order actions or Gateway restart. Controlled BOT restart after tests and broker state verification. 

## Dec 7, 21:43 UK — Dedicated Transaction Report page
Replace report modal with a full-width responsive standalone /static/transaction-report.html (new browser tab from trading menu; original chart remains open). Shared transaction-report.js now mounts into page, dedicated stylesheet, back-to-chart link restricted to existing same-origin trading routes. Default UK today and inclusive From/To search; symbol search, per-currency P&L and fee summary, 20-row paging. Tabs: Closed trades (matched exits or non-null broker realized P&L, partial exits are separate records), All executions, Gains and Losses (broker-confirmed sign only). Table separates entry/exit and actual fill details, unknown values show dash. Date summary covers all symbols, tabs/symbol filter only the table; no claim of complete history. Existing API, private persistence, trading/order management and chart calculations untouched. Static-only deployment; hard refresh trading page, no BOT or Gateway restart if already on backend report release. Verify menu opens new tab, date defaults/search, tabs, back link, mobile table scroll and broker P&L against IBKR. Browser acceptance pending.

## Dec 8 — P1a V2 publication foundation
v2_state.py: standalone bounded snapshot/patch cache, no runtime imports yet. test_v2_state.py: isolated unit tests. See V2 plan for scope and limitations.

## Dec 8 — Separate V2 project directory (operator requirement)
All new V2 implementation and tests live in `ASJR_OrderFlow_v2/`, a sibling of `ASJR_OrderFlow_v1/`. Preserve V1 as operational reference; V1 runtime code, static UI, service scripts, private data, existing port 8765, and IBKR connection owners remain unchanged. V2 uses a future explicitly approved integration boundary to reuse the existing collector and paper order owner; it must not launch a duplicate collector or broker execution connection. The current V2 files are offline only. The V2 plan in the new directory is authoritative; V1 documentation is historical with this relocation notice. Runtime integration and deployment remain pending testing. No VPS action or restart. Test from new directory: `python -m unittest test_v2_state -v`. Prior 7/7 offline test results are recorded; unchanged source and test blobs are relocated, not re-tested in this commit.
