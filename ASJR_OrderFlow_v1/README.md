# ASJR OrderFlow v1 — MONK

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


Private US stock and CME micro-futures order-flow research dashboard with separate manual PAPER execution pilot. Live IBKR trades and BidAsk ticks, historical recovery, candle/price footprints, actual-print bubbles, volume and delta profiles, and anchored reference levels. No LIVE execution or automatic strategy orders.

**Current baseline:** 2026-12-06 20:43 UK, code commit `4db4d825`. Independent paid data username shared with existing paper login; operator confirmed historical tick access with primary Mobile connected and existing MES backfill progressing without restart. Live-session coexistence and complete history remain to verify. See [current AI session handoff](docs/08_AI_SESSION_HANDOFF.md).

## Documentation
- [01 Architecture](docs/01_ARCHITECTURE.md)
- [02 Data collection and retention](docs/02_DATA.md)
- [03 Engine, delta and reference levels](docs/03_ENGINE.md)
- [04 UI and version links](docs/04_UI.md)
- [05 VPS commands and troubleshooting](docs/05_VPS_BOT.md)
- [06 Tests and acceptance status](docs/06_TEST_PLAN.md)
- [07 Learning journal and ASJR VP research](docs/07_LEARNING.md)
- [08 AI session handoff](docs/08_AI_SESSION_HANDOFF.md)
- [09 Source and script inventory](docs/09_CODE_MAP.md)

## Quick start (existing installation)
```bash
cd /root/trading/ASJR
git status -sb
git fetch origin
git merge --ff-only --no-overwrite-ignore origin/main
cd ASJR_OrderFlow_v1
P=/root/trading/venv_new/bin/python
$P -m unittest discover -s . -p 'test_*.py' -v
$P -m unittest discover -s tests -v
bash gateway.sh status
bash bot.sh status
```
After successful tests, restart only OrderFlow when Python code changed: `bash bot.sh off && bash bot.sh start`. For static UI changes, hard refresh (Ctrl+F5) after pull. Documentation-only changes do not need any restart.

Private browser: SSH tunnel `ssh -N -o ExitOnForwardFailure=yes -L 8765:127.0.0.1:8765 YOUR_VPS_SSH_ALIAS`; then http://localhost:8765/static/v1.2.html or http://localhost:8765/static/futures.html. Other versions in UI guide. Live 8765, isolated demo 8766, legacy historical preview 8767 (normally off).

## Current rules
- Five saved symbols, at most two fully subscribed at once. Manage watchlist supports add, enable/disable and Futures checkbox (MES/MNQ). Disabled symbols never start new subscriptions/backfill; stored history retained.
- Stocks: standard SMART and true OVERNIGHT history; prior trading day from IBKR schedule. Futures: dated CME contracts; contract-specific history. Do not mix expiries.
- Swing VP reference levels use minute OHLCV range allocation (100 rows, 70% value area), not observed tick volume. Side profiles and individual bubbles use available ticks only. Both data coverage and inference limitations matter.
- PDH/PDL fixed for today's futures trading date; RTH H/L separate gold lines from latest completed 09:30–16:00 ET window. Stock calculations unchanged.
- Private raw data/logs remain on VPS outside Git. No raw data or prices in Discord operational summaries. No data deletion or retention automation implemented.

See handoff for known gaps and next actions. Never infer full data coverage from chart continuity.

Mobile: Tailscale Serve private HTTPS may proxy to live loopback 8765. Configure one exact hostname in the private runtime file `mobile_https_host`; see VPS guide. SSH access stays supported. Never enable Funnel/public access.

## Visual Trading V1 (separate paper pilot)
[Specification and acceptance checklist](docs/10_VISUAL_TRADING_V1.md). Existing charts remain read-only; separate Charts menu link /static/visual-v1.html enables manual MES paper requests via dedicated client 185. No live execution. Requires paper Gateway API write permission and acceptance testing.

## Start a new AI session
Read [08_AI_SESSION_HANDOFF.md](docs/08_AI_SESSION_HANDOFF.md) latest checkpoint first, then [05_VPS_BOT.md](docs/05_VPS_BOT.md), [02_DATA.md](docs/02_DATA.md), [06_TEST_PLAN.md](docs/06_TEST_PLAN.md), and [11_NEXT_PHASE_REQUIREMENTS.md](docs/11_NEXT_PHASE_REQUIREMENTS.md). Inspect current main before editing. Every SSH block must establish the exact absolute working directory. Preserve paper-only execution and unresolved-request safeguards; no restart for docs-only changes.
