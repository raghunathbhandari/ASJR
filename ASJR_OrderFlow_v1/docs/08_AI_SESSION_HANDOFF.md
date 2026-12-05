# 08 — AI session handoff (2026-12-04, ~21:48 UK)

## Start here
Project: private raghunathbhandari/ASJR main → ASJR_OrderFlow_v1. Baseline code `3d6bd32e01d0be624bb73b034c0b0b38376a01b8`. Read README and docs 01–10 first; inspect Git HEAD before editing. User requests concise English, practical commands, preserve working stocks, separate major UI versions. Work on this folder only. No direct VPS access assumed; Git connector can commit code/docs, operator pulls/restarts. Do not claim VPS execution without tool evidence. No background promises.

## Current operator-observed state
COHR and MES enabled, MESZ6 CME live; two active streams. V1.2 zoomed bubbles approved. Futures page added; no further styling change requested. Chart at 21:40 confirmed RTH H 7383.75/L 7278.25 match TV; keep PDH/PDL fixed today (7431.75/7315.50), separate gold RTH H/L, no hardcoded levels. Swing estimate near TV. Futures tick recovery 10/1329m at that screenshot; gradually recovering, not verified complete. Latest screenshot 21:41 23/24 large trades visible. User then asked delta calculation and six example patterns; docs 03/07 capture them.

## Non-negotiable constraints
Private paper connection 4002, read-only data client 182 and history 184; separate manual MES paper execution client 185 only. No duplicate Gateway or live orders. Repo /root/trading/ASJR, VENV /root/trading/venv_new/bin/python, runtime outside repo /root/trading/ASJR_OrderFlow_runtime. Live 8765 loopback, demo 8766, legacy history 8767 off. SSH tunnel from PC; do not publish credentials/address/account data or raw trades. No Git push of live SQLite, no Discord prices or holdings. Existing trading bot off during pilot; legacy systemd off; message bot reload status unknown. No changing unrelated services. Check Gateway upgrade requirement before Dec 15 2026 (launcher 1045). User intends separate execution; no assumption of approved futures trading permission.

## Recent commits (before documentation refresh)
- cc7157c: merge D-1 reference chart candles.
- 86a05889: actual OVERNIGHT contract and D-1 premarket.
- 2074ef5f: packed labels, active candle countdown.
- 4d449cba: Pine full-swing profile parity.
- a37c4ac6: persistent enable/disable + stop ticker backfill.
- 2c1c8b29: direct timeframe buttons.
- 9b33452a: CME futures checkbox and dated contract pilot.
- fbd83c53: subtle historical dots.
- b9787a31: separate futures chart, thresholds, latest-session tick recovery.
- 3d6bd32e: fixed futures PDH/PDL, separate completed RTH H/L.

## Next priorities (do not automatically act)
1. Check latest status/pending recovery via operator VPS; ensure worker continues when chart changes if both still active. No guarantee of full historical ticks; latest session only. Fix cosmetic futures Unfilled undefined if requested.
2. Run/capture full Python regression suite; inspect any failed test before restart. JS syntax checks passed previously, real browser acceptance incomplete. No claims MNQ live, rollover, holiday or disabled-history behavior fully verified.
3. Assess backfill empty/last-page handling, interior gaps, partial live minutes, tick coverage vs official volumes, performance/SQLite growth. Current futures scheduling may spend a long time on high-volume quote pages; do not promise completion duration.
4. Retention design 30-day raw, permanent minute footprint/OHLCV/daily summaries, verified archive before prune is agreed but not implemented. Do not delete raw data or upload it. Consider separate DB for history.
5. Strategy study: absorption/exhaustion and fixed reference tests, no look-ahead, no trade automation. Keep UI approved, compare reference calculations not merely labels.

## Known implementation limitations
Observed tick histogram and swing VP differ in coverage/method. Futures VP anchor not exact equity Pine anchor. POC may be half-tick midpoint. RTH 390-minute rule withholds shortened session; full CME window marked by returned end not proof interior completeness. Earlier stock reference windows mark nonempty returns; can hide gaps. Disabled view latest saved only, not arbitrary historical browser. Futures old expiry data retained but no selector. Backfill cancellation/restore and long-term memory/disk behavior not comprehensively tested. Current browser selection shared. Historical tick classification strictly earlier quote; no direct aggressor flag. No full exchange capture; execution is limited to the separate manual paper pilot.

## Mobile access update (~22:13 UK)
Tailscale installed on VPS and iPhone; authenticated same tailnet, both online. Private Serve HTTPS reverse proxy to loopback 8765 active. Initial iPhone browser showed Invalid host header. Fixed by opt-in exact hostname file outside Git (`mobile_https_host` in runtime root), exact HTTPS Origin checks for both POST endpoints, no wildcard/public listen. Operator must configure file and restart only OrderFlow. Mobile chart/watchlist/cellular validation pending. See runbook. No private tailnet address or auth URL committed.

## Dec 5 — Standard chart UI
Dec 5 mobile chart confirmed working. Operator requested full reload on ticker dropdown because prices appeared mismatched, faint ticker/timeframe watermark and uncluttered header. Commit e9a8ed7b implements shared URL state, confirmed selection then full page navigation, compact diagnostics, all live views. JS syntax and simulated navigation checks passed; actual browser verification pending. Pull and refresh only; no Gateway/BOT restart.

## Dec 5 — Visual Trading V1
User confirmed MES manual order UI (LIMIT/MARKET, BUY/SELL, default 1 adjustable, TP/SL 10 points, drag, individual cancel, one-click close, GTC resting, USD/points/ticks, existing positions). Separate page shares current chart. Prior read-only rule still applies to data client and old pages; separate paper execution client 185 now added. LIVE not enabled until successful paper tests. Read docs/10_VISUAL_TRADING_V1.md; broker/browser acceptance pending, no order sent by development. Discord-only deployment preferred.

## Dec 5 — Verified VPS deployment (12:55 GMT)
- Correct repository root: /root/trading/ASJR; project: /root/trading/ASJR/ASJR_OrderFlow_v1. Running Git from ~ or /root/ASJR fails; do not clone again.
- Operator safely fast-forwarded fa0561521 to 4e781c265; local main and origin/main matched. Unrelated modified research files and untracked runtime/data files were preserved. Never clean/reset/stash them broadly.
- Because this pull included visual_trading.py changes, a BOT restart was required even though the final commit alone was static UI only. Operator ran /root/trading/venv_new/bin/python -m unittest test_visual_trading test_mobile_access -v: all 12 passed (0.025s). Then bash bot.sh off && bash bot.sh start; status: TMUX RUNNING, connection=CONNECTED, status=SUBSCRIBING, demo=False, has_trade=False. Gateway not restarted. Saturday snapshot is not proof of live tick flow or execution-client handshake.
- Visual Trading V1: /static/visual-v1.html, separate from read-only /static/v1.2.html. Approved labels: TP: price | signed projected USD | ×; BUY/SELL LIMIT: quantity - price | Est. signed P&L | ×; SL: price | signed projected USD | ×; filled position: quantity - entry price | estimated unrealized P&L | × close. Positive green, negative red, neutral zero/unavailable. Pending status amber. TP/SL quantities not added to labels. MES multiplier $5/point/contract; fees/slippage excluded. Retain stale indication.
- Backend reconciliation and individual exit cancellation are deployed; unit tests are mocked, not broker acceptance. Check actual browser after Ctrl+F5 and reconcile existing paper orders/positions in IBKR before submitting another order. Never clear uncertain request journal or automatically retry. Cancel unintended resting paper bracket before reopening if appropriate; confirm broker status. No live execution or automatic trading.
- Next: browser verification, execution-client handshake and paper acceptance checklist in docs/10_VISUAL_TRADING_V1.md; full regression suite still not evidenced in this session. No further restart for documentation or static-only changes.

## Dec 5 — Attached TP/SL price amendments
Operator screenshot verified quantity, P&L and individual × labels deployed; TP/SL could not drag with flat PendingSubmit parent and PreSubmitted children. Remove the frontend filled-position gate and backend pre-fill rejection for owned working exits. Drag changes projected P&L; release sends one modify request, with expected prior price to guard stale state. Existing client 185, orderId, parentId, ref, contract, quantity, action and TIF retained; TP lmtPrice or SL auxPrice amended and transmitted. No new child or parent ID. Before fill require matching unfilled limit parent and correct exit side; after fill allow stop to cross entry to lock profit, subject to IBKR acceptance. Partial fills, external/terminal/cancelling orders, or unconfirmed target remain guarded. A fresh broker openOrder result at exact amended price is required; otherwise journal stays pending and blocks further amendments/new entry until reconciled; no automatic retry. PendingSubmit/ApiPending children themselves are not submitted for modification until working. Unit cases added; VPS tests, browser drag and actual paper broker amendment not yet verified. Restart OrderFlow only after tests pass; do not restart Gateway.

## Dec 5 — Three-instrument manual paper pilot and confirmation
User requested MES, MNQ and COHR ticker selection; LIMIT/MARKET then BUY/SELL creates a local draft, all three lines draggable, OK only sends bracket. MARKET entry is a draggable reference only (not a guaranteed execution price). Futures default exits ±10 points; COHR default ±1% rounded to cent; quantities are contracts or shares. MES $5/point, MNQ $2/point, COHR $1/share per dollar move; tick sizes .25/.25/.01, stock regular-hours orders only. User may add/enable a ticker with explicit confirmation, existing max-five watchlist and two live streams unchanged. Reload on selection; unsent draft discarded only after confirmation. Single global pilot position/bracket and journal guard retained across all three tickers; another ticker's order/position or unresolved request blocks new entry, not silently cleared. Existing other-expiry/external guards retained. Every actual cancel/close prompts once (entry cancels attached bracket, SL warns of lost protection, position sends market close after confirmed cancellations). API also requires confirmed flag and expected role/position quantity; cancel confirmation declined sends nothing. No live execution. Screenshot before this change shows prior unresolved request and only MES entry remaining; inspect IBKR paper orders/executions and journal, do not reset it or assume flat means safe. Tests added; browser, Python and real broker acceptance pending. Restart only OrderFlow after successful tests.
