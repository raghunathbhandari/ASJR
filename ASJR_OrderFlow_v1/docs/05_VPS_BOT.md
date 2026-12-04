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

After demo and permission checks, install independent service as administrator:
```bash
sudo install -m 0644 asjr-orderflow-v1.service /etc/systemd/system/asjr-orderflow-v1.service
sudo systemctl daemon-reload
sudo bash bot.sh start
sudo bash bot.sh status
sudo bash bot.sh logs
curl -fsS http://127.0.0.1:8765/api/state
```
PC: ssh -N -L 8765:127.0.0.1:8765 YOUR_VPS_SSH_ALIAS . Browser http://127.0.0.1:8765 . Mobile needs a trusted SSH tunnel or later authenticated private HTTPS deployment. No public Pages or open port. Stop with sudo bash bot.sh off. Not enabled on boot by default; only enable after acceptance. Logs in journal. Runtime /root/trading/ASJR_OrderFlow_runtime/live/ticks.sqlite outside repo. To update watchlist, change the tracked CSV via approved Git flow or set a separate runtime watchlist using server --watchlist and a service override. Valid changes are hot-read; invalid lists retain previous valid state. Atomic edit recommended.

Optional Discord adapter handle_orderflow accepts only !ofstart, !ofoff, !ofstatus, !oflogs, using existing admin + allowlisted user/channel policy. Import into external on_message only after reviewing actual current bot source and service permissions. Run blocking call using asyncio.to_thread. No arbitrary shell or ticker argument. Do not grant general sudo. The current external start/off command page was not found in this repo; adapter is not yet wired. No existing service restarted.

Operator-approved first test: stop only the existing trading bot via its normal stop procedure before starting OrderFlow, leaving IB Gateway and the Discord message bot available. Verify the trading bot has stopped and Gateway is still listening. Do not assume the collector starts or stops other processes. This avoids competing subscriptions during the pilot; coexistence is a later acceptance test.

## Live startup compatibility fix (2026-12-04)
The first live test hit `Future attached to a different loop` inside ib_insync.connectAsync while Uvicorn was running. Use Uvicorn's standard asyncio loop explicitly and bind the running loop to the current thread policy in lifespan, rather than uninstalling uvloop or changing the shared VENV. The demo had passed because it did not connect to IBKR. Restart only asjr-orderflow-v1.service after safe Git sync. Validate journal, actual COHR BidAsk/Last subscriptions and increasing trade count; connection and market data permissions remain unverified until the VPS retest.
