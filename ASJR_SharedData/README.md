# ASJR Shared API Data Import — V2

**Status:** isolated development candidate, not deployed, not wired into either workspace. Operator direction 8 Dec 2026: keep existing V1 import logic running as-is; only after candidate readiness and explicit cutover approval stop old import ownership and activate this shared V2 process. Never run both against production data or broker client IDs simultaneously.

## Architecture
- Existing live client 182 and serial historical client 184 remain the intended single owners; execution client 185 is independent and unchanged.
- Existing SQLite schema, runtime directories, coverage and checkpoints preserved. No new production database, process, gateway, dependency or network port.
- This package is an isolated copy of reviewed import/data modules from development baseline 20686c88648c9139aa73b30f150e196d1543f873; internal imports use package-relative imports. Existing V1 files remain unchanged in this commit. Intentional temporary duplication during development; remove old runtime ownership only at reviewed cutover.
- Existing ASGI lifespan still starts the old collector; no production activation entry point added here.

## Implementation phases
A. Isolated baseline + reuse V1 import fixtures against the candidate; no runtime activation.
B. Bounded live ingestion and batch persistence, one thread-owned SQLite writer; measure callback/commit lag, preserve event order and identical prints, explicit queue pressure/error state, drain and recover uncommitted windows. Do not share SQLite connection objects across threads. Design and test historical transaction coordination before switching writers.
C. Persistent historical API client, serial global scheduler, pacing and checkpoints; reuse safely within existing lease, no competing manual imports. Do not speed up beyond measured/verified applicable IBKR limits. Avoid unnecessary repeated schedule/build work; preserve coverage and request order.
D. IBKR-specific reconnect handling (1100/1101/1102/1300), bounded backoff, no automatic order activity.
E. Extend existing watchdog with import backlog, last receive/commit, oldest queued age, error and recovery evidence; never treat missing/stale data as complete.
F. Replay/burst/failure/rollover tests, exact V1 parity; offline and controlled VPS performance gates. Proposed targets callback p95 <5ms, persistence p95 <500ms, RAM <85%, no silent loss, no duplicate requests or imports; not measured guarantees.
G. Explicitly approved cutover: verify flat/reconciled paper state, healthy existing runtime, no maintenance, backup/checkpoint using existing procedures, stop old importer, confirm old clients/process stopped and history lease released, start only shared candidate in existing runtime, verify both V1 and V2 read same owner and live data. Preserve rollback to old importer without DB migration. Never start candidate in parallel on production. Exact activation/rollback command not available until integration phase.

## Testing
From repository root: `python -m ASJR_SharedData.validate_candidate` (offline fixture tests only). Existing V1/V2 regression is still run first. Candidate fixture aliases are confined to a separate test interpreter. Production files and behavior not changed. CI result required before Phase A can be marked passed.

## Verified preceding V2 baseline
CI run 48042282863: 174 Python cases, JS/Chromium passed. Synthetic captured-flow benchmark median 27.347ms full vs 3.911ms cached; incremental transport 98.06% smaller. These measure only synthetic aggregation/transport, not IBKR import throughput or VPS performance.

[Session handover](SESSION_HANDOVER.md)

## Mandatory completion protocol — every code change and task

Operator direction, 8 December 2026 UK: every implementation step, bug fix, optimization, test task and operational task must update the project documentation AND session handover before reporting the step complete. Record a failed or blocked task too; distinguish coded, tested, verified, deployed and runtime-observed status. No undocumented changes and no false PASS.

1. Before starting: read the latest handover and progress log, check branch HEAD and the preceding CI result; preserve completed decisions and identify the next unfinished task.
2. Implement the scoped change and regression tests. Record affected files, purpose, dependencies, decisions/assumptions, safety impact and rollback. Preserve V1 import implementation and existing production startup while the isolated shared V2 candidate is under development.
3. Run applicable tests; record exact commands, counts, outcome, CI run URL and tested commit. If CI is pending, say pending; follow up with actual evidence at the next step. Never label an unverified feature complete.
4. In the same implementation commit, update relevant README/architecture/data/UI/test/operations docs as appropriate, append progress entry and update the session handover with completed work, current status, blockers, remaining tasks in order and exact next action. Record final commit/run identifiers in a follow-up entry when known (a commit cannot contain its own SHA).
5. Before reporting completion, verify docs and handover are committed on the correct branch. Report code status, test evidence, commit/run, and remaining next step. Record any incomplete documentation or test blocker explicitly.
6. No partial production releases, new competing import owners, live broker orders, restart or deployment without explicit approval. Keep runtime secrets, raw private logs and data out of Git.

Minimum per-step record: UK date/time; task/phase; status; changed files; reason and constraints; tests/CI evidence; production impact; unresolved issues; remaining work; next action; rollback/recovery instructions where applicable. Documentation-only and test-only tasks follow the same rule.
