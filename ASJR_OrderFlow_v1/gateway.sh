#!/usr/bin/env bash
set -euo pipefail
umask 077
R=/root/trading/ASJR_OrderFlow_runtime
mkdir -p "$R"
exec 9>"$R/gateway-control.lock"
flock -w 5 9
listening() { ss -H -ltn 'sport = :4002' | grep -q .; }
case "${1:-}" in
 status)
    if listening; then echo "GATEWAY | PORT 4002 LISTENING | API handshake not tested"; else echo "GATEWAY | PORT 4002 NOT LISTENING"; fi
    if systemctl is-active --quiet asjr-ibc-gateway.service; then echo "GATEWAY | existing systemd service active"; fi
    if tmux has-session -t '=ibgateway' 2>/dev/null; then echo "GATEWAY | tmux ibgateway active"; fi ;;
 start)
    if listening || systemctl is-active --quiet asjr-ibc-gateway.service || tmux has-session -t '=ibgateway' 2>/dev/null; then
        echo "GATEWAY | existing instance active or starting; no duplicate started"; exit 0
    fi
    if pgrep -f '[j]ava .*ibgateway' >/dev/null || [[ -e /tmp/.X99-lock || -S /tmp/.X11-unix/X99 ]]; then
        echo "GATEWAY | REFUSED | existing Java/display or stale display lock; inspect privately"; exit 1
    fi
    test -x /root/ibc/scripts/ibcstart.sh
    tmux new-session -d -s ibgateway -c /root/ibc /bin/bash /root/trading/ASJR/ASJR_OrderFlow_v1/run_gateway_tmux.sh 9>&-
    echo "GATEWAY | tmux start requested | check status and API handshake" ;;
 *) echo "Usage: bash gateway.sh start|status"; exit 2 ;;
esac
