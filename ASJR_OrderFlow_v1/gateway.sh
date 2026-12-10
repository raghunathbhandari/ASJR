#!/usr/bin/env bash
set -euo pipefail
umask 077
R=/root/trading/ASJR_OrderFlow_runtime
mkdir -p "$R"
exec 9>"$R/gateway-control.lock"
flock -w 5 9
listening() { ss -H -ltn 'sport = :4002' | grep -q .; }
managed_service() { systemctl is-active --quiet asjr-ibc-gateway.service; }
managed_tmux() { tmux has-session -t '=ibgateway' 2>/dev/null; }
managed_slice() { systemctl is-active --quiet ibgateway.slice; }
leftovers() {
    listening || managed_service || managed_tmux || managed_slice ||
        pgrep -f '[j]ava .*ibgateway' >/dev/null ||
        [[ -e /tmp/.X99-lock || -S /tmp/.X11-unix/X99 ]]
}
status() {
    if listening; then echo "GATEWAY | PORT 4002 LISTENING | API handshake not tested"; else echo "GATEWAY | PORT 4002 NOT LISTENING"; fi
    if managed_service; then echo "GATEWAY | existing systemd service active"; fi
    if managed_tmux; then echo "GATEWAY | tmux ibgateway active"; fi
    if managed_slice; then echo "GATEWAY | dedicated scope slice active"; fi
}
start() {
    if listening || managed_service || managed_tmux; then
        echo "GATEWAY | existing instance active or starting; no duplicate started"; return 0
    fi
    # An empty systemd slice can remain active after a normal shutdown.
    # Preserve ordinary start behaviour; the explicit restart stops the slice.
    if pgrep -f '[j]ava .*ibgateway' >/dev/null || [[ -e /tmp/.X99-lock || -S /tmp/.X11-unix/X99 ]]; then
        echo "GATEWAY | REFUSED | existing Java/display or stale display lock; inspect privately"; return 1
    fi
    if ! test -x /root/ibc/scripts/ibcstart.sh; then
        echo "GATEWAY | REFUSED | IBC launcher unavailable"; return 1
    fi
    if ! tmux new-session -d -s ibgateway -c /root/ibc /bin/bash /root/trading/ASJR/ASJR_OrderFlow_v1/run_gateway_tmux.sh 9>&-; then
        echo "GATEWAY | tmux startup failed"; return 1
    fi
    echo "GATEWAY | tmux start requested | check status and API handshake"
}
# Return only classified events, never raw IBC output, usernames, codes or credentials.
recent_events() {
    local offset="$1" size=0
    echo "GATEWAY LOG | classified events from new startup"
    if [[ -f "$R/gateway.log" ]]; then
        size=$(stat -c %s "$R/gateway.log")
        if (( size < offset )); then offset=0; fi
        if (( size > offset )); then
            # Restrict reads to the last 64 KiB and only the new session.
            if (( size - offset > 65536 )); then offset=$((size-65536)); fi
            tail -c "+$((offset+1))" "$R/gateway.log" | awk '
                { l=tolower($0); event="" }
                l ~ /two.factor|authentication|second factor|challenge/ {event="authentication-related message"}
                l ~ /login|log in|logon/ && event=="" {event="login-related message"}
                l ~ /error|exception|failed|fatal/ {event="error or failure reported"}
                l ~ /display|xvfb/ && event=="" {event="display-related message"}
                l ~ /starting|started|launch/ && event=="" {event="startup-related message"}
                l ~ /connected|connection/ && event=="" {event="connection-related message"}
                event!="" {print "GATEWAY LOG | " event; n++}
                END {if (!n) print "GATEWAY LOG | no classified events yet"}
            ' | tail -n 6
        else
            echo "GATEWAY LOG | no new output yet"
        fi
    else
        echo "GATEWAY LOG | no log file yet"
    fi
    echo "GATEWAY LOG | full private log: $R/gateway.log"
}
restart() {
    local offset=0
    echo "GATEWAY | RESTART | managed PAPER tmux launcher only; broker orders not modified"
    status
    # This command owns only the paper tmux launcher and its dedicated slice.
    # Never stop a separately managed service or arbitrary process.
    if managed_service; then
        echo "GATEWAY | REFUSED | separate systemd Gateway service active; inspect privately"; return 1
    fi
    if listening && ! managed_tmux && ! managed_slice; then
        echo "GATEWAY | REFUSED | unmanaged listener; no process killed"; return 1
    fi
    if managed_slice; then
        echo "GATEWAY | stopping dedicated ibgateway.slice"
        if ! timeout 25s systemctl stop ibgateway.slice; then
            echo "GATEWAY | REFUSED | managed scope did not stop"; return 1
        fi
    fi
    if managed_tmux; then
        if ! tmux kill-session -t '=ibgateway' && managed_tmux; then
            echo "GATEWAY | REFUSED | old tmux session did not stop"; return 1
        fi
    fi
    echo "GATEWAY | waiting 5 seconds for old session cleanup"
    sleep 5
    if leftovers; then
        echo "GATEWAY | REFUSED | residual process, port, slice or display lock; no duplicate started"
        status
        return 1
    fi
    echo "GATEWAY | old session cleared"
    if [[ -f "$R/gateway.log" ]]; then offset=$(stat -c %s "$R/gateway.log"); fi
    if ! start; then
        echo "GATEWAY | START FAILED"
        recent_events "$offset"
        return 1
    fi
    for attempt in {1..6}; do
        sleep 5
        if listening; then
            status
            recent_events "$offset"
            echo "GATEWAY | PORT READY | API handshake and account reconciliation still required"
            return 0
        fi
        if ! managed_tmux && ! managed_slice; then break; fi
    done
    status
    recent_events "$offset"
    echo "GATEWAY | NOT READY | inspect private log/login; no further restart attempted"
    return 2
}
case "${1:-}" in
 status) status ;;
 start) start ;;
 restart) restart ;;
 *) echo "Usage: bash gateway.sh start|status|restart"; exit 2 ;;
esac
