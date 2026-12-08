# ASJR Shared API Data Import V2 — Session handover

**Last updated:** 8 December 2026, 11:11 UK.  
**Development branch:** develop/orderflow-v2  
**Last verified implementation commit:** f5d0c73e62ac59fcfbcd892a7cbf9a7d85d9e26c  
**Production main:** 7e71f4ef7411039d54d81e42d96465dde498b367 (unchanged at last verification).  
**Current phase:** E — candidate health/watchdog adapter coded; CI pending. B2b remains open.

## Non-negotiable operator decisions
V1 importer stays as-is until the new shared importer is ready and an explicit cutover is approved. Do not modify existing V1 import implementation or activate the candidate during development. One live owner (182), one historical owner (184), one existing execution owner (185), same SQLite runtime and pacing. Both workspaces eventually consume the same shared data. Single-user lightweight system; no second production database/service or overlapping broker clients. No partial user release. No production restart or orders in offline development.

## Completed
- Created isolated ASJR_SharedData package from reviewed 20686c8 baseline, package-relative imports.
- Added candidate identity/SQLite tests and separate fixture regression interpreter; CI includes candidate suite after existing V1/V2 regression.
- Preceding V2 CI 48042282863: 174 Python cases passed, JS/Chromium passed. Synthetic captured-flow 27.347ms vs 3.911ms, transport 98.06% smaller; not measured VPS or import performance.
- Candidate is not wired to either workspace; no V1 files changed in Phase A.
- Documented mandatory per-task completion protocol in README and this handover.

## Latest verification
Candidate CI run 48044291375 is completed (success).

Verified log excerpts:
- Ran 61 tests in 6.312s
- Ran 108 tests in 4.367s
- Ran 5 tests in 0.016s
- Ran 66 tests in 4.309s
- SHARED IMPORT CANDIDATE | cases=66 | failures=0 | errors=0
- OFFLINE GATE PASSED; real-feed, resource and paper-pilot gates still mandatory.
[Candidate CI](https://github.com/raghunathbhandari/ASJR/actions/runs/48044291375).
Run from repository root: `python -m ASJR_SharedData.validate_candidate` (offline fixtures only). Full offline gate: `bash ASJR_OrderFlow_v2/validate_release.sh` in isolated development checkout with test dependencies and pinned chart vendor.
No VPS or actual IBKR performance, runtime cutover, or paper execution verified.

## Remaining tasks, in order
| Phase | Work | Status |
|---|---|---|
| A | Verify isolated baseline, fix any CI failures before starting B | Offline passed |
| B1 | Bounded live queue and batch SQLite thread, ordering, failure marker, shutdown drain, metrics | 74 candidate cases passed |
| B2a | Live-pressure scheduling, connection-local cache observation, atomic cursor checks, latency fixture, read-only recovery evidence | 81 candidate tests passed |
| B2b | Explicit partial-minute recovery, historical transaction latency and actual callback/commit verification | Pending; mandatory before cutover |
| C | Persistent historical connection with exclusive lease, serial centralized pacing, efficient scheduler/checkpoints | 88 shared tests passed |
| D | IBKR error-specific reconnection, backoff, data freshness, durable pacing reservation | 95 shared tests passed |
| E | Candidate heartbeat, persistent holds and existing watchdog adapter | Coded; eight tests pending CI; actual wiring/delivery pending cutover |
| F | Replay/burst/recovery, exact data parity, full regression and resource benchmarking; actual VPS verification only with approval | Pending |
| G | Controlled exclusive cutover, both workspaces read same owner, rollback rehearsal, paper pilot and explicit release | Pending |

## Exact next action
Verify E CI and fix failures. Next Phase F: resolve B2b partial-minute reconciliation (no silent incomplete coverage), safe manual history pacing handoff, replay/burst and historical transaction latency tests. Review persistent historical connection broker error events. Then prepare exclusive cutover wiring of existing server and watchdog, validate runtime and paper pilot only with approval. Update docs and handover in every commit.

## Session continuation prompt
Read ASJR_SharedData/README.md, ASJR_SharedData/SESSION_HANDOVER.md and ASJR_OrderFlow_v2/docs/14_DEVELOPMENT_PROGRESS.md from develop/orderflow-v2. Verify current HEAD and latest CI. Continue the first unfinished phase, respecting V1 unchanged, no duplicate import ownership, no production action and mandatory documentation after every code/task change. Report actual verified results and blockers. Do not ask the operator to repeat prior decisions.

## Mandatory completion protocol — every code change and task

Operator direction, 8 December 2026 UK: every implementation step, bug fix, optimization, test task and operational task must update the project documentation AND session handover before reporting the step complete. Record a failed or blocked task too; distinguish coded, tested, verified, deployed and runtime-observed status. No undocumented changes and no false PASS.

1. Before starting: read the latest handover and progress log, check branch HEAD and the preceding CI result; preserve completed decisions and identify the next unfinished task.
2. Implement the scoped change and regression tests. Record affected files, purpose, dependencies, decisions/assumptions, safety impact and rollback. Preserve V1 import implementation and existing production startup while the isolated shared V2 candidate is under development.
3. Run applicable tests; record exact commands, counts, outcome, CI run URL and tested commit. If CI is pending, say pending; follow up with actual evidence at the next step. Never label an unverified feature complete.
4. In the same implementation commit, update relevant README/architecture/data/UI/test/operations docs as appropriate, append progress entry and update the session handover with completed work, current status, blockers, remaining tasks in order and exact next action. Record final commit/run identifiers in a follow-up entry when known (a commit cannot contain its own SHA).
5. Before reporting completion, verify docs and handover are committed on the correct branch. Report code status, test evidence, commit/run, and remaining next step. Record any incomplete documentation or test blocker explicitly.
6. No partial production releases, new competing import owners, live broker orders, restart or deployment without explicit approval. Keep runtime secrets, raw private logs and data out of Git.

Minimum per-step record: UK date/time; task/phase; status; changed files; reason and constraints; tests/CI evidence; production impact; unresolved issues; remaining work; next action; rollback/recovery instructions where applicable. Documentation-only and test-only tasks follow the same rule.

## Phase B1 — bounded threaded live persistence (8 Dec 2026, 10:56 UK)
Implemented only in candidate: live_writer.py, collector.py and test_live_writer.py; eight new tests wired into validate_candidate.py. Existing baseline 66 candidate + 174 other Python cases passed in run 48044291375. One thread-owned SQLite connection for live ticks, FIFO bounded 10,000 outstanding including in-flight, up to 512 rows per transaction or 100ms from oldest queued tick. No new database or schema. Main-loop Flow is updated only after enqueue, not after durable commit; tape reads committed rows, so transient lag is expected. Writer reports accepted/committed/rejected, backlog, oldest age, commit duration and fault. Snapshot is stale when oldest outstanding exceeds 2s; writer failure blocks live import and leaves fsynced private unclean marker. Clean shutdown drains then removes marker. No auto-retry after ambiguous failure; an operator must reconcile possible partial-minute loss before removing marker (no automatic repair or deletion implemented). Historical checkpoint writes retain existing transactions on existing main connection; SQLite WAL serializes writers. This is not yet a unified single writer for all history; DB contention and data_version invalidation caused by live writer commits may still affect event-loop and cache performance. Startup restore remains synchronous. Phase B2 must address these issues, benchmark latency and design explicit coverage recovery before declaring B complete. No production wiring or V1 changes. Tests: python -m ASJR_SharedData.validate_candidate; CI pending. Rollback in development only: revert this candidate commit; no runtime migration.

## Phase B2 — coordination, cache and recovery evidence (8 Dec 2026, 11:00 UK)
Verified B1 CI 48045152448 on bbdaa19: 74 candidate +174 other Python =248 cases passed, JS and Chromium passed. New changes: live_writer.py samples its connection-local data_version (own live commits excluded), exposes last observation age and bounded 256-batch oldest-queue-to-commit p95. GapFill uses this observation only while READY and <=500ms old; otherwise conservative main connection invalidation. Both source switches and changes invalidate all relevant caches, including tick-ready. Observation is eventual, not instantaneous; main-loop historical commits also invalidate. History scheduler defers under live backlog >=25% or oldest >=250ms, main connection runtime busy_timeout=100ms, busy scheduler rollback/retry; preserves original history pacing and transaction boundaries. Tick schedule inserts only missing keys in one batch, reuses already scheduled starts; historical cursor compare-and-update before inserts prevents stale page duplication, transaction atomic. New private JSON unclean marker includes run ID/start time; recovery_report.py read-only identifies committed stream tails and flags review from last committed minute, never clears marker or claims complete coverage. Legacy marker remains blocked. Actual automatic partial-minute replacement/reconciliation is NOT implemented: live-precedence merge must not silently treat partial minutes as complete. Need design and tests before cutover. New seven B2 tests and 4,000-row offline synthetic SQLite fixture added to candidate suite; CI pending. Main-loop historical operations still synchronous; <=100ms busy wait is not a callback latency guarantee. History writes still have a separate SQLite connection; no full unified write dispatcher. No VPS measurements, production activation, V1 changes or orders. Rollback is development revert only; no schema migration. Next: verify CI, implement Phase C persistent historical connection and centralized pacing with existing lease, then complete explicit coverage reconciliation and remaining gates before cutover.

## Phase C — persistent historical session (8 Dec 2026, 11:05 UK)
B2 CI 48045937589 passed 81 shared +174 other Python cases =255; JS/Chromium passed. Synthetic 4,000 records accepted and committed, zero rejected, enqueue p95 0.0011ms vs inline 0.0035ms; oldest-batch persistence p95 12.68ms (fixture, not full callback or VPS). Implemented history_session.py and integrated gapfill.py: one lazy read-only client 184 with exclusive existing historical lease held until disconnect; idle release after 60s, close on maintenance/resource guard or cancellation, no parallel requests; conservative 25s global request-start spacing, 60 weighted/600s guard, BID_ASK weight two, 600s pacing cooldown, 60s connection failure cooldown preserved across reconnect within session. Keep original scheduler priorities, 20s cycle and tick-specific pacing; no speedup by weakening limits. Seven mock session tests added; CI pending. Existing manual seed still uses separate exclusive lease and may be blocked while candidate is busy; do not run both. Session pacing state currently in memory, restarts/manual handoffs need further protection; actual broker connection/latency unverified. B2b partial-minute reconciliation remains blocked until explicit coverage repair. No V1 change, deployment or production order. Rollback development revert only. Next: verify C CI and implement D error-specific reconnect handling and persistent pacing evidence before cutover.

## Phase D — IBKR connectivity and pacing continuity (8 Dec 2026, 11:08 UK)
Phase C CI 48046506124: completed (success). Ran 61 tests in 6.236s; Ran 108 tests in 2.501s; Ran 5 tests in 0.008s; Ran 88 tests in 2.842s; SHARED IMPORT CANDIDATE | cases=88 | failures=0 | errors=0; OFFLINE GATE PASSED; real-feed, resource and paper-pilot gates still mandatory.
Candidate changes collector.py, gapfill.py, history_session.py: 1100 pauses history and invalidates freshness; 1101 schedules controlled clean socket resubscription (preserves existing 16s per-symbol request interval); 1102 preserves retained subscriptions and requires fresh quote/trade before receiving; 1300 latches port-change operator hold in process, no auto port change; 2107/2108 informational; global 10197 triggers bounded reconnect. Reconnect delay 20/40/80/160/300s capped, reset after fresh trade. Historical worker cancels active job on connection loss and releases idle connection while disconnected. Durable private pacing reservation written/fsynced before each historical call; new session conservatively waits remaining 600s after previous owner's last reservation, including failure/cancellation; same session maintains original 25s/weighted pacing. Legacy/manual seed does NOT share ledger: forbid manual imports during candidate pilot until unified handoff is implemented. 1300 hold is in-process only; watchdog integration must prevent restart bypass, and broker events on historical connection need further validation. Seven new fixture tests (six reconnect, one cross-session pacing). CI pending for D. No actual IBKR data, production activation, V1 changes or orders. B2b partial-minute reconciliation remains mandatory. Next: verify D CI, Phase E watchdog and alert integration; ensure safety holds persist across restarts before cutover. Development rollback: revert candidate commit only.

## Phase E — shared importer health and watchdog adapter (8 Dec 2026, 11:11 UK)
Verified D CI 48046994011 on f5d0c73: 95 shared +174 other Python=269 passed, JS/Chromium passed. Added health.py (5s sanitized heartbeat in existing candidate event loop, fixed status/evidence, queue/commit and history metrics, 45s stale threshold, >=2s backlog or >=50% queue critical, persistent fsynced port-change hold, never automatically clears holds), collector.py heartbeat/hold integration, watchdog_adapter.py (adds existing report check, reuses existing fault/recovery Discord delivery and incident allowlist, blocks existing automatic startup on persistent holds), eight offline health fixtures in candidate validation. Opt-in adapter requires enable_shared_import_v2 and explicit wiring into the existing scheduled watchdog at cutover; no timer/service modified, no actual Discord delivery tested. Healthy running writer has unclean marker by design; it blocks automatic startup but is not alone a live health failure. Stale heartbeat with marker is critical, even during maintenance/intentional stop. Port hold survives collector restart; private marker never deleted by code. No V1 modifications, production start, broker requests or deployment. CI pending for E. Remaining B2b partial-minute recovery and history manual pacing handoff mandatory; actual callback/VPS, watchdog wiring and alerts, and paper validation still required. Next verify E CI, then Phase F recovery/replay/performance gates before cutover. Rollback development revert only.
