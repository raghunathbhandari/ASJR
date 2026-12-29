# ASJR Momentum Scanner — Session Handover

Date: 29 December 2026 (UK)
Latest reported release: V2.0.35
Main guide: [README.md](README.md)

## Current state
Release build and self-tests reported passed in development handover. Actual deployed binary, source parity and runtime behavior have not been independently verified. Existing PowerShell update script is the reported deployment method.

## Locked requirements
- IBKR is the source of truth; no local order database dependency.
- Load broker orders on chart open regardless of creation source, subject to API visibility.
- Same execution logic for all configured ports; display account and port.
- Multiple orders on same or different tickers.
- No confirmation popups; retain risk checks; execution beep requested.
- Actual fill line, visible X controls, editable SL/TP after fill.
- Pending entry X cancels; filled entry X closes at market subject to session handling.
- Position rows have Close; pending orders cancellable from order book.
- Show gain/loss using actual broker position cost and current price; pending orders are not filled positions.

## Latest release changes
V2.0.35 adds row-level position close, removes port 4002 restriction, and requests immediate refresh on fill/terminal callbacks, normally next 500 ms UI tick rather than waiting for 15-second snapshots. Existing risk checks and no-popup behavior retained.

## Observed execution review
NVDA #1097: submit 12:44:00, acknowledgement 12:44:01, fill 12:44:06 UK. Six seconds total, five after acknowledgement. Extended-hours MKT is a marketable limit; immediate fill not guaranteed. Submission independent of scanner cycle.

Earlier NVDA #1080 execution log at 12:18:56 UK showed fill 141.17, quantity 1, request N/A and no matching in-memory request. Investigate correlation for locally submitted orders; external orders may legitimately lack local request metadata. A separate gap execution was reported; cause not established.

## Next session — runtime validation
- [ ] Verify installed version and connected account/port.
- [ ] Validate submission, acknowledgement, fill and UI refresh timestamps independently.
- [ ] Verify no confirmation popup and execution beep.
- [ ] Verify actual fill line and current-price P&L, including shorts and partial fills.
- [ ] Verify order book cancellation and position-row Close.
- [ ] Verify SL/TP adjustment after fill and correct bracket linkage.
- [ ] Verify multiple orders, same-symbol handling, external orders and restart/reconnect recovery.
- [ ] Verify close/cancel behavior with partial fills, outstanding protective orders and repeated clicks; prevent accidental reverse positions or duplicate closes.
- [ ] Review extended-hours limit behavior and gap execution against requested price, broker order type and fill.
- [ ] Verify no scanner-cycle dependency and identical execution logic across ports.
- [ ] Confirm V2 source and release artifact are synchronized with repository before relying on documentation as implementation evidence.

Use controlled testing before risking live capital. Do not infer that reported self-tests prove broker runtime behavior. Earlier patch-by-patch V2 release history is not available in this handover.

## Next priority
Execution reliability, correct broker-state reconciliation and latency measurement before new features.
