# ASJR Momentum Scanner — Development and Learning
Baseline: 29 December 2026 UK; latest reported release V2.0.35.
Sources: development discussions and reported release handover, plus historical V1 README. Requirements and reported changes are not proof of runtime implementation. Intermediate release numbers are not reconstructed.

## 1. Discovery and research
- C#/.NET 8 Windows application, IBKR Gateway API, configurable client ID and connection port.
- Initial discovery evolved from gap/momentum boards to discovery-first workflow with top gainers and most active candidates.
- Configurable price, gain, average/current volume, market cap, result count and refresh filters; earlier requested defaults include average daily volume >=1M and gain >=3%.
- Enrichment via Yahoo: news sentiment, revenue YoY, earnings information. Distinguish not yet processed (NA) from processed with No News; missing is not zero.
- Multi-column sort with gap, news and volume priorities; retain stable selection and positive/negative colors. Double-click ticker opens TradingView web; news and fundamental links must point to their respective pages. Heatmap and sector links support market context.
- Themes: Dark, Bright, Monk and Blue-purple; persistent INI and logs. Historical scan archive is append-only JSONL by UK date with scan IDs and timestamped enrichment; no retroactive substitution of news into prior snapshots.
- Research workflow: market -> sector -> stock, Direction -> Location -> Aggression. Breakout and afternoon fade are research ideas, not validated automated execution strategies.

## 2. Chart and manual trading evolution
- V2 adds chart-based manual order management, unlike V1 discovery-only architecture.
- Display entry, SL, TP, actual broker fill and visible X controls. Entry X cancels pending order or requests market close when filled; protective levels remain editable after fill.
- Buy/sell colors distinguish direction; line heads and X placement must remain usable.
- Multiple orders on same or different symbols must be supported. On chart load, retrieve orders from IBKR even if created outside ASJR; reconcile broker state on reconnect.
- Reports include portfolio/positions and order book. Row-level Close for positions and Cancel for pending orders. Show current-price P&L using broker actual cost and signed quantity; pending order reference P&L is not realized or unrealized position P&L.
- User confirmed displayed amount looked correct in one test; general correctness for shorts, partial fills, commissions and currency remains to be validated.
- No confirmation popup for order actions; user confirmed popup removed. Execution beep requested, runtime confirmation pending.

## 3. Locked architecture
IBKR is authoritative for orders, executions, positions and account. Do not store order information in a local database or depend on local creation metadata to render orders. Local diagnostic logs and scanner research archives are separate concerns.
Same order logic regardless of connection port; no paper/live branching or port 4002 restriction. Show account and port; use correct API permissions and retain risk checks. Scanner cycle must never gate order submission.
Execution flow: UI request -> validation -> IBKR API -> acknowledgement -> fill/status callback -> immediate refresh request -> UI reconciliation.

## 4. Observed issues and lessons
| Observation | Lesson / follow-up |
|---|---|
| NVDA #1080 fill 141.17 qty 1 at 12:18:56 UK, request N/A | Broker execution may exist without matching in-memory request. Correlate local requests using broker identifiers; external orders may legitimately lack local request metadata. Do not invent requested price. |
| Gap execution reported after popup removal | Investigate requested limit, actual order type, session, quote and execution price. Cause unconfirmed. |
| NVDA #1097 submit 12:44:00, ack 12:44:01, fill 12:44:06 | Separate submission, acknowledgement, fill and display latency. Five seconds elapsed after acknowledgement; no evidence scanner blocked this order. |
| Extended-hours MKT uses marketable limit | Immediate fill is not guaranteed; price eligibility and liquidity matter. |
| Position snapshot interval 15 seconds | V2.0.35 requests immediate refresh after fill or terminal callback, normally next 500 ms UI tick. Target is not measured guarantee. |
| Missing fill line, locked SL/TP and missing X reported | Chart must reconcile actual broker state and retain controls after fill; validate all transitions. |
| Second order previously blocked | Track individual order identity rather than assuming one trade per ticker; verify bracket ownership and net-position semantics. |

## 5. Engineering safeguards to validate
- Broker identifiers and account scope for order correlation; handle duplicate/out-of-order callbacks and partial fills.
- Reconnect/restart reconciliation and externally created orders; API visibility may vary by client and permissions.
- Prevent duplicate close requests and accidental reverse positions; coordinate protective order cancellation with close and partial fills.
- Keep request price, acknowledged order price, execution price, current quote and P&L separate. Timestamp logs in UK time and preserve broker timezone.
- Test marketable-limit behavior, stale quotes, rejection, cancellation, modification and missing data. Do not treat acknowledgement as fill.
- These safeguards are validation/design recommendations, not claims of completed implementation.

## 6. Latest release
V2.0.35: row-level Close in Reports -> Positions, common order logic across configured connections, removal of port 4002 restriction, account/port visible, faster refresh after execution, existing risk checks and no-popup behavior retained. Release build and self-tests reported passed; use existing PowerShell update script. Deployment and source parity not independently verified.

## 7. Next session
Prioritize execution reliability and latency measurement, then new features. See [SESSION_HANDOVER.md](SESSION_HANDOVER.md) for runtime checklist and [README.md](README.md) for current workflow and historical V1 details.
