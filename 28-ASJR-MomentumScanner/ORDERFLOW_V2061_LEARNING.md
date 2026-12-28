# MainChart — V2.0.61 source review and implementation contract

Source: repository main, ASJR_OrderFlow_v2/web/index.html (version 2.0.61).
Native scanner integration release 2.0.16 is a **read-only integration and order-preview milestone**, not an execution release.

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

The old executor is paper-specific. Do not treat changing the Gateway port as sufficient to migrate the Python paper owner to live trading. The scanner currently has no tested C# order transport.

## Approved workspace
- MainChart menu; one workspace in the current scanner project. Three synchronized ticker charts, 1H/15m small charts, 1m main chart; independent frames and controls; golden/Monk reference levels, existing green/purple candles; existing common 1m cache and historical cutoff. No scanner filter changes.
- One L1 watchlist request after the populated chart loads, shared by the three panels; close or switch ticker cancels it. No historical tick backfill or Level 2. DOM shows L1 best bid and ask only; blank depth means unknown. No footprint, delta or CVD.
- Same selected connection for all account types. Port labels are hints, not identity; account IDs displayed from broker. Backdate disables L1 and broker-report requests.
- Preview BUY/SELL, LIMIT/MARKET, quantity, saved SL/TP percentages, editable prices and draggable main-chart lines; risk/reward local. Market entry reference can change, limit/SL/TP can be dragged. Drag never sends a command. OK currently validates preview only.
- Intended execution after separate verified integration: pressing OK sends new bracket or pending modification, solid broker-confirmed and dashed proposal, beep only after authoritative broker acknowledgement. Cancel discards preview only. Existing orders modifiable only by validated owner. No automatic orders.
- Report area below charts: positions, working orders, executions, trade history and daily summaries, account-wide snapshot, UK time, refresh, filter and CSV. Persist deduplicated execution records by account and execution ID. Reports are partial until broker snapshot completion; note IBKR execution query has a limited retrieval window. No implied full account history.

## Execution integration gate (not implemented in 2.0.16)
- Use broker-issued nextValidId plus observed order ID floor; never use scanner request IDs as order IDs.
- Verify connected account, exact conId, instrument tick/market rules, permissions, fresh tradable quote, valid bracket, actual quantity and price sides. Backdate cannot transmit.
- Before accepting an entry, reconcile current positions/open orders/executions and journal. Assign durable orderRef, reserve unique parent and child IDs, log intention before network send. Bracket transmit flags false, false, true. No blind retry after ambiguous response.
- Track broker acknowledgements, partial fills, rejections, cancelled/inactive statuses, linked child effects, disconnect/reconnect and restart recovery. Do not strip protective orders or infer fill based on call success; no modification of orders not owned by this client.
- Confirm modifications individually with explicit OK, and keep confirmed vs proposed lines distinct until callbacks. Validate against order status and fill size at submission, never create duplicates or exceed current open quantity. Test cancel, close and partial-close behavior on paper first.
- Add mock transport tests for every side-effect and unknown status. First live-capable build must be tested with actual IB Gateway paper account and the user's official SDK, then use identical validated logic for Live. Do not beep on local preview.

## Current limitations
2.0.16 has no placeOrder/cancelOrder calls and cannot execute or modify actual orders. Uses the native WinForms cached chart renderer (not a pixel-identical browser port); frames 1/5/15/30/60, existing observed-session rules; extra 4H/1D and resizable split panes not included yet. Existing scanner refresh supplies new completed minutes, plus cache reload; L1 mark is separate, not synthetic OHLCV. 2.0.17 adds direct typed US stock/ETF lookup with exact SMART/USD contract resolution and shared 1m/daily candle fetches. Reports are raw observed snapshots, execution-level realised P&L and receipt-date summaries by currency, not reconstructed round-trip trades, full win rate or guaranteed all fills. Unknown broker time zone is preserved raw; receiving time shown in UK. No full account mark subscription. Actual broker callbacks and native chart visuals require Windows/IBKR validation.

Reference: IBKR TWS API docs https://interactivebrokers.github.io/tws-api/md_request.html, https://interactivebrokers.github.io/tws-api/tick_types.html, https://interactivebrokers.github.io/tws-api/positions.html, https://interactivebrokers.github.io/tws-api/market_data_type.html.
