#!/usr/bin/env bash
set -euo pipefail
umask 077
export TZ=Europe/London
export OF_IB_HOST=127.0.0.1 OF_IB_PORT=4002 OF_CLIENT_ID=182 OF_ACTIVE_LIMIT=2
export OF_RUNTIME=/root/trading/ASJR_OrderFlow_runtime
cd /root/trading/ASJR/ASJR_OrderFlow_v1
mkdir -p "$OF_RUNTIME"
exec /root/trading/venv_new/bin/python -u server.py >> "$OF_RUNTIME/orderflow.log" 2>&1
