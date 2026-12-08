# Standard ASJR OrderFlow V2 update and release procedure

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
