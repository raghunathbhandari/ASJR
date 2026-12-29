# MainChart — V2.0.61 source review and implementation contract

## Release 2.0.41 — custom ASJR order confirmation ting

- Replace Windows common Beep notifications with a distinctive original 580 ms bell-like PCM cue (32 kHz mono, 16-bit, 92% normalized digital peak; smooth attack and decay). No Windows system notification sound or fallback. Actual audible level is governed by Windows app/device volume and output device.
- Play on the same existing broker-confirmed submission, modification and cancellation events; duplicate acknowledgements remain suppressed by the existing order-state logic. No sound for a merely staged preview or an unacknowledged order. A background playback worker prevents audio from blocking order execution or UI, with a bounded queue for bursts. Audio errors are isolated and never change trading state.
- No broker routing, order-state, chart gesture, OCA, port or P&L changes. Self-tests check WAV header, PCM size, peak and smooth endpoints; physical audio playback/volume must be checked on the operator's PC.

## Release 2.0.40 — standalone exit and broker visibility diagnostics

- Operator reported COHR #3150 (ASJR client 20) not visible in IBKR Mobile while the earlier external DeepChart SELL LMT #219 was visible. #3150 TP modification to 254.62 was acknowledged at 19:43:15 UK, 29 Dec 2026; cancellation was acknowledged at 19:52:50 UK (Cancelled and IBKR response 202). No exchange fill was observed. The existing order book is broker callback sourced, not a local order database.
- On a verified already-filled net position, the first independent exit is now a straightforward LMT (TP) or STP (SL), ParentId=0, Transmit=true, GTC, no explicit OCA fields (empty group; SDK default OcaType). Extended-hours limit and regular-hours stop policies unchanged. Pending-parent and original bracket submission remain unchanged.
- Adding the second exit to a standalone first exit attempts **one** in-place assignment of a unique OCA group (type 2, overfill protection) to the existing ID. No second order is sent unless a fresh broker order/position snapshot confirms exact group, type, permanent ID, unchanged account/contract/side/quantity/price, no fills and valid stop price. If IBKR rejects the group edit, times out, or state changes, no second exit is sent and no automatic cancellation/retry occurs; inspect IBKR. During this brief reconciliation other actions are guarded. This broker behaviour requires controlled testing.
- Existing paired exits retain sibling preservation; if both are cancelled by IBKR and safely reconcilable after cancellation, the remaining replacement on a filled position is standalone. No automatic migration of existing working orders on startup.
- Order activity now includes raw outgoing and broker openOrder metadata (PermId, Transmit, ParentId, OcaGroup, OcaType, TIF, OutsideRth, OrderRef) and orderStatus metadata (WhyHeld, status, filled, remaining). Report remains broker-authoritative. Repeated identical diagnostic callbacks are suppressed. A blank WhyHeld is not evidence of exchange execution.
- Official references: [IBKR OCA group](https://interactivebrokers.github.io/tws-api/oca.html), [order submission/status](https://interactivebrokers.github.io/tws-api/order_submission.html), [order modification](https://interactivebrokers.github.io/tws-api/modifying_orders.html). OCA is a **possible**, not proven, reason for Mobile visibility; verify standalone order visibility in the same account and check permanent ID/held reason. No real orders are submitted in automated tests.
- Regression checks: standalone versus pending-parent grouping, matching OCA echo, reject changed position/price/ownership/fill/permanent ID, raw diagnostic fields. Live broker pair promotion, Mobile visibility and exchange routing remain unverified.


### Operator follow-up — 29 Dec 2026 UK

- V2.0.40: operator confirmed a TP SELL order created by dragging from the existing position is now visible in IBKR Mobile. This validates the tested standalone TP visibility path, not all other exit combinations or exchange execution. The operator subsequently confirmed TP created using the + Add TP button is also visible in IBKR Mobile. Both dragged and button-created standalone TP visibility paths now have operator confirmation. No exact new order IDs or full callback metadata supplied. OCA pair promotion and standalone SL visibility still require validation.


### Operator API-log validation — 29 Dec 2026, 20:05–20:09 UK

- COHR standalone SELL LMT exits #3151/#3152/#3209/#3210: broker reports ParentId=0, Transmit=True, empty OcaGroup, GTC and OutsideRth=True on new orders. IBKR assigns nonzero PermId and normalizes OcaType from outgoing 0 to returned 3 even with no group. A blank group means no OCA linkage regardless of that default OcaType. #3152, #3209 and #3210 reached Submitted; #3151, #3152 and #3209 cancelled with zero filled and response 202. #3209 modified 253.48→255.32 in ~1 second; #3210 modified 253.48→255.35 within the same second and was last observed Submitted (not filled or cancelled in supplied log).
- ANT short entry bracket #3232/#3233/#3234: entry SELL LMT 150.01 ×1 filled 150.02 at 20:09:20 UK. TP BUY LMT 149.57 and SL BUY STP 150.54, Qty 1, both ParentId=3232, Transmit=True in broker echoes, OcaType=2 and same broker-returned OcaGroup 1725712820 (parent PermId). Broker normalized the requested group string to its numeric group identifier. Before parent fill TP held child and SL held child,trigger; after fill TP progressed to Submitted at 20:09:21 and SL remained PreSubmitted with WhyHeld=trigger. This verifies bracket transmission/attachment and parent fill. The operator also confirmed the bracket appears as a joint order in IBKR Mobile. No exit fill or sibling cancellation demonstrated. Post-fill standalone-to-OCA promotion (parent=0) remains untested; if the broker normalizes that group's name too, exact-name verification intentionally refuses the second exit pending further investigation.


### Operator API-log validation — 29 Dec 2026, 20:11–20:14 UK

- ANT short bracket #3232: SL BUY STP #3234 filled 150.54 ×1 (20:11:45 broker execution); TP #3233 went PendingCancel then Cancelled with zero fill and response 202. This confirms broker-driven OCA sibling cancellation when SL fills; gross trade result -0.52 USD before charges. Execution request-price lookup was missing for the recovered SL (Req N/A) even though broker details preserve the stop price; report this as an audit limitation.
- ANT new BUY market entry #3329 filled 150.49 ×1. Standalone TP #3332 SELL LMT 151.57 reached Submitted (PermId 1725712865, ParentId 0, empty OcaGroup, returned OcaType 3).
- At 20:13:56 UK, dragging SL requested assignment of OCA type 2 to existing #3332. IBKR rejected it with error 10327, “OCA group type revision is not allowed.” At 20:14:26 ASJR timed out and correctly sent no second exit. During the reconciliation window controls were disabled. The last log does not establish the status of #3332 after the rejection; inspect a fresh broker snapshot. No SL was submitted. The in-place OCA conversion path is not supported for this observed order; a future safe cancel/rebuild transition must require confirmed zero-fill cancellation, unchanged verified position, no competing orders, fresh quote and paired submission with no automatic blind retry. Do not send an unprotected second full-size exit.


### Operator follow-up — 29 Dec 2026, 20:16–20:18 UK

- Standalone SL #3349 (ANT SELL STP 149.86 ×1, PermId 1725712866, ParentId 0) reached PreSubmitted with WhyHeld=trigger; operator confirmed standalone SL works. Adding TP at 20:17:45 attempted OCA assignment to #3349 and IBKR again rejected it with 10327 (OCA group type revision is not allowed); timeout at 20:18:15 sent no second order. This establishes the same restriction in either direction (TP→SL or SL→TP). No second TP was submitted. After rejection, verify the existing SL from a fresh snapshot. A cancel/rebuild transition would temporarily remove protection; requires agreed design, conservative broker reconciliation and no blind resends. No code changes for this diagnostic follow-up.

## Release 2.0.39 — chart order heads and draggable exit controls

- Main order/position head: one X, green TP and red SL. TP and SL lines each have only one X; no duplicate cancel buttons. Keep the compact order head anchored near the right-middle of the chart and bold price text separate from the scale.
- Drag TP/SL from an unsubmitted entry to the desired price to stage that optional leg. OK submits the resulting entry with the selected exits; a simple click or aborted drag sends no order. Existing preview exit lines remain draggable.
- For one unambiguous verified working entry or filled position, a missing TP/SL handle uses the existing independent-exit route on drop (no popup); an existing exit is modified via its own line. Ambiguous/missing broker context disables these handles; stale gesture IDs are rejected.
- Preserve independent cancellation, close-position routing, order acknowledgements, P&L, and connection/port logic. No broker orders are submitted by automated tests. Browser regression coverage checks button counts and isolated drag messages.


### 29 Dec 2026 UK — operator validation (V2.0.39)

- COHR external DeepChart SELL LMT #219, API client 2001, 30 shares at 256.48, Submitted: visible in ASJR but not draggable/cancellable by ASJR client 20. This is the IBKR same-client ownership limitation, not an order-line hit-testing fault. Do not bypass client verification, automatically bind orders, or use global cancellation to cancel one order. See [IBKR modification](https://interactivebrokers.github.io/tws-api/modifying_orders.html) and [cancellation](https://interactivebrokers.github.io/tws-api/cancel_order.html) docs.
- After the external order was removed, the operator dragged the TP handle from the existing COHR long position (30 shares, gross fill basis 253.23). ASJR submitted SELL LMT #3150, client 20, at 255.35; broker snapshot at 19:41:49 UK showed PreSubmitted and Cancel enabled in Order Book. Chart displays TP +$63.60 / +0.84%, matching Reports, with one X; position has X, disabled TP (already exists), enabled SL. Operator confirmed creation and appearance; no execution or actual cancellation of #3150 was demonstrated. Expected gross P&L excludes fees. No code/version change for this documentation-only validation.

## Release 2.0.38 — independent Scanner and MainChart windows

- Startup uses the launch monitor's available work area (taskbar excluded), Scanner left 25%, MainChart right 75%, full available height. On narrow displays minimum dimensions are capped at the allocated bounds; existing grid scroll remains available. Both windows are normal independently resizable/maximizable/minimizable top-level taskbar windows; MainChart is no longer an owned window. MainChart's Scanner menu activates/restores Scanner without closing the chart; scanner Eye uses the existing chart and does not force maximize. Reopening a closed chart places it at the right 75% of the scanner monitor. Manual resizing is not overridden during the session. Closing Scanner still ends the application and closes chart before disposing shared broker manager; closing just the chart leaves Scanner running. Existing reconnection teardown and the single shared broker manager are unchanged.
- Owner live-test evidence (29 Dec 2026 UK): IONQ entry #1225 BUY 1 LMT 32.91 sent 16:12:19, IBKR execution 32.8576 at 16:12:20; close #1245 MKT request 16:12:37, SLD 1 at 32.85 at 16:12:38. Both matched original in-memory requests; observed gross P&L −0.0076 USD before fees. Confirms one real-account entry/market-close round trip, not complete live routing or lifecycle certification.
- Deterministic tests check split geometry for ultrawide, narrow and negative-origin monitors. Actual Windows window/DPI/minimize behavior remains owner acceptance; no orders submitted by tests.

## Release 2.0.37 — compact order segment near the right third

- Owner's 2.0.36 screenshot showed order heads too far left. Start order heads approximately 62% across the plot (as in the marked red box), shifting inward on narrow charts or for long labels to preserve room for the two X controls, short connector and plain bold price; the native scale remains untouched. Native fallback mirrors the responsive positioning. No order mapping, drag/cancel/close, candle, ticker or broker logic changes. 2.0.36 Windows CI passed; 2.0.37 visual acceptance remains with owner.

## Release 2.0.36 — single MainChart navigation and left order controls

- Every V2 scanner View/Eye mouse click or Enter/Space loads the selected ticker in the existing MainChart (same ticker refreshes candles/history and broker orders); opens MainChart only if absent or stale connection/date context. The separate cached viewer route is removed from scanner UI; its native renderer remains MainChart fallback. TradingView ticker double-click links unchanged.
- Entry/TP/SL heads now sit close to the plot's left edge, with measured widths and both exact-ID X controls adjacent. Thin colored connectors follow the real order level; plain bold price text is inside the plot on the right, not on the native scale. Closely spaced rows retain separate clickable labels, with short vertical leaders to true price. Drag from the head or the price and cancel/close behavior remain unchanged. Native fallback matches the same layout.
- No change to connection, broker order lifecycle, price/P&L formulas, confirmation behavior, scan qualification, candles or account safety. Multiple chart windows are not part of this release. Browser regression now checks left alignment, scale exclusion, exact-ID close/drag and same-price rows. Local Node core and JS syntax checks passed; local Chromium executable was unavailable, so Windows visual and live UI acceptance remain pending.

## Current ASJR integration — 2.0.35 (29 December 2026)

**Current verified source baseline (29 December 2026, UK): Release 2.0.35**, commit `72175812ad40fe415c9fab6a4bab4d1debf48430`. [Windows CI run 52525420704](https://github.com/raghunathbhandari/ASJR/actions/runs/52525420704) succeeded (Release build, deterministic self-tests, offline checks). This is build/test evidence, not live broker certification. The owner has exercised entry fills, drag modifications, exit cancellation/replacement and position P&L on the test connection; the full 2.0.35 lifecycle, Windows UI and real-account execution remain unverified.

This file preserves the historical renderer/source review, not the current order workflow. Use [README current operator guide](README.md#current-operator-guide), [LEARNING.md](LEARNING.md) and [AI_HANDOVER.md](AI_HANDOVER.md) as the current contract. Since 2.0.26: compact measured tags and exact X/drag IDs; exact-minute candle reconciliation; optional independent entry/TP/SL and add-back; no order modals, broker acknowledgement beep, broker-sourced fill/COST distinction and live P&L; connected-account routing same for both ports; Reports Cancel/Close and dirty snapshot refresh. The earlier paper-only/mandatory-bracket limitations below are historical. No live execution has been validated. Multiple MainChart windows are requested for future development, not implemented in 2.0.35.

## Release 2.0.35 — unified IBKR connection and position-row close

- Reports → Positions has a Close button per row. It uses the same close workflow as the chart, including fresh verified position and order snapshots, matching real-time bid/ask, regular market / extended marketable limit routing, broker exit cancellation/reconciliation, and no automatic uncertain resend. Report quote subscriptions now include bid/ask as well as last, with active action subscriptions retained while a close is being reconciled. The Portfolio view remains read-only.
- The former 4002-only gate is replaced by a verified single connected IBKR account (U or DU format). Both accounts use the same order logic; the configured port selects the actual broker connection. The default port and connection settings are unchanged. The UI displays the connected account and port; orders may reach a real account when connected to one. Multiple account identities remain blocked until a deliberate account selector exists.
- Fill/terminal callbacks request a coalesced position/order refresh on the next 500 ms UI tick rather than waiting for the 15-second periodic poll; overlapping unnumbered broker snapshots are still prohibited. This improves display latency, not exchange execution speed.
- Existing chart layout, preview, no-modal order actions and sounds are retained. No live order execution has been tested by the automated build.

## Release 2.0.34 — recover execution basis from IBKR

- MainChart requests broker execution callbacks on the initial account snapshot. Current-session broker execution observations and actual commission/fee callbacks (not saved journal values) can reconstruct a complete position when recent same-direction fills exactly cover reported quantity and weighted fill plus signed fees corroborates IBKR AvgCost.
- This is a conservative fallback for a missing in-memory fill ledger, including restart. A partial lot, opposite-side or ambiguous same-time sequence, missing commission/currency, or cost mismatch remains explicitly marked COST. Corrections invalidate the previous running basis. The existing order execution, cancellation, UI and sound behavior is unchanged.
- Regression cases recreate the 141.45 fill / 142.45 cost gap and two same-direction fills. Actual IBKR callbacks still require paper runtime verification.

## Release 2.0.33 — chart and Order Book P&L, direct paper actions

- Recovered chart positions show estimated amount and percent from broker AvgCost and fresh real-time last; COST distinguishes this from gross fill-based P&L. Stale/unavailable marks remain blank.
- Reports → Order Book shows projected P&L on identified protective exits (not entry orders), basis, and a Cancel action for verified cancellable paper orders. Position rows show live mark, amount, percent, and fill/cost basis. Up to 24 additional real-time subscriptions are requested for non-chart open positions; no delayed or stale marks are presented as current. Portfolio stays read-only.
- The existing OK (paper) entry preview action submits without a modal. Chart X, working order price drags and Add TP/SL no longer open order confirmation dialogs. Add TP/SL uses typed price if provided or the default percentage. Order Book Cancel is direct. Beeps are issued for broker acknowledgements, not optimistic UI clicks. Paper-only validation, fresh quotes and reconciliation safeguards remain.
- Broker-side cascade cancellation and possible temporary protection gap still apply; no atomic independent OCA cancellation is promised.

## Release 2.0.32 — requested limit versus actual execution

- New independent orders retain the confirmed in-memory request price by account, contract, client and broker order ID. Matching execution logs show both the requested price and actual fill. Recovered close orders also retain their requested limit.
- A known-flat broker position followed by matched execution callbacks uses the quantity-weighted gross fill price for chart position levels and gross running P&L. Broker position quantity is still authoritative; partial exits do not shift entry price. Commission-adjusted IBKR cost basis is not a fill price.
- If exact execution basis cannot be reconciled (including positions recovered after restart), the broker cost basis is explicitly marked COST, without misleading gross P&L. No local saved order database is used to infer execution price.
- Order acknowledgement status now updates the right panel.

## Release 2.0.31 — compact direct trade buttons

- BUY/SELL columns each have MKT and LIMIT preview buttons. Add TP and Add SL stay separate and do not submit an entry. Initial entry confirmation and all paper-only checks are unchanged.

## Release 2.0.30 — optional entry protection and direct exit editing

- Entry-only is the default. Add SL / Add TP enable optional draft exits; X removes a single preview leg. After submission, the buttons can add a missing exit to one verified pending entry or an unambiguous net position. Broker snapshot and ownership checks remain mandatory.
- TP/SL drag submits immediately on release using the same broker order ID; a beep is played on confirmed modification. Entry drag still confirms.
- IBKR OCA type 2 retains overfill protection. IBKR can cancel both linked exits on manual cancellation. The requested sibling is preserved by verifying terminal zero-fill callbacks, a fresh position/order snapshot, and unchanged quantity before submitting a replacement with a new ID. This is not atomic; protection may be temporarily absent, and uncertain or changed states are not automatically restored. The app never automatically recreates an entry. Existing ambiguous/mixed orders remain restricted.
- Copy / Clear below the activity box; clear hides displayed history only.
- Paper only. Requires paper Gateway integration testing for actual IBKR routing, adding children, OCA sibling replacement, and rejection races. 

## Release 2.0.29 — broker order lifecycle and candle reconciliation

Approved ASJR behavior:
- Paper Gateway 4002 / one verified DU account only. Regular market orders stay MKT; in US pre-market or after-hours the Market button creates a confirmed, marketable DAY limit at the reference bid/ask; limit entries and GTC limit TP use OutsideRth=true. Plain GTC STP loss protection remains regular hours only. The confirmation states this explicitly. Session gate uses New York time, 04:00–20:00 on weekdays and the existing scheduled early-close calculation; no automatic overnight routing. Broker contract/session eligibility still applies.
- Entry, TP and SL remain draggable while their verified price order is working. Both compact X controls address the exact order. Local previews can be discarded without a broker call. Working entry cancellation cancels its remainder; held TP/SL can be cancelled before or after entry fill. Drag opens an editable price confirmation and issues one modification with the same broker ID. Cancel is quote-independent; modification checks broker identity and price validity. A scheduled-session 399 warning is logged, not treated as rejection. Other uncertain responses remain conservative. Broker-confirmed price updates override preview values.
- Filled positions show gross running P&L from a fresh live last price. Recovered position average is broker reported; no historical fill price is invented. Partial entry fills show a working remainder and a separate position line; cancel the pending entry remainder before closing the filled portion. Bracket exits are identified by broker parent ID, not by guessed price levels.
- X on verified filled position: regular market exit, extended-hours marketable limit SELL at fresh bid / BUY at fresh ask, with OutsideRth=true. Confirm first, reconcile position and attached exits, cancel verified exits, re-read quantity, and submit once. A close limit still not confirmed filled after 30 seconds requests cancellation of the remaining exit; a terminal cancellation reports the remaining position rather than silently resubmitting. Working children and close orders from IBKR are shown; unsupported/other-client/uncertain broker orders remain read-only until reconciled. Paper-only safeguards remain enabled.
- Right-hand IBKR activity records tracked and recovered order requests, observed status/price changes, broker warnings/errors, fills, cancellations and modifications. Logs are for audit; not an order-state database.
- Candle chart: historical OHLCV is authoritative **per exact minute**, missing live minutes are retained, affected 1/5/15/30/60-minute buckets are rebuilt chronologically at session boundaries. Live real trade volume is never added again to a covered historical minute; live classified delta stays separately observed. Quote-only messages do not manufacture candles. Ticker switch clears stale quote/live state; live subscription can start while history is loading. Existing web chart, indicator UI and compact measured order-tag layout are retained.
- Test coverage: deterministic C# cases for session and warning routing, verified state guards, and bid/ask selection; JavaScript exact-minute reconciliation and simulated event-routing tests. A local Chromium launch was unavailable; visual rendering needs Windows verification. Windows CI and actual Gateway paper lifecycle must be checked separately. No live broker orders are sent during development tests.

## Release 2.0.28 — compact chart trading tags

- Only the trading-line presentation changes: the three description heads share the width required by the longest visible text, the price tags fit the price text, and the X buttons retain their existing actions. Tags are right-aligned and short connectors replace chart-wide order strokes to leave the candles unobstructed.
- The original candle/chart renderer, indicators, broker validation, cancellation and market-close logic are unchanged. Native fallback uses the same compact measured-width principle.

## Release 2.0.27 — aligned order lines and chart actions

- MainChart uses fixed-width, right-aligned entry, TP and SL heads, with matching left/right X controls and a separate price box. TP is green and SL is red; entry colour follows BUY/SELL. Display estimated gross dollar gain/loss and percentage where quantity and entry reference are known (before commissions and slippage).
- Both X buttons on the same row send that row's broker action ID to the existing confirmation and paper-only validation path. A working order cancels; a verified filled entry requests a market close. Unverified/read-only orders remain visibly non-actionable.
- Drag working entry/TP/SL heads or prices; the price preview moves immediately, and one modification request is emitted on release. Existing confirmation, same-client, account, fresh-quote and paper-session checks remain. Recovered bracket exit labels use IBKR parent IDs and, when the parent is no longer working, the recovered net position average where available. Unlinked exits remain generic working orders rather than guessed TP/SL.
- JavaScript event-routing and amount/percentage calculations were checked using simulated order data. Windows Release compilation and IBKR Paper execution remain to be verified.

## Release 2.0.26 — IBKR Portfolio account card and broker chart recovery

- Portfolio adds an ASJR-styled read-only account card per managed IBKR account: account ID, connection mode, net liquidation (balance), account daily and unrealised/open P&L, currency and last broker callback times in UK time. Uses reqAccountSummary (NetLiquidation) and reqPnL, with subscriptions restricted to the Portfolio view; cancel on exit/refresh. Missing values show — rather than zero. No cash balance or P&L inferred from positions.
- MainChart requests IBKR positions and all working orders on ticker load and every 15 seconds while connected, with no overlapping unnumbered snapshots and no execution-history query for chart refreshes. Recovered positions and price-bearing open orders display on MainChart regardless of creation client or restart; filter by contract ID and managed account, distinguish unbound manual orders by permanent ID. Stop-limit orders show trigger and limit; market orders and other orders without a supported fixed price remain in Working Orders. Last completed snapshot retained during refresh; no historical orders overlaid in backdate.
- Current positions/working orders are sourced only from broker callbacks, held in memory. No order database, no local journal lookup for chart recovery. Existing execution history and activity audit logs remain separate, not a dependency of current working order display. Current-session paper bracket management remains paper-only. Recovered/external orders are display-only: reqAllOpenOrders does not bind them; no auto-binding, cross-client modification, or unsafe attribution of net positions to a bracket. Same-client recovery of interactive management requires separate verified adoption work.
- Added deterministic coverage for broker currency/zero vs missing, exact stop-limit prices/ID, terminal and market orders without a fixed-price line. No order sent during testing; validate callbacks on paper Gateway.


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
