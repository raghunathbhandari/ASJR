# ASJR Shared API Data Import V2 — Session handover

**Last updated:** 8 December 2026, 10:54 UK.  
**Development branch:** develop/orderflow-v2  
**Last implementation commit:** b33630803e1f9fc46704428da6e4d1316673e660  
**Production main:** 7e71f4ef7411039d54d81e42d96465dde498b367 (unchanged at last verification).  
**Current phase:** A — isolated baseline; verification status below.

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
| B | Bounded queue, one thread-owned batch SQLite writer, atomic persistence coordination, ordering, crash and backpressure handling, callback/commit measurements | Pending |
| C | Persistent historical connection with exclusive lease, serial centralized pacing, efficient scheduler/checkpoints | Pending |
| D | IBKR error-specific reconnection, maintenance, backoff and data freshness checks | Pending |
| E | Existing watchdog integration, backlog/commit age, failure/recovery alerts | Pending |
| F | Replay/burst/recovery, exact data parity, full regression and resource benchmarking; actual VPS verification only with approval | Pending |
| G | Controlled exclusive cutover, both workspaces read same owner, rollback rehearsal, paper pilot and explicit release | Pending |

## Exact next action
First check CI run 48044291375 and logs; fix failures without modifying old V1 importer. Only after baseline passes, design and implement Phase B in ASJR_SharedData. Inspect all writers and checkpoint boundaries (collector raw, gapfill, tickbackfill, referencefill, futuresfeed, december_ohlcv); do not pass one SQLite connection across threads or split an atomic checkpoint transaction. Keep pending queue bounded; record overflow/failure, no silent drop or blind retry. Build fixture tests for FIFO, same-second identical prints, transaction rollback, writer error, shutdown drain and recovery. Update README, development progress and this handover in each task commit.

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

