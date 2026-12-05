# ASJR OrderFlow v1 — MONK

Private, read-only US stock and CME micro-futures order-flow research dashboard. Live IBKR trades and BidAsk ticks, historical recovery, candle/price footprints, actual-print bubbles, volume and delta profiles, and anchored reference levels. No order submission or automatic trade signals.

**Current baseline:** 2026-12-04 UK evening, code commit `3d6bd32e`. COHR and MESZ6 observed receiving live data in operator screenshots. MNQ supported by code but not live verified. Paper Gateway is the data connection, not proof of entitlement or complete exchange coverage.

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
