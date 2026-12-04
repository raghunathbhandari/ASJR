# Step 5 — VPS / independent bot
Existing repo /root/trading/ASJR; follow root GIT_SAFETY_HANDOFF.md. Never reset, stash broadly or force push. No edits to existing trading_bot/message_bot. Check client ID 182 unused and Gateway listening on 4002, plus data permissions.

```bash
cd /root/trading/ASJR
git status -sb
git fetch origin
git merge --ff-only --no-overwrite-ignore origin/main
cd ASJR_OrderFlow_v1
P=/root/trading/venv_new/bin/python
$P -m pip freeze > /root/trading/orderflow-preinstall-packages.txt
$P -m pip check
$P -m pip install --dry-run -r requirements.txt
# Review the proposed changes first; do not proceed if existing dependencies would be replaced.
$P -m pip install -r requirements.txt
$P -m pip check
mkdir -p web/vendor
curl --fail --location --proto '=https' https://unpkg.com/lightweight-charts@5.0.8/dist/lightweight-charts.standalone.production.js -o web/vendor/lightweight-charts.standalone.production.js
$P -m unittest discover -s tests -v
$P -m py_compile engine.py collector.py server.py discord_adapter.py
$P server.py --demo --port 8766
```
Inspect the downloaded pinned third-party asset/provenance before using it for live data. Demo writes synthetic data to a separate runtime directory. Stop demo with Ctrl-C. From PC terminal: ssh -N -L 8766:127.0.0.1:8766 YOUR_VPS_SSH_ALIAS . Browser http://127.0.0.1:8766 . Never expose ports 4002, 8765, 8766 publicly.

## Preferred live startup: Discord → VPS tmux
The user requires detached internal VPS sessions, not a foreground SSH process. Existing authenticated !runSCommand interface now accepts:
- !runSCommand gateway-status / gateway-start (no duplicate Gateway; uses IBC paper configuration and existing memory slice if a new start is needed).
- !runSCommand orderflow-migrate (stop only legacy OrderFlow systemd service if active, then start tmux orderflow_bot).
- !runSCommand orderflow-start / orderflow-off / orderflow-status / orderflow-logs.

The existing Gateway systemd service may remain active; no need to restart a healthy instance. If Gateway is down, gateway-start starts tmux ibgateway, with a foreground IBC process in its memory-limited scope; does not call the old broad pkill launcher. Never assume port listening proves login or API readiness. Version 1045.1 must be upgraded before 15 Dec 2026. Do not start the legacy and tmux OrderFlow simultaneously.

Deployment: !gitpull using existing Discord admin command. The external message bot imports the admin module once; it must reload/restart using its normal VPS procedure to recognize new commands. If the message bot itself is stopped, Discord cannot start it; recover that service via the existing operator method. Do not invent a remote command for that. No changes to external message_bot.py have been made.

OrderFlow uses shared VENV, fixed loopback paper port 4002 and API client ID 182. Runtime database and private logs stay outside Git. Discord status exposes operational information only, not prices, trade sizes or account holdings. The new tmux service is not automatically restarted after exit or VPS reboot. The existing systemd unit remains as legacy rollback reference, not the preferred startup. Check status after each launch. PC: ssh -N -L 8765:127.0.0.1:8765 YOUR_VPS_SSH_ALIAS . Browser http://127.0.0.1:8765 . Never expose ports publicly. Use SSH only as the private web tunnel, not the normal bot launcher.
 
Optional Discord adapter handle_orderflow accepts only !ofstart, !ofoff, !ofstatus, !oflogs, using existing admin + allowlisted user/channel policy. Import into external on_message only after reviewing actual current bot source and service permissions. Run blocking call using asyncio.to_thread. No arbitrary shell or ticker argument. Do not grant general sudo. The current external start/off command page was not found in this repo; adapter is not yet wired. No existing service restarted by the Git commit.

Operator-approved first test: stop only the existing trading bot via its normal stop procedure before starting OrderFlow, leaving IB Gateway and the Discord message bot available. Verify the trading bot has stopped and Gateway is still listening. Do not assume the collector starts or stops other processes. This avoids competing subscriptions during the pilot; coexistence is a later acceptance test.

## Live startup compatibility fix (2026-12-04)
The first live test hit `Future attached to a different loop` inside ib_insync.connectAsync while Uvicorn was running. Use Uvicorn's standard asyncio loop explicitly and bind the running loop to the current thread policy in lifespan, rather than uninstalling uvloop or changing the shared VENV. The demo had passed because it did not connect to IBKR. Restart only the OrderFlow process after safe Git sync. Validate private logs, actual COHR BidAsk/Last subscriptions and increasing trade count; connection and market data permissions remain unverified until the VPS retest.

## Standalone COHR probe
Stop both trading and OrderFlow collectors first; leave the paper Gateway running. Log out competing live sessions. After safe Git pull and admin message-bot reload, use !runSCommand orderflow-off, !runSCommand gateway-status, !runSCommand orderflow-test, then !runSCommand orderflow-test-status. Alternatively SSH into VPS, cd /root/trading/ASJR/ASJR_OrderFlow_v1, bash bot.sh off, bash probe.sh start, bash probe.sh status. Both routes launch the same detached orderflow_probe tmux process, using existing client 182 and VENV. Wait for RESULT in status (16-second request pacing and 30-second observation, plus connection time); no raw prices, quantities or holdings are logged. PASS requires both tick types and no non-informational errors. A failed/no-tick result is not proof that permissions are absent. No live orders. tmux and SSH do not change the VPS outbound IP, so they do not bypass IBKR session restrictions. After the probe exits, start the main collector only if data reception is verified. Discord requires the existing external message bot running and reloaded; SSH is the immediate fallback.

## Historical COHR preview (independent of live)
Use bash history.sh start and bash history.sh status in ASJR_OrderFlow_v1. Additional SSH tunnel: ssh -N -L 8767:127.0.0.1:8767 YOUR_VPS_SSH_ALIAS. Open http://localhost:8767, select the date. Existing live port 8765 remains untouched. Historical worker uses paper client 183 and requests yesterday's RTH, today's premarket and today's RTH to a fixed cutoff one minute before initial launch. Each job saves its cursor with its rows; restart resumes pending pages, does not extend cutoff automatically. Yesterday means preceding weekday, not holiday-aware. Historic ticks are filtered by IBKR; no guarantee of full exchange capture. Pages requested every 25 seconds, 1000 ticks per request, interleaved across dates and streams. No same-second historical quote ordering inference. EMPTY_UNVERIFIED means not confirmed complete; no automatic retry of empty pages. BOUNDARY_REACHED indicates requested interval boundary reached, not guaranteed completeness. Preview can show partial history; not merged with live yet (avoid duplicate trade counts). New raw history in private runtime/history/cohr.sqlite; no data goes to Git or Discord. Stop only history with bash history.sh off. Discord fixed commands history-start/status/off require reload of existing message bot. Do not run other historical downloaders concurrently to avoid pacing. Code not tested against VPS yet.
