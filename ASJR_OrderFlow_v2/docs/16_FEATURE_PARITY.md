# MckV2 feature parity audit — Dec 8, 2026

Basis: reviewed V2 d75b287, V1 Institutional/VisualTrading sources, approved docs/13 plan and docs/15 release gate. Status distinguishes implementation, fixture verification and runtime evidence. Stage 13 CI failed browser timeframe switch; repaired mutable band-cache key on current development branch; rerun mandatory.

| Area | Evidence / current state | Remaining gate |
|---|---|---|
| Three native chart instances, independent timeframe and modes, selected ticker | web/app.js, chart-panel.js, preview.py; Stage 10 CI passed | final browser rerun, actual ticker/contract roll |
| D-1/D0 VP, delta, footprint, line, balloon, Renko, selected candle review | chart-core.js, chart-panel.js, workspace-tools.js, V1-derived helpers | live coverage and numerical parity |
| PDH/PDL, OVH/OVL, POC/VAH/VAL, RTH | source-provided reference mapping, estimated fields labelled | actual coverage/source; ORH/ORL not invented, no verified producer identified |
| VWAP and optional ±1/±2 weighted population sigma | captured footprint estimate only, existing session key; JS fixture passed | confirm equity SMART evening and timeframe boundary alignment; not trade-level certified |
| All seven palettes and dark/light | chart-core palette and app CSS variables | visual comparison all controls, actual PC/mobile |
| Splitters, local layout, maximize/restore, collapsed trade | coded; improved saved bounds and collapse persistence | browser ultrawide/mobile rerun and actual device |
| L1 quote ladder and recent trades | only real captured bid/ask sizes, stale indicator; no L2 invented | quote age and live comparison |
| Manual entry, edit/drag, cancel/close/clear, MES 1 | gated V2 route delegates V1 owner; tests fake owner; V1 can_open excludes same-symbol existing position/order | actual paper pilot, ack and journal reconciliation; direct V1 route is not new V2 gate |
| Orders/positions and compact filled/today records | existing broker owner and report paths; on-demand history | final browser rerun and real paper history |
| LogsView, health, resolve, Discord/private reporting | original diagnostics and watchdog; sanitized V2 row | actual VPS notification/recovery evidence |
| One market socket, shared timeframe hubs and tape | multiplex fixture verified; full resync/patch | account-state still separate 3s HTTP poll; no new IBKR subscriptions |
| Incremental aggregates and profile reuse | captured-flow cache, exact-input profile memo, 170 Python cases preceding stage | historical SQL and recovered footprint merge still full; no measured CPU/RSS benefit |
| History scope | existing full V1 archive preserved; bounded packet cap, not silent truncation | explicit older-page loading not implemented; cap may block oversized snapshot |
| Performance | fixture transport reduction only; existing 2s sampling, not proposed 4–10Hz; synchronous snapshot work | measure actual CPU/RAM, event loop, paint and broker ack, optimize if needed |
| Linked crosshair | optional proposal, not implemented | confirm whether required; independent charts work |
| Release | isolated branch, private runtime marker disabled | final CI, baseline, live read-only candidate, safe flat/reconciled paper pilot, explicit promotion |

No waiver of plan gaps, no full parity certification. Actual live VPS access unavailable in this session; no deploy or orders. Do not treat offline tests as production readiness.

## G4 verification update — 8 December 2026 UK
G3 integrated offline gate passed at ae0e8c6 ([CI 48050644186](https://github.com/raghunathbhandari/ASJR/actions/runs/48050644186)), including shared ASGI HTTP/WebSocket fixture. G4 extends coverage fences; CI pending. Existing parity table remaining gates still apply: older-page loading, ORH/ORL producer verification, optional linked crosshair decision, numerical/visual/live parity, actual VPS metrics, broker acknowledgement and rollback/paper gates. No full parity certification or production release.

## APP-A — centralized market and account workspace stream (8 December 2026 UK)
G8 shared importer CI 48054726952 at f4f2eea passed. Single-user design: keep existing FastAPI/collector/visual owner, add opt-in account frame to same V2 WebSocket (legacy market-only probes unchanged). One shared asynchronous existing-owner account read in flight at most, minimum three-second sampling, cached result <=10s with age; no extra broker client or browser account/capability polling. Account fetch cannot hold up market publication; order command invalidates account epoch before/after and response carries epoch, stale account frames rejected. Explicit command/settings/history remain HTTP. Account failures disable arm; no retry of orders. Browser fixture now receives account from socket and asserts zero account HTTP poll. Two new async tests. CI pending; no deployment. Next verify CI, then simple bounded cadence/cache improvements and remaining chart/trading safety. Rollback development revert only.

## APP-B — simple adaptive refresh and reference SQL reuse (8 December 2026 UK)
APP-A CI 48055845347 at 47a0a83 completed success. Active browser workspace aims for 4 Hz only when receiving and cheap, adaptive per-frame floor from measured construction time (~10% core/frame), errors/stale fall back to 2s or slower. Legacy market-only probes keep prior cadence. Suppress identical snapshot revisions; throttle unchanged heartbeats/account messages to 1s. Account age measured conservatively from read start. V2-only bounded reference SQL cache in shared candidate uses same-connection total_changes and existing external observation invalidation, max 12 entries/12k rows, no new thread/DB, cleared on last viewer. Tests for unchanged revision/cadence and exact same-length local/external updates. Historical footprint full merge remains a limitation; no claim of full incremental merge or measured live CPU gain. CI pending. Next APP-C chart accuracy, bounded history display and provenance; APP-D safety. No VPS action; rollback development revert only.

APP-B1 correction: CI 48056442580 failed test_failure_recovery (1 != 2). A recovery with identical packet data must still issue new revision to clear browser waiting state; force revision when recovering from sampling error. Retained existing failure test. Integrated CI pending. No deployment.
