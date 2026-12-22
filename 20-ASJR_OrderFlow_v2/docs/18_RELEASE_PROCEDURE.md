# Standard ASJR OrderFlow V2 update and release procedure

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


Effective 8 December 2026 UK. Operator instruction: keep the VPS commands and workflow consistent across all application releases; only substitute the full verified application commit SHA and version. Do not combine GitHub promotion with the VPS apply command. This runbook supersedes inconsistent earlier command examples, not the safety requirements.

## 1. Development and GitHub release preparation (AI)
- Increment RELEASE_VERSION and corresponding UI/asset version for every application change; documentation-only updates do not increment it. Commit to develop/orderflow-v2, update manual acceptance, feature parity (when relevant) and both session handovers.
- Verify successful CI on exact application SHA, scope, and fast-forward ancestry from current main and reported deployed HEAD. Never promote a later docs-only commit in place of the tested application SHA without its own verification.
- Do not promote until operator confirms fresh precheck, connected IBKR PAPER account flat, zero working orders and unresolved requests, verified private backup/checkpoint, reviewed baseline, firewall and safe maintenance-free window, and explicitly approves promotion.
- AI may then fast-forward main to exact approved SHA using GitHub with expected old head, no force. If unavailable, report the blocker; any manual promotion is a separate action, never embedded in VPS apply. Confirm origin/main equals approved SHA before providing an unconditional apply instruction.

## 2. VPS update/precheck (SSH; no deployment)
Use this same command for every candidate, replacing APPROVED_SHA with its full 40-character SHA:

```bash
cd /root/trading/ASJR &&
git fetch origin develop/orderflow-v2 &&
git show APPROVED_SHA:ASJR_OrderFlow_v2/release_preview.sh > /tmp/asjr-release-preview.sh &&
bash /tmp/asjr-release-preview.sh --check
```

Share result if blocked; do not restart, delete, force, stash or clear holds. Review the evidence in step 1. A PASS is not proof of flatness. Refresh the temporary script for each candidate even if an earlier version exists.

## 3. VPS release (SSH; only AFTER GitHub main promotion)
Always provide exactly this short command structure; only SHA changes:

```bash
cd /root/trading/ASJR &&
bash /tmp/asjr-release-preview.sh --apply \
APPROVED_SHA
```

Confirm the interactive APPLY prompt only if all prerequisites remain true. Existing script fetches main, verifies exact SHA, guards source/markers/health and fast-forward, restarts BOT only, and checks running build. Do not add git push, git pull, checkout, Gateway restart, second collector, or shared/paper activation to the apply snippet. If main is not promoted, apply will block; label it conditional, not ready.

## 4. Verify and accept
```bash
curl -fsS http://127.0.0.1:8765/api/v2/version
```
Ctrl+F5; verify exact V2 version, SHA, health and requested manual features. Record PASS/FAIL/BLOCKED; complete the remaining acceptance and performance gates in docs/17. No automatic retry or rollback; follow reviewed rollback process. Shared importer cutover and paper execution have separate approvals.

## Current candidate
V2.0.9, application SHA 0bc5bcb2fbcb01981e201ebd5a51b16bf741b45d, CI 48121796559 SUCCESS. At this documentation update main remains V2.0.8 ef5975a49c7202d426492b23af0141cf8ef23850. V2.0.9 promotion and actual deployment not confirmed. No code or importer change in this runbook.

## Fast UI test release — operator decision, 8 December 2026 UK
For UI-only changes use the dedicated `ASJR_OrderFlow_v2/release_ui.sh` route. No broker/health/backfill/backup/baseline prompt or BOT/Gateway restart for UI-only releases; no runtime marker modification. Git ancestry, exact approved main SHA, allowed path scope, clean app source and disabled V2 paper execution are the only protective guards. V2 static HTML/JS/CSS are read directly from disk by existing server.py/preview.py; browser Ctrl+F5 loads new UI. Close/finish any unsent drafts before refresh. /api/v2/version is the startup backend identity and may retain the previous version; UI header is the frontend identity. If deployed HEAD has backend changes relative to candidate, use original guarded backend procedure, never bypass. Separate shared-import/paper gates unchanged. For this UI test, V2.0.9 exact candidate 0bc5bcb2fbcb01981e201ebd5a51b16bf741b45d passed CI 48121796559; V2.0.8 main-to-candidate diff is UI/docs/browser-test/version only. Release tooling/docs only, no new application version. No VPS execution tested here.

### Standard fast UI update/release command (replaces steps 1–3 for UI-only changes)
AI verifies the diff is UI-only and promotes that SHA to main on the operator's UI-release request. CI is paused until the operator explicitly requests validation. SSH uses one command; no separate --check or APPLY confirmation:

```bash
cd /root/trading/ASJR &&
git fetch origin develop/orderflow-v2 &&
git show origin/develop/orderflow-v2:ASJR_OrderFlow_v2/release_ui.sh > /tmp/asjr-release-ui.sh &&
bash /tmp/asjr-release-ui.sh APPROVED_SHA
```

Only substitute the full approved SHA each time. Ctrl+F5; verify frontend header and feedback. The original guarded apply remains for backend/importer/execution changes. The new script itself is deployment tooling, not an application version.

## V2.0.10 — OK / Cancel and explicit execution-block feedback (8 December 2026 UK)
Operator screenshot shows V2 paper connected but execution disabled by server and Test OK. Confirmed existing frontend previously discarded a validated draft without sending when unarmed; server capability requires private enable_mckv2_paper_execution marker and existing enabled visual paper owner, non-demo and no shared read-only mode. Rename confirmation button permanently to OK. On valid draft when execution unavailable, retain all prices and show explicit no-order-sent reason (server disabled, arm missing, stale or unavailable account); never silently treat OK as a successful trade. If armed and canOpen, existing confirmed V2 paper route delegates unchanged to V1 execution owner; no automatic retry, no guard bypass. Cancel remains local. Browser regression asserts OK label, retained draft and zero order calls when capability false. No broker/backend/importer change or activation. Actual paper acceptance and separately authorized marker activation remain pending. CI pending; fast UI-only release after successful exact CI.

## V2.0.11 — fast UI iteration and close-price label hit targets (8 December 2026 UK)
Operator explicitly requests finishing UI/basic feature flow first; defer data and full runtime acceptance. CI for V2.0.10 (48125731930) failed in browser fixture when dragging SL, which did not enter drag state; Python and preceding JS suites passed. Likely overlapping label/line hit areas. V2.0.11 removes transform-created per-line stacking contexts, makes label buttons layer above line hit strips and staggers close-price labels into separate lanes. Browser regression now checks that the target label is actually hit; test not yet verified. Retains V2.0.10 OK/Cancel and explicit blocked-order feedback. No backend/importer or execution enable change. UI-only test releases are operator-authorized without waiting for CI; CI remains advisory and any failure must be reported and fixed, not represented as PASS. AI promotes exact scope-checked UI candidate to main before supplying the usual one-command UI update. No health/backfill/prompt/restart; basic non-destructive Git/scope and disabled V2 paper-execution guards remain. Full backend/shared importer/paper acceptance separate. No live or paper orders sent by AI.

## UI development phase — CI paused (operator instruction, 8 December 2026 UK)
Automatic ASJR OrderFlow V2 CI push triggers removed. Retain existing test files and manual workflow_dispatch definition for later; do not trigger CI, run acceptance gates or require CI success for UI review until operator explicitly requests validation. Supersedes earlier advisory-CI and CI-required UI release instructions. Continue one-command fast UI releases: AI scope-checks and promotes exact UI candidate, operator runs existing release_ui.sh and Ctrl+F5. No version increment for this tooling/docs-only change. The exact V2 workflow file is allowed in fast UI Git scope so its trigger configuration cannot block future UI-only releases; no other workflow or backend path exception. Keep non-destructive Git scope checks and execution safeguards unchanged. Existing main remains V2.0.11 760f5e82c58668b6293cecd69614a1d4c5694251; merge the tooling with next UI candidate. No VPS action needed. Any previously queued run is not cancelled by this edit. Re-enable/trigger validation only on operator request before backend, data or paper acceptance.

## V2.0.12 — simple PAPER test workflow and response activity (8 Dec 2026 UK)
Operator requests UI/basic PAPER workflow and logging all cases before live/data validation. OK is the explicit open-order confirmation; no extra arm checkbox or open confirmation popup. Immediately lock OK/Cancel and draft editing while sending. Show UK-time order attempt, request ID, bracket prices, HTTP outcome and round-trip milliseconds below ticket; sound on response, distinct acknowledgement vs uncertain/pending. Local blockers logged as no order sent; acknowledged is not filled. Existing V1 execution owner, server PAPER-only checks, contract, MES 1, journal/reconciliation and no-resend protections unchanged. V2 PAPER capability still requires explicit operator enable marker; UI updates no longer require marker absent (static scope only; finish in-flight actions before refresh). CI paused; browser/manual verification deferred, existing fixtures require update for removed arm. No actual broker order submitted by AI. Operator may enable PAPER capability separately when confirmed connected to paper, using the existing private marker, and verify endpoint. No live activation. 
