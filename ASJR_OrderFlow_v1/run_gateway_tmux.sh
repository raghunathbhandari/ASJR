#!/usr/bin/env bash
set -euo pipefail
umask 077
R=/root/trading/ASJR_OrderFlow_runtime
exec >> "$R/gateway.log" 2>&1
# No broad pkill; existing display and port are checked by gateway.sh.
exec systemd-run --scope --slice=ibgateway.slice /bin/bash -c '
set -e
Xvfb :99 -screen 0 1024x768x16 &
display_pid=$!
trap "kill $display_pid 2>/dev/null || true" EXIT
sleep 2
kill -0 "$display_pid"
export DISPLAY=:99
cd /root/ibc
./scripts/ibcstart.sh 1045 --gateway --mode=paper --ibc-path=/root/ibc --ibc-ini=/root/ibc/config.ini
'
