# 05 — VPS operations (current runbook)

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


## Mandatory SSH command-path rule — 6 Dec 2026, 15:36 UK
Operator explicitly requires every copy/paste shell command block to establish its own working directory; never assume the previous SSH command or block left the shell in the right folder. Git root: `/root/trading/ASJR`. OrderFlow script/test directory: `/root/trading/ASJR/ASJR_OrderFlow_v1`. The parent ASJR directory does not contain this OrderFlow bot.sh. Prepend `cd /root/trading/ASJR/ASJR_OrderFlow_v1 &&` before every standalone OrderFlow bot.sh, gateway.sh, watchdog.sh, relative Python test or other project-local command block. Use the absolute repo directory before Git update commands. Chain with && so failure stops execution. Bash/SSH is the default unless operator requests Discord.

Safe Git update (no reset, force, clean or stash):
```bash
cd /root/trading/ASJR &&
git fetch origin &&
git merge --ff-only --no-overwrite-ignore origin/main
```

After an approved backend deployment, passed tests and verification of outstanding broker orders:
```bash
cd /root/trading/ASJR/ASJR_OrderFlow_v1 &&
bash bot.sh off &&
bash bot.sh start &&
bash bot.sh status
```

For status only:
```bash
cd /root/trading/ASJR/ASJR_OrderFlow_v1 &&
bash bot.sh healthcheck
```

For recovery:
```bash
cd /root/trading/ASJR/ASJR_OrderFlow_v1 &&
bash bot.sh resolve
```

No BOT restart for documentation-only/static-only changes. No unnecessary Gateway restart. This rule supersedes older examples that omit cd. The operator observed a missing-script error from the parent ASJR directory; correct working directory is required in future sessions.


Existing AlmaLinux VPS, shared Python VENV /root/trading/venv_new/bin/python, repo /root/trading/ASJR. All times operator-facing UK. Keep Git safe: 21-Documentation/GIT_SAFETY_HANDOFF.md; no reset/stash broadly/force. Do not change other bots, shared packages or Gateway unless needed and authorized.

## Safe update
```bash
cd /root/trading/ASJR
git status -sb
git fetch origin
git merge --ff-only --no-overwrite-ignore origin/main
cd ASJR_OrderFlow_v1
P=/root/trading/venv_new/bin/python
$P -m unittest discover -s . -p 'test_*.py' -v
$P -m unittest discover -s tests -v
```
Stop on failed tests or merge conflicts; preserve local work. Python change: `bash bot.sh off && bash bot.sh start`. UI-only: Ctrl+F5 after sync. Docs-only: no restart.

## Lifecycle
Run only the intended action. Each command is safe to copy from any current directory (startup/migration/stop still require their existing operational prerequisites).
```bash
cd /root/trading/ASJR/ASJR_OrderFlow_v1 && bash gateway.sh status
cd /root/trading/ASJR/ASJR_OrderFlow_v1 && bash bot.sh status
cd /root/trading/ASJR/ASJR_OrderFlow_v1 && bash bot.sh logs
```
Only if Gateway is not running and startup is appropriate:
```bash
cd /root/trading/ASJR/ASJR_OrderFlow_v1 && bash gateway.sh start
```
Only if legacy OrderFlow is active and migration is approved:
```bash
cd /root/trading/ASJR/ASJR_OrderFlow_v1 && bash bot.sh migrate
```
Start or stop separately as needed:
```bash
cd /root/trading/ASJR/ASJR_OrderFlow_v1 && bash bot.sh start
```
```bash
cd /root/trading/ASJR/ASJR_OrderFlow_v1 && bash bot.sh off
```
bot.sh uses lock, detached tmux orderflow_bot, exact session targeting, graceful Ctrl+C. Refuses occupied 8765, missing port 4002, active legacy unit, probe or existing trading_bot. Does not stop existing trading bot automatically. Gateway script checks active service/process/display locks; starts tmux ibgateway with IBC paper mode in systemd-run scope ibgateway.slice and Xvfb :99. No broad pkill or competing instance. Port listening is not API handshake. Gateway launcher currently IBC version 1045; operator reported upgrade required before Dec 15 2026. Verify current supported release and migrate separately; do not edit config or credentials casually.

## Private access and logs
PC terminal: `ssh -N -o ExitOnForwardFailure=yes -L 8765:127.0.0.1:8765 YOUR_VPS_SSH_ALIAS`; browser http://localhost:8765. Tunnel remains while SSH process alive, BOT stays on VPS even if tunnel closes. Never expose 4002/8765/8766/8767 publicly.
```bash
tmux ls
ss -ltn | grep -E ':4002|:8765'
grep -E 'GAPFILL |TICKFILL |REFFILL |FUTFILL |FUTURES |WATCHLIST ' /root/trading/ASJR_OrderFlow_runtime/orderflow.log | tail -40
du -h /root/trading/ASJR_OrderFlow_runtime/live/ticks.sqlite*
```
Run local diagnostics privately; avoid sending raw ticks or logs to Discord/Git. health.py prints only connection/status/demo/has_trade. bot.sh logs filters operational patterns (not all backfill events).
Example state check on VPS (summary only):
```bash
curl -fsS 'http://127.0.0.1:8765/api/state?symbol=MES&minutes=5' | /root/trading/venv_new/bin/python -c 'import json,sys; s=json.load(sys.stdin); print({k:s.get(k) for k in ("status","contract","reference_status","reference_chart_bars","tick_backfilled_minutes","tick_pending_minutes")})'
```
Do not expose API response outside private environment.

## Troubleshooting
- 10189/10197 or historical 162 competing session/IP: check other live IBKR sessions first. On Dec 4 user logged out live mobile session and paper ticks began. VPS/tmux/SSH do not change outbound IP. Do not repeatedly restart Gateway or guess permissions.
- 10089/354/10167: inspect data entitlement, account/session and contract qualification; paper account not automatically live data.
- WAITING/STALE with trades can be quote freshness, quiet/closed market, or stale feed. Check age, session and quotes. RECEIVING requires both streams and freshness.
- Future attached to a different loop: fixed via uvicorn loop=asyncio + lifespan running event-loop binding; do not uninstall uvloop from shared VENV.
- No bubbles: check threshold/count, zoom in. 0 visible/24 means detection exists. Historical candles not same as recovered tick delta.
- MES not loading: Futures checkbox must be ticked. Check local contract symbol/expiry, market session/entitlement; not MES1! in API. No volume-based rollover yet.
- No PDH/PDL/RTH lines: verify history coverage and fit chart. RTH H/L require 390 official minutes; incomplete shortened sessions withheld.
- Re-enable resumes available missing recovery, not guaranteed every day missed while disabled.

## Discord
Preferred approved fixed operational commands via existing !runSCommand: gateway-status/gateway-start, orderflow-migrate/start/off/status/logs, orderflow-test/test-status; history-start/status/off previously added. Existing message bot must be running and reload admin module; integration not verified this evening. Do not invent remote bridge actions. Optional discord_adapter.py for !ofstart/!ofoff/!ofstatus/!oflogs is not wired by this folder; keep auth/allowlist. No arbitrary shell, prices or account data in messages.

## Setup only if missing
Requirements pinned ib_insync==0.9.86; FastAPI >=0.115,<1; Uvicorn >=0.30,<1. Existing shared VENV working; do not reinstall on normal pulls. Before dependency changes pip freeze/check, dry-run, review. Local pinned Lightweight Charts 5.0.8 asset web/vendor/lightweight-charts.standalone.production.js required, inspect provenance before downloading from official package (https://unpkg.com/lightweight-charts@5.0.8/dist/lightweight-charts.standalone.production.js). No vendor install on normal pull.

## Isolated tools
Demo: `$P server.py --demo --port 8766`, separate runtime demo/, synthetic only; stop Ctrl+C. Probe: stop trading/OrderFlow first, leave Gateway; `bash probe.sh start` / status, detached orderflow_probe, ID 182; checks both live streams, no raw prices. Legacy independent historical preview: `bash history.sh start|status|off` (choose one), port 8767, ID 183, normally OFF; separate history/cohr.sqlite and fixed cutoff, not merged into live. Do not run concurrent legacy downloader during normal recovery. No auto restart after host reboot.

Environment: run_tmux.sh sets host/port/client/limit/runtime/TZ. OF_GAPFILL=0 disables lazy recovery, OF_TICK_BACKFILL=0 disables tick recovery; OF_BACKFILL_CLIENT_ID default 184; OF_BIN_CENTS 10, OF_BIG_SHARES 500; OF_MES_BIG_CONTRACTS 20, OF_MNQ_BIG_CONTRACTS 10. Changes require controlled process restart and review.

## Mobile private HTTPS (Tailscale)
Operator installed Tailscale on AlmaLinux and iOS on Dec 4; both devices joined the same tailnet. Serve configured with `tailscale serve --bg 8765`, status reported tailnet-only proxy to 127.0.0.1:8765. Initial mobile browser reached app but returned Invalid host header (old loopback-only allowlist).
Configure the exact hostname displayed by `tailscale serve status` (without https:// or slash) in private runtime, never commit private URL:
```bash
umask 077
printf '%s\n' 'YOUR-EXACT-DEVICE.YOUR-TAILNET.ts.net' > /root/trading/ASJR_OrderFlow_runtime/mobile_https_host
/root/trading/venv_new/bin/python -m unittest test_mobile_access -v
bash bot.sh off && bash bot.sh start
```
The live app loads the file on startup, allows only that hostname in addition to localhost/127.0.0.1, and requires matching HTTPS Origin for POST select/watchlist. Demo ignores file. No wildcard, no trust in arbitrary forwarded headers, no new listening interface. Validate on iPhone (Tailscale connected, Exit Node None), open HTTPS URL + /static/v1.2.html, test read and selection/watchlist, Wi-Fi and cellular. Restrict tailnet permissions to authorized devices/users; no Funnel, no public firewall opening. Remove file and restart BOT to revoke app hostname; `tailscale serve --https=443 off` disables proxy. Tailscale service starts at boot; app still requires normal BOT lifecycle. Mobile browser acceptance pending.

## Dec 5 — Verified VPS deployment (12:55 GMT)
- Correct repository root: /root/trading/ASJR; project: /root/trading/ASJR/ASJR_OrderFlow_v1. Running Git from ~ or /root/ASJR fails; do not clone again.
- Operator safely fast-forwarded fa0561521 to 4e781c265; local main and origin/main matched. Unrelated modified research files and untracked runtime/data files were preserved. Never clean/reset/stash them broadly.
- Because this pull included visual_trading.py changes, a BOT restart was required even though the final commit alone was static UI only. Operator ran /root/trading/venv_new/bin/python -m unittest test_visual_trading test_mobile_access -v: all 12 passed (0.025s). Then bash bot.sh off && bash bot.sh start; status: TMUX RUNNING, connection=CONNECTED, status=SUBSCRIBING, demo=False, has_trade=False. Gateway not restarted. Saturday snapshot is not proof of live tick flow or execution-client handshake.
- Visual Trading V1: /static/visual-v1.html, separate from read-only /static/v1.2.html. Approved labels: TP: price | signed projected USD | ×; BUY/SELL LIMIT: quantity - price | Est. signed P&L | ×; SL: price | signed projected USD | ×; filled position: quantity - entry price | estimated unrealized P&L | × close. Positive green, negative red, neutral zero/unavailable. Pending status amber. TP/SL quantities not added to labels. MES multiplier $5/point/contract; fees/slippage excluded. Retain stale indication.
- Backend reconciliation and individual exit cancellation are deployed; unit tests are mocked, not broker acceptance. Check actual browser after Ctrl+F5 and reconcile existing paper orders/positions in IBKR before submitting another order. Never clear uncertain request journal or automatically retry. Cancel unintended resting paper bracket before reopening if appropriate; confirm broker status. No live execution or automatic trading.
- Next: browser verification, execution-client handshake and paper acceptance checklist in docs/10_VISUAL_TRADING_V1.md; full regression suite still not evidenced in this session. No further restart for documentation or static-only changes.

## Dec 5 — Operator command preference and current diagnostics (20:50 UK)
Default to Bash/SSH instructions. Only supply Discord commands when operator says they are using Discord. For backend changes after safe pull and tests:
```bash
cd /root/trading/ASJR/ASJR_OrderFlow_v1 &&
bash bot.sh off &&
bash bot.sh start &&
bash bot.sh status
```
For documentation-only pulls no restart; static-only updates need browser hard refresh. No Gateway restart unless independently necessary. Keep existing runtime and journal intact. Use the Backfill tab for tick-window starts/completions/retries, IBKR Activity for codes, BOT Health for streams and broker connection, Application Health for web/API/DB responsiveness. Repeated historical TimeoutError is not evidence of general outage. A listening port alone is not handshake; WAITING / STALE on a closed session is not proof of failure. Review actual per-day recovery counts; never claim full data just because candles display.

## Dec 5 — ASJR Health Check V1 (diagnose first, resolve second)
One read-only report shared by web Health Check (left menu and Activity Logs), SSH `bash bot.sh healthcheck`, and authorized Discord `!runSCommand orderflow-healthcheck`. Numbered PASS/WARN/FAIL/UNKNOWN/SKIP, first observed failure and recommended next action. Checks disk, RAM, CPU load, runtime, managed BOT/Gateway sessions, conflicting probe/BOT, Xvfb lock, port ownership/binding (4002/8765; optional 7497/8766/8767), Tailscale service, web API, collector task, existing readonly IBKR current-time response, SQLite read, watchlist, trade/quote freshness, historical worker and recent error events, paper connection, unresolved journal and latest chart request status. No additional broker client, no historical requests, no order operations, no service restart or database writes by diagnostic. Existing private access/Discord allowlist retained; web POST requires same origin. If web down, SSH/Discord still report host checks and explicitly mark inaccessible runtime unknown. Nominal market-hours check is not exchange-calendar confirmation; port/process evidence is not authentication; first failure is observed dependency, not guaranteed root cause. Bounded compact Discord output; no raw secrets, accounts or market prices. Diagnostics do not implement a repair button yet. Next stage: map specific verified failures to fixed safe actions, explicit confirmation and post-repair recheck; never kill unknown port owner, restart blindly, clear journal or resend orders. Backend and Discord module change require tests, BOT restart and separate discordbot.service reload; no Gateway restart. JS parsed, VPS tests pending.

## Dec 5 — Scheduled IBKR maintenance
Configured published North American paper-server reset schedule: Sun–Fri 00:15–01:45 ET; Sat 00:00–02:00 ET, timezone-aware UK display. Source https://www.interactivebrokers.com/en/software/systemStatus.php. This is a recurring schedule, not a live outage feed or confirmation that every failure is maintenance. Collector checks every 15s while waiting, avoids new connections/subscriptions during scheduled window, resumes normal reconnect afterwards. Historical worker defers new imports/pages, already in-flight requests may finish, existing ticks preserved. Maintenance transition logged in private log, BOT Health and IBKR Activity; Health Check shows scheduled window and skips affected broker probes. Real VPS/port conflict/journal warnings remain. Normal paper state polling is deferred and new order submissions blocked during maintenance (logged); no automatic order changes, protective orders remain untouched. Use broker directly for urgent existing position management. No Gateway restart or auto-upgrade. Tests added; deployment pending. Separate Resolve implementation remains pending.

## Dec 5 — Resolve & Recheck V1
Unified explicit `bash bot.sh resolve`, web Health Check → Resolve & Recheck (confirmation), authorized Discord `!runSCommand orderflow-resolve`. Host recovery lock and fresh before/after report. SSH/Discord may start missing Gateway/BOT only with verified absent ports, managed process prerequisites, no conflicting sessions, sufficient disk and no maintenance; web never starts/restarts host processes. Never kill or restart a running unknown/frozen process. R05 checks explicit firewalld zone port rules (not proof of exposure); R08/R11/R12/R19/R20 and unsafe storage/DB failures require operator action. Runtime uses existing collector reconnect/resubscription/checkpoint mechanisms, positive-evidence paper reconciliation under existing execution lock, fresh chart snapshot and SQLite read; no order submission/cancellation, journal clearing or retries that bypass pacing. Resource guard checks normalized 1m load (not actual CPU utilization), RAM and disk at 15s intervals, pauses historical imports at sustained >=85% normalized load for 5min, RAM >=85%, disk >=90%; resumes after 2min below lower thresholds. Existing in-flight request may finish. No automatic log deletion, cache purging, firewall changes, or OS upgrade. Recovery log private runtime/recovery.log and BOT Health for runtime actions. Fixed commands only. Scheduled maintenance takes precedence. 2172 upgrade verified in official IBKR error codes. Remaining independent 24/7 watchdog/boot recovery, log rotation and external monitoring not implemented in this release. Tests added; actual VPS/broker verification pending. Pull, test, restart BOT and discordbot.service; no Gateway restart.

## Dec 5 — Independent watchdog, boot recovery and Discord alerts
Opt-in `bash watchdog.sh start` installs/enables independent systemd oneshot timer (45s after boot, 30s after previous completion), no Gateway/BOT restart on install. Checks sanitized health, sends Discord on newly detected critical/action-required issues (transient API failures require two consecutive checks), deduplicates until confirmed passing, retries failed delivery at least 60s apart, logs to journal. Attempts only guarded missing service startup, maximum 3 attempts per service with 5-minute cooldown, no forced restarts or order calls; manual stop marker survives reboot and `bash bot.sh start` clears it on successful start. Maintenance inhibits broker startup/probes. `bash watchdog.sh configure-alert` reads Discord channel webhook privately with hidden terminal input, stores mode 600 outside Git and sends test; `bash watchdog.sh test-alert` repeats. No webhook supplied or configured by Git. `bash watchdog.sh status`, `off`, `reset-budget`. Discord admin fixed commands watchdog-status/watchdog-test-alert. Optional `bash watchdog.sh configure-heartbeat` takes private Healthchecks-compatible ping URL; external provider must separately be configured for missed-ping Discord alerts, because VPS-local watchdog cannot alert during full VPS/network outage. No public ports, credentials, raw logs or broker order data sent. Unit tests added, actual systemd/Discord delivery and reboot verification pending. Deploy maintenance/recovery changes before enabling. No Gateway restart.

## Dec 5 — Stepwise incident reporting and private Git publishing
GitHub repository metadata verified: raghunathbhandari/ASJR is PUBLIC, so no operational report or raw logs are pushed there (branches are not private). Every watchdog cycle stages a local mode-600 incident_report.json with numbered check/status, allowlisted evidence, maintenance/manual-stop flags, critical issue names and bounded 50 transition history, independent of Discord. `bash watchdog.sh report` displays it. Separate opt-in reporter timer checks every 60s and publishes status changes plus hourly checkpoints to fixed ASJR_OrderFlow/health/latest.json in a dedicated authenticated PRIVATE repository; verify visibility before each write, refuse the main ASJR repo, use GitHub CLI with existing authorized access, no worktree, no force, no raw logs or credentials. Configure only after creating/selecting private repository and authorizing gh on VPS: `bash watchdog.sh configure-git-report`, `bash watchdog.sh publish-report`, `bash watchdog.sh off-git-report`. Alerts remain independent and no upload is attempted until configured. No new repo created, no report pushed in this session. AI can inspect the private report once GitHub access is connected; automatic AI analysis is not implemented. Tests added, VPS execution pending. Docs and watchdog only; no BOT/Gateway restart required for this update.

## Dec 6 — Five-minute private health reporting
Existing publisher checks every minute; now publishes status transitions plus one fresh snapshot per five-minute bucket (refuses stale watchdog data). Adds bounded observed five-minute historical API counts/latency/error codes from the local sanitized activity endpoint and current MES scheduled job completion by date/stream, not raw ticks or prices. Counts are not guaranteed exhaustive and scheduled windows are not full historical coverage. No BOT/Gateway restart required for this reporter-only change. If configured/enabled, pull code and verify via watchdog status; otherwise create/select a dedicated private repository, connect it to AI and configure GitHub CLI access on VPS, then run bash watchdog.sh configure-git-report. Never use public ASJR. Discord error/recovery alerts unchanged. Tests added; actual VPS publishing not verified.

## Dec 6 — Current operational handover
Latest supplied Dec 5 Health Check had zero FAIL; not a fresh probe. Health Check, Resolve and Discord Health Check command verified in operator output. Verify current MES historical coverage, port 4002 restricted to trusted access, Gateway upgrade, outstanding journal reconciliation, automatic Discord delivery, external heartbeat and private-only five-minute health reports. Never publish operational evidence to public ASJR. Latest UI revisions static-only; docs-only commit needs no restart. Use Bash by default, safe fetch/fast-forward, no reset or force. No direct VPS execution performed here.

## Dec 6 — 20:43 operational checkpoint and subscription migration
- Account arrangement changed in IBKR Client Portal by the operator: primary live username for Mobile/Web direct trading; secondary live API username now owns the paid market data; existing paper username shares the secondary live user's real-time market data. Access change approved sufficiently for secondary Client Portal login. Primary paid subscriptions cancelled by operator. Keep actual usernames, passwords, account identifiers, private endpoint and raw logs out of public Git. Keep existing paper login credentials in private `/root/ibc/config.ini`, Gateway mode paper, API 4002. No INI edit or Gateway/BOT restart was required for this migration. No live execution enabled.
- Four non-professional L1 products selected: CME Real-Time $1.55/month; NYSE Network A, NYSE Network B and NASDAQ Network C each $1.50/month; total quoted $6.05/month before taxes, free US Mutual Funds retained. Actual invoice/overlap after mid-month cancellation not verified. No L2 needed for current trades/BidAsk, footprints, inferred delta, volume profile, or L1 ladder.
- Controlled tests (operator-supplied, UK): before mobile login, independent read-only client 199 through existing Gateway returned COHR historical TRADES 100 and BID_ASK 112 from a prior completed RTH session. With old sharing and primary Mobile logged in, TRADES failed with code 10187 and explicit different-IP message while API handshake remained connected. This is competing market-data access, not a port failure or proof of missing subscription. The BID_ASK result during the failing test was not provided. Primary Web login alone did not disconnect API in the observed test; its effect on data entitlement was not isolated.
- After selecting secondary username as paper data-sharing source and cancelling primary paid subscriptions, repeated COHR TRADES 100/BID_ASK 112 successfully with primary Mobile still logged in. Existing workers continued, no manual restart. A nonempty historical tick response is evidence of entitlement for that instrument/request, not proof of live stream access or all subscriptions. reqMarketDataType(1) requests live mode; it does not by itself establish live entitlement or control historical tick delivery.
- Operator supplied consecutive successful MES historical BID_ASK pages, advancing cursors at approximately 25-second intervals; 25 pages in provided 20:31–20:41 excerpt, response times 349–493 ms. No failure in that excerpt. Latest Health Check had zero FAIL, 20 PASS, 2 WARN, 5 SKIP; collector/API/paper/backfill passed, no recent buffered retry/error codes. The remaining warnings are non-loopback API port and unresolved order journal (8 at latest operator check). Closed-hours stream checks skipped. These are historical observations and not independently executed by AI; no proof of complete tick coverage or ongoing live market access.
- At next CME session opening, existing collector 182 should capture new trades/quotes while asynchronous historical worker 184 continues serial OHLCV/tick recovery, with live precedence and deduplication. Paper execution 185 separate. Do not wait for all history before live capture. Actual reopening, session rollover, data freshness and both stream/backfill progress must be verified; regular Sunday CME reopening is 18:00 ET (normally 23:00 UK in December), check exchange holiday/session schedule rather than hardcode midnight. Resource guard/maintenance remain in effect. Do not add concurrent history workers or restart just to test.
- Existing retries and checkpoints work, but dedicated competing-session state/recovery is still a proposed improvement, not deployed. Code review: collector handles 10197 with partial symbol-level retry; historical error classifier currently prioritizes permission codes including 10187 before explicit different-IP text, so the observed 10187 conflict may be misclassified as permission and receive long cooldown. Distinguish explicit different-IP/competing-session messages (10187/162 and 10197), preserve checkpoints, bounded retry and single recovery alert, confirm actual live freshness and successful historical responses before clearing state. Do not treat all 162/10187 errors as conflict. Do not override maintenance/resource/pacing guards or restart Gateway blindly.
### Safe next-session read-only checks
No restart needed for current migration or this document update. Check health and Activity Logs → Backfill/IBKR Activity at actual market reopening. For SSH:
```bash
cd /root/trading/ASJR/ASJR_OrderFlow_v1 &&
bash bot.sh healthcheck
```
Confirm enabled symbols' fresh trade/quote evidence, actual contract, previous/new session history progress, no competing errors and unchanged broker safety lock. A current-time response is not data-entitlement proof. No additional standalone historical probes during normal operation unless troubleshooting requires it; they share pacing with the existing worker. If retesting, use read-only client 199 only if free, one TRADES and one BID_ASK request from a known completed session, bounded timeout and ≥25-second separation, no orders, disconnect afterwards. Inspect explicit error reason, not just code. Never publish raw operational logs or credentials to public Git.
