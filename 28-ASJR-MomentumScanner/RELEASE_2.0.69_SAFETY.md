# ASJR Momentum Scanner — Release 2.0.69 safety and capital protection (planned)

**Status:** Planned for the next release, following Raghu's review and approval on 1 January 2027. Implement after Raghu completes his current 2.0.68 testing and reports the outcome; do not start a competing implementation while his current test is underway. This is an implementation and acceptance checklist, **not a claim that the fixes have shipped or passed tests**. Current software version remains 2.0.68 until the implementation is released.

## Purpose

Protect the broker balance and prevent unintended exposure, wrong-order cancellation, stale-context actions and loss of protection. The scanner and charts remain research/manual execution tools; no automated trade entries. Use the same centralized order logic for paper and live, with stricter live authorization. Maintain the fast chart workflow: no routine per-drag confirmation popup, but all order mutations must pass server-side/native validation.

## Mandatory next-release changes

| ID | Severity | Requirement |
| --- | --- | --- |
| R69-01 | Critical | Implement a central capital and exposure gate: configurable maximum order notional, aggregate open/pending exposure, position size and daily loss limit. For fully funded USD stock mode use verified fresh settled USD cash, less the reservation for outstanding buys and a fee/slippage buffer; do not use GBP equivalent, net liquidation or margin buying power as available USD cash. No new borrowing in that mode. A hard cap must remain valid at the actual execution price (use a bounded limit or block an unbounded market order). Reject stale, missing or insufficient funds. Explicit approval/configuration is required to permit short selling or margin use. The owner chooses the numeric limits, not the software. |
| R69-02 | Critical | Explicit session-level live trading arm, default disarmed. Validate the configured expected account against broker-reported identity and environment (not just port 4001/4002); display unmistakable PAPER/LIVE state. Disarm on reconnect, account/context change, restart or uncertain synchronization. Read-only research must remain available. No automatic orders on arm, startup or reconnect. Centralize checks across both charts and reports. |
| R69-03 | Critical | Close/cancel/modify only positively linked broker orders using account, contract/conId, client ID, order ID, permanent ID, parent/OCA and verified ownership where applicable. A recovered position's X must never cancel an unrelated opposite-side standalone order merely because ticker, side and quantity match. Refuse ambiguous orders: zero cancel requests and zero new submit requests. Preserve unrelated orders and protect against an accidental net-position flip. |
| R69-04 | High | Require a fresh, complete and consistent broker snapshot taken after the most recent fill/order action, with no unresolved action, before increasing exposure or replacing exits. Check current quote, session, price reasonableness, contract and position. Deduplicate fast clicks and same-ticker actions from both MainCharts, retain pending identity until acknowledged/reconciled, and handle mobile/TWS changes, partial fills, late or out-of-order callbacks, rejections and disconnect/reconnect. No blind automatic resend. |
| R69-05 | High | Verify parent/child and OCA lifecycle, including sequential bracket submissions and failure between legs. Show protected/unprotected status clearly; alert immediately about a missing, rejected, expired or cancelled SL/TP or mismatched exit quantity. Preserve user choice to trade without SL/TP; never silently imply protection. TP DAY expiry and native overnight stop limitations must be visible; do not promise a stop price/trigger outside its supported session. Do not create an orphan exit or over-close. |
| R69-06 | High | Add an emergency lock to block new exposure while preserving existing broker-side protective orders and permitted, verified risk-reducing actions. Do not auto-cancel all orders or auto-flatten positions. Keep manual IBKR/TWS/mobile emergency access independent of scanner. |
| R69-07 | High | Security: default to localhost Gateway, never expose local API ports publicly, use official verified IBKR SDK and known Python/dependency/runtime paths, pin and audit packages (including transitives), restrict local application/config/journal permissions, redact account IDs from shared logs and CSV exports, exclude trade journals and secrets from Git, and keep WebView isolated with strict origin/message validation. No broker passwords or balance transmitted to Yahoo/news; research and order routes remain separate. |

## Acceptance tests (all required before enabling live execution)

| Test | Expected result |
| --- | --- |
| Insufficient settled USD, other currency balance positive, stale/unknown balance, one share above cap, two individually allowed pending orders exceeding combined cap | Reject before any broker submit; no margin loan or excess exposure. |
| Price spike/slippage, quantity typo, configured max loss reached, short/margin not enabled | No increase in exposure, valid risk-reducing actions still available. |
| Wrong account/port, live connected but not armed, restart/disconnect/reconnect | No new order until correct account and fresh state explicitly armed; no automatic resend. |
| Recovered +100 position, unrelated SELL LMT 10 (same account/client/ticker) | Exactly 0 cancels and 0 new submits; explicit ambiguity reason. Repeat with wrong permanent ID and other client. |
| Duplicate chart clicks/two windows, mobile fill during refresh, partial fill, duplicate or delayed callback | Correct net position and quantity; no unintended duplicate/reversal, no action on stale context. |
| Reject/disconnect between entry and exits, partial fill/cancel race, OCA cascade, TP expiry, stop outside supported session | Correct broker state reconciliation; conspicuous warning if protection absent or uncertain; no unverified replacement, unintended order or orphan exit. |
| Emergency lock while TP/SL working | Blocks new exposure without cancelling protection; verified close/reduction remains available. |
| WebView message with unknown origin/stale token/incorrect identity, attempted external navigation, dependency and journal inspection | Reject unauthorized mutation; no secrets or broker data exported; dependency and security checks documented. |

## Release gate and documentation

- Build on Windows and run offline deterministic tests (including mocked broker calls and zero-action assertions), existing chart/scanner/IBKR order regressions and the two-window test. Then complete the lifecycle in **paper** Gateway: entry, partial fill, TP/SL, modify, cancel, close, restart recovery, delayed callbacks and separate manual TWS/mobile order.
- No live broker test or order submitted by the development agent. Raghu controls live account authorization; a paper pass is not a guarantee of real-account execution. Keep live execution disabled until the safety gates pass and the actual release is reviewed.
- Integrate final tested results into README, AI_HANDOVER.md and LEARNING.md at release time; distinguish offline tests, Windows build, paper Gateway evidence and any later live validation. Use the regular next release number, not a beta; don't change the software version for this planning document.
- Preserve the current location-based strategy, indicator/chart behavior and cache, no additional broker connection, broker as the authority for orders/positions. A local journal is audit evidence, not permission to recreate orders. Once implemented, document the exact new settings and safe defaults.

## Audit provenance

The 1 January source audit was against 2.0.68 at commit [70e2712](https://github.com/raghunathbhandari/ASJR/commit/70e271271c6649a5ba34b7cdfce9aa44ddad19ca). Key paths: ScannerManager.PaperOrders.cs (entry validation and live-account alias), ScannerManager.PaperClose.cs (recovered close), ScannerManager.IndependentOrders.cs (exit reconciliation), ScannerManager.MainChart.cs (snapshot/identity), IBConnection.cs (routing/account summary/order construction), MainChartForm.cs (chart actions/quantity), WebChartWorkspace.cs and MainChartWeb/index.html (bridge). Static findings, not an observed loss or compromise. See [IBKR Account Summary](https://interactivebrokers.github.io/tws-api/account_summary.html) and [IBKR API settings](https://ibkrcampus.com/campus/trading-lessons/installing-configuring-tws-for-the-api/).
