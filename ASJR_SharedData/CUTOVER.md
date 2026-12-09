# Shared importer cutover — preparation only

## PAPER test release — promotion, 9 December 2026, 16:11 UK

V2.0.38 promoted by verified fast-forward to main at application/documentation SHA `ac6efa10d8e56d4fbacf1bc5a737f18ec829035c`. CI #58 passed at exact code SHA `0a477c37bd225254a07d25238aa089209160dc7b`; only eight Markdown documents differed before promotion. This section supersedes earlier main-not-promoted statements. VPS fetch/merge succeeded to V2.0.36, but the running BOT restart and V2.0.38 installation remain operator actions. Use one SSH block below (existing PAPER account must be flat, zero working/unresolved orders, safe window, no recovery hold):

```bash
cd /root/trading/ASJR &&
git fetch origin main &&
git merge --ff-only origin/main &&
bash ASJR_OrderFlow_v1/bot.sh off &&
bash ASJR_OrderFlow_v1/bot.sh start
```

Explicit fetch/merge replaces git pull because the VPS reported "Cannot fast-forward to multiple branches". For UI-only updates use just cd/fetch/merge and refresh; no restart if backend already current. Keep normal Discord two-command workflow only if its Git helper succeeds. No shared-import activation, runtime marker changes, LIVE trading or actual broker acceptance performed by promotion. Existing PAPER configuration only; first shared importer cutover remains separately guarded. Stop on any refusal, no forced reset or retries. Documentation-only follow-up after promotion.

## Current status — PAPER test release, 9 December 2026, 14:16 UK

**This section supersedes earlier pending-test and release-readiness statements.** Current production main remains `80c4bb832b4cd664d08b15ab6dd1cd2e7ff5c64d` (V2.0.36). No promotion, deployment, VPS restart, broker connection change, activation or order was performed in this documentation session.

- V2.0.37 PAPER candidate: `develop/orderflow-v2`, verified code SHA `4882376babeff5c8be9bf03c5a4ca09e4613b8fc`, [CI #57](https://github.com/raghunathbhandari/ASJR/actions/runs/48318740386) completed success: 72 V2 + 121 V1 + 5 engine + 183 SharedData = 381 Python test executions, zero failures/errors; JavaScript, actual Chromium desktop/mobile and synthetic benchmarks passed. SharedData weekday/calendar reference and manual-downloader guard compatibility corrected, bounded cache and ownership fencing retained. Consolidated regression reports all independent groups even when one fails; any failure blocks release.
- V2.0.38 separate candidate: `develop/orderflow-mode-switch`, verified code SHA `0a477c37bd225254a07d25238aa089209160dc7b`, [CI #58](https://github.com/raghunathbhandari/ASJR/actions/runs/48320397421) completed success: 73 V2 + 127 V1 + 5 engine + 183 SharedData = 388 Python test executions, zero failures/errors; all JS, actual Chromium desktop/mobile including mode dialog, and synthetic benchmarks passed. Menu → Trading mode → PAPER/LIVE → Validate. Actual server mode displayed independently of selection. PAPER preflight verifies single DU account, fresh positions/open orders/local working orders/unresolved journal under existing execution lock; cross-origin and invalid requests rejected. LIVE remains locked: selector is validation only, no actual switch, order, cancellation, gateway or configuration mutation. No extra broker connections or recurring mode polling.
- CI #58 synthetic aggregation: full median 26.947 ms, cached 3.797 ms; incremental wire reduction 98.06%, exact parity. These are fixture results, not measured VPS, broker or live browser latency.
- Next stage is named **PAPER test release**. Operator will manually test under real market conditions using the DU paper account, provide screenshots/errors and request practical UI refinements. Priorities: desktop/mobile chart responsiveness and lightweight UI; ticker add/disable/remove/backfill and all-three-chart switching (two full-tick primary streams plus five candle-only secondary slots); Entry/SL/TP drag, confirmation, orders/modify/cancel/close and visible status; mode validation; actual account and contract qualification, real-time L1, margin what-if and broker acknowledgment, D0/D-1 references and coverage, CPU/RAM/SQLite and pacing. MES fixed to one contract. Preserve existing architecture and trading logic for UI-only changes. Record confirmed feedback, fix/test, update docs/handover each iteration.
- **Pending:** review exact release SHA and scope, verify actual VPS baseline and controlled shared-import cutover/acceptance, positive broker reconciliation, backup, exclusive ownership, watchdog hold and historical cooldown; no bypass of existing startup gates. PAPER only. Actual LIVE routing (separate approved account, gateway, journal/runtime isolation, execution/report/health guards) is future work, never enabled by this menu. Do not treat offline PASS as actual IBKR acceptance. Routine already-approved PAPER releases use existing Git pull/restart instructions; UI-only updates pull/refresh when backend is already current. First shared cutover is separate. No user test feedback received yet.

## Current operator instruction — two-command PAPER test releases (9 December 2026 UK)

**Latest clarification (9 December 2026 UK):** UI-only releases do not require a BOT restart. After reviewing the entire deployed-to-candidate diff and confirming it is frontend-only, promote the approved test release; Discord uses only `!GITPULL`, SSH uses only `cd /root/trading/ASJR && git pull --ff-only origin main`, then refresh the browser. Backend or mixed releases retain the two Discord commands / one combined SSH block below. If backend changes have not yet been restarted, treat as mixed. Do not confuse the frontend version with the backend startup identity. This clarification supersedes any earlier unconditional restart wording for UI-only changes.

This is the latest instruction and supersedes older multi-command routine test-release examples below. Single operator, existing PAPER test workspace only. Give exactly one copy-paste SSH block containing both operations, or exactly two separate Discord commands, for the requested access method. Always update relevant documentation and session handover in the same work cycle, including for changes to release instructions. Do not ask the operator to repeat separate status, health, logs or confirmation commands for a normal test update. AI prepares the candidate, reviews scope and reports the exact version/SHA, test status and whether main has been promoted; operator performs test acceptance. If main is not promoted, clearly label the commands conditional. Never represent unrun tests as passed.

**Discord — two commands, run separately:**

```text
!GITPULL
```

```text
!runSCommand orderflow-restart
```

The existing Git helper fetches and fast-forwards main, refusing tracked local changes and divergence. The restart helper checks Gateway/BOT, starts Gateway only if needed, stops/starts BOT, reports final status and recent logs. It is not a broker order reconciliation or full acceptance test.

**SSH — one copy-paste block, update then restart/status/logs:**

```bash
cd /root/trading/ASJR &&
git pull --ff-only origin main &&
{
    bash ASJR_OrderFlow_v1/bot.sh off &&
    bash ASJR_OrderFlow_v1/bot.sh start
    rc=$?
    bash ASJR_OrderFlow_v1/bot.sh status
    bash ASJR_OrderFlow_v1/bot.sh logs
    test "$rc" -eq 0
}
```

For Discord, run the second command only after the first succeeds and confirms the intended update. SSH uses && so a failed pull prevents the restart. Confirm the intended main version before running either workflow. Operator must ensure PAPER account is flat, zero working/uncertain orders, no active draft or concurrent release, safe maintenance-free window, and no intentional recovery hold. Stop on refusal or error; no automatic retry, forced reset, stash, marker bypass or order cancellation. Refresh browser to verify version. Routine PAPER test release only; production acceptance, live execution, shared importer cutover, recovery and activation remain distinct reviewed procedures with their existing safeguards. The two-command preference does not authorize changing broker/activation markers or promoting unreviewed code automatically. Existing guarded scripts remain available for non-routine releases.

Current application candidate V2.0.29 at `9d27153cb312ff7f447b81dd2d6b0ba0b6c765fd`; tests and main promotion pending at this documentation update. Documentation-only change; no runtime code or application version increment.


NOT approved to execute. No activation markers or approval files created.

1. Finish offline CI on exact final commit, all unresolved coverage/repair gates and V2 parity. Capture V1 baseline while running. Verify actual IBKR paper positions flat, no working orders, unresolved journal zero. Verify storage backup, checkpoints, resource and maintenance state. No empty disconnected table as proof.
2. With explicit approval and a controlled window, stop existing BOT and legacy history/manual/probe clients using existing safe procedures. Hold existing watchdog. Confirm old clients 182/184, legacy 183, and relevant processes stopped; no forced kill. Wait at least 600 seconds after last legacy historical request. Record previous commit and private marker states.
3. Only after reviewed promotion, create private enable_shared_import_v2 and approved READ_ONLY manifest with exact commit, timestamps and REQUIRED evidence in startup.py. Manifest is not generated by code or a substitute for evidence. Existing BOT entrypoint selects one owner, same DB/port, no paper execution. No second service. Existing watchdog remains diagnostic/alert-only during pilot. Verify lock, same owner and both UI routes. No automatic fallback or restart.
4. Compare real feed, historical coverage, queue and commit latency, CPU/RAM, actual browser, 60-minute soak, health and Discord. Any failure: stop pilot safely, preserve all markers/evidence and raw ticks. Do not clear unclean/port holds. No order tests until separate explicit approval and reviewed paper enable design.
5. Rollback only after positive broker reconciliation, clean drain and verified stop, coverage reviewed, no safety holds. Preserve backup/raw data and archive approval privately; remove shared enable and approval only after reviewed rollback authorization. Wait 600 seconds after last candidate history activity before legacy imports. Start existing V1 with same runtime; verify data and execution state. If hold exists, rollback is blocked until reviewed reconciliation. No reset, migration, gateway or network change.

Remaining: no production-tested cutover/rollback; unresolved B2b repair application, legacy probe fencing and live gates remain mandatory. All times UK in reports; manifest uses epoch seconds.

G3: shared_import_coverage_hold.json is an additional safety hold. Capture may continue but charts and health are unverified. Never clear automatically or rollback around it; review affected stream/minute intervals. BOT retains watchdog_hold during read-only pilot. No cutover performed.

G4: coverage hold also fences legacy/manual downloads, candidate manual seed, demo fixture and read-only preflight. Legacy downloader checks before each page but an in-flight request can still finish; require verified stop of all legacy owners and 600s historical handoff before pilot. G3 offline CI passed; G4 CI pending. No cutover authorization.

G5: a private reviewed scope can request missing historical evidence through the existing candidate scheduler only while running; exact coverage-hold SHA, closed bounded interval and contract required. Projection requires matching official OHLCV. It cannot authorize startup, clear holds or replace published data. Never fabricate a scope or run a competing downloader. CI pending.

G6: stopped-owner read-only projection command `python -m ASJR_SharedData.recovery_report --runtime <private-runtime> --project KEY DAY MINUTE BIN BIG` returns proposed record only. Explicit operator-reviewed manifest `shared_import_reviewed_repairs.json` format 1, reviewed true, entries from proposed records; exact hold and scope bytes privately archived as `shared_import_reviewed_hold_<sha256>.json` and `shared_import_reviewed_scope_<sha256>.json`, mode 0600. Do not construct any approval or clear a hold from tool output alone. Verify stopped ownership, backup, coverage scope including all affected streams, then independently authorize archival/reconciliation and new read-only startup. Candidate verifies evidence before broker start and reconstructs affected minutes instead of summing. No raw mutation; legacy rollback must review and archive repair manifest separately. CI pending, not approved to execute.

G7: `python -m ASJR_SharedData.recovery_mode --runtime <existing-private-live-runtime>` is a future explicitly approved stopped-owner recovery-only command, NOT authorized now. Private `shared_import_recovery_approval.json` must bind exact commit, scope and hold SHA256, exact conIds/footprint settings, fresh approval and positive stopped-state evidence. Keep watchdog held, no paper execution, no competing owner. It uses existing history client 184, pacing and checkpoints, never clears holds or orders. If missing evidence/budget/guard, stop and review; no blind retries. Archive the recovery approval only after verified disconnect and reviewed reconciliation. Wait 600s before any subsequent owner. No automatic approval files or production action; CI pending.

G8: coverage hold now retains bounded distinct incident evidence and last accepted per-stream timestamps (not committed proof). Any new distinct event invalidates earlier scope hashes. Corrupt evidence is retained and fails closed; overflow requires explicit review. Inspect history-processing and wake-lag metrics during controlled VPS validation. Intentional subscription boundaries and unsupported routes still require coverage review; no automatic certification or hold clearance. No cutover authorization.

## RC1 — manual acceptance preparation (8 December 2026 UK)
Exact code candidate 9cab4ca5327a819880c12998853fc521cb2fbb17, CI [48059105838](https://github.com/raghunathbhandari/ASJR/actions/runs/48059105838) completed success: 67 V2 +110 V1 +5 engine +142 shared =324 Python tests, JS and real Chromium fixture passed. Synthetic captured aggregate median 35.183ms vs 4.736ms; 98.06% incremental wire reduction; 8,000-record replay exact five frames, persistence p95 57.24ms, callback p95 0.0132ms and contention persistence p95 25.51ms. Not actual VPS measurements. Production main remains 7e71f4e; no deploy, restart, markers, orders or data changes. Operator intends manual testing. First gather current health and positive flat/no working orders/zero unresolved evidence; baseline before promotion; read-only V2 with legacy importer first, shared importer read-only cutover separately after explicit approval and verified stopped owners/backup/600s handoff. Shared read-only pilot disables existing visual execution owner, so a separate reviewed paper enable design is still needed. See [manual acceptance checklist](../ASJR_OrderFlow_v2/docs/17_MANUAL_ACCEPTANCE.md) from SharedData, or docs/17 from V2. This is a documentation-only follow-up; exact code candidate above remains the verified build. Recheck exact promoted commit CI before promotion. No automatic hold clearance or production authorization.

## V2.0.42 — guarded first SharedData pilot (9 December 2026 UK)
Operator returned actual V2.0.41 online readiness: verified DU PAPER, positions=0, working orders=0, unresolved=0, MES/COHR requested, MNQ disabled, AMD saved disabled. Chart API UNKNOWN was resolved by actual /api/state request; ONLINE CHECKS PASS. Prior V2.0.41 CI #64 succeeded. These checks do not prove stopped-owner state, backup, coverage, watchdog/firewall review, or historical cooldown.
Added `python -m ASJR_SharedData.activate_secondary_pilot --ci-commit <reviewed-successful-code-SHA>`: interactive first READ_ONLY pilot only, intended specifically for the verified existing roster. Revalidates code (exact CI code, only listed documentation differences permitted), existing runtime markers and fresh online health/reconciliation; explicitly requests operator review/approval of CI, coverage, no other operators/history jobs, private Gateway/firewall and watchdog wiring. Stops via existing BOT lifecycle, retains watchdog hold, verifies no known competing tmux/service or local Gateway clients, holds existing owner and history leases, makes private stopped-runtime backup and checks SQLite copies, enforces 600-second legacy history handoff, uses existing paced read-only history client 184 to qualify AMD against actual IBKR contract details (not a hard-coded conId), initializes registry with MES/COHR enabled, MNQ and AMD disabled, archives original PAPER marker privately, serializes the actual verified/explicitly attested evidence into a fresh private READ_ONLY approval, checks existing startup.select and starts the same BOT. No second importer, no order submission or LIVE, no automatic rollback or hold clearance. Any failure preserves evidence and may leave BOT stopped; inspect rather than retry blindly. Existing safety gates not waived. The helper does not independently retrieve GitHub CI status: exact passing commit must be verified by operator/release reviewer; approval required. Historical pacing ledger may defer further requests after AMD qualification. Pilot must be accepted against real feed, coverage, resources, watchdog/Discord and soak before separate PAPER re-enable. UI Add available only after confirmed shared service; execution disabled during READ_ONLY. The pilot is not a routine paper release or durable restart mechanism. V2.0.42 offline regression requested at daedd2fbf159455d1a79b48fb5aff7be4ed6e46c; result pending. No actual activation or VPS backup performed by AI.

V2.0.42 final candidate refinement: chart health probe confirms HTTP success without decoding potentially large footprint snapshot, fixture isolates it. Superseding exact CI code SHA e11e10cccc4a906f4d0e47c7b5609d3699b6f9e9; prior gate superseded, new result pending. Use only this code SHA if its GitHub regression succeeds. No VPS change.
