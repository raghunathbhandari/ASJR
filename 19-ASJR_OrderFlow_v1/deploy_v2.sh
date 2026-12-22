#!/usr/bin/env bash
# Run from the synced ASJR_OrderFlow_v1 directory. Never touch IB Gateway.
set -euo pipefail
cd -- "$(dirname -- "$0")"
P=/root/trading/venv_new/bin/python
echo "V2 | Offline validation"
"$P" -m unittest discover -s tests -v
"$P" -m py_compile engine.py collector.py server.py
bash -n bot.sh
if command -v node >/dev/null 2>&1; then node --check web/footprint.js; else echo "V2 | Node unavailable; browser JS check pending"; fi
echo "V2 | Restart only OrderFlow collector"
bash bot.sh off
bash bot.sh start
bash bot.sh status
echo "V2 | Open http://localhost:8765 via existing SSH tunnel"
