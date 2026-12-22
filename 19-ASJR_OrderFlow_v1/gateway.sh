#!/usr/bin/env bash
set -euo pipefail
umask 077
R=/root/trading/ASJR_OrderFlow_runtime
ROOT="$(cd -- "$(dirname -- "$0")" && pwd)"
AUTO_STATE="$R/gateway-auto-recovery.state"
LAUNCH_STAMP="$R/gateway-launch.epoch"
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
    date +%s > "$LAUNCH_STAMP"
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
    local offset=0 mode="${1:-manual}"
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
    if [[ "$mode" == auto ]] && ! auto_allowed; then return 1; fi
    if [[ -f "$R/gateway.log" ]]; then offset=$(stat -c %s "$R/gateway.log"); fi
    if ! start; then
        echo "GATEWAY | START FAILED"
        recent_events "$offset"
        return 1
    fi
    local checks=6 delay=5
    if [[ "$mode" == auto ]]; then checks=1; delay=10; fi
    for ((attempt=1; attempt<=checks; attempt++)); do
        sleep "$delay"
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
# Automatic recovery is paper-only, called by the single running collector.
# A shared pilot's watchdog_hold intentionally fences the legacy watchdog,
# not its approved active importer; explicit BOT stop uses gateway_auto_hold.
auto_allowed() {
    if [[ -e "$R/gateway_auto_hold" || -e "$R/live/shared_import_port_hold" || -e "$R/live/secondary_candle_persistence_hold.json" || -e "$R/live/shared_import_recovery_approval.json" ]]; then
        echo "GATEWAY AUTO | DEFERRED | operator or port/persistence recovery hold"; return 1
    fi
    if [[ -e "$R/watchdog_hold" && ! -f "$R/live/enable_shared_import_v2" ]]; then
        echo "GATEWAY AUTO | DEFERRED | intentional stop"; return 1
    fi
    if tmux has-session -t '=trading_bot' 2>/dev/null || tmux has-session -t '=orderflow_probe' 2>/dev/null; then
        echo "GATEWAY AUTO | DEFERRED | other BOT/probe active"; return 1
    fi
    if ! /root/trading/venv_new/bin/python -c 'from maintenance import active; raise SystemExit(1 if active() else 0)' 2>/dev/null; then
        echo "GATEWAY AUTO | DEFERRED | maintenance or schedule unavailable"; return 1
    fi
}
ensure() {
    local rows now count=0 last=0 launch=0 extra=""
    # A failed port inspection is not evidence that Gateway is down.
    if ! rows=$(ss -H -ltn 'sport = :4002'); then
        echo "GATEWAY AUTO | DEFERRED | port inspection failed"; return 1
    fi
    if [[ -n "$rows" ]]; then return 0; fi
    if ! auto_allowed; then return 1; fi
    if managed_service; then
        echo "GATEWAY AUTO | REFUSED | separate systemd Gateway service active"; return 1
    fi
    now=$(date +%s)
    if [[ -e "$AUTO_STATE" ]]; then
        if ! read -r count last extra < "$AUTO_STATE" || [[ ! "$count" =~ ^[0-3]$ || ! "$last" =~ ^(0|[1-9][0-9]{0,9})$ || -n "$extra" ]]; then
            echo "GATEWAY AUTO | REFUSED | invalid retry state; inspect privately"; return 1
        fi
        if (( last > now )); then
            echo "GATEWAY AUTO | REFUSED | retry clock changed; inspect privately"; return 1
        fi
    fi
    if [[ -e "$LAUNCH_STAMP" ]]; then
        if ! read -r launch < "$LAUNCH_STAMP" || [[ ! "$launch" =~ ^(0|[1-9][0-9]{0,9})$ ]]; then
            echo "GATEWAY AUTO | REFUSED | invalid launch state; inspect privately"; return 1
        fi
    fi
    if (( launch > now || now-launch < 120 )); then
        echo "GATEWAY AUTO | WAIT | recent launch; allow login/authentication"; return 2
    fi
    if (( count >= 3 )); then
        echo "GATEWAY AUTO | ACTION REQUIRED | 3 attempts exhausted; check login/authentication"; return 2
    fi
    if (( count > 0 && now-last < 300 )); then
        echo "GATEWAY AUTO | WAIT | restart cooldown; checking port on next retry"; return 2
    fi
    # Record the attempt before any process stop; persists across BOT restarts.
    printf '%s %s\n' "$((count+1))" "$now" > "$AUTO_STATE.tmp"
    mv -f "$AUTO_STATE.tmp" "$AUTO_STATE"
    echo "GATEWAY AUTO | PORT OFF | clean restart attempt $((count+1))/3"
    restart auto
}
cd "$ROOT"
case "${1:-}" in
 status) status ;;
 start) start ;;
 restart) restart ;;
 ensure) ensure ;;
 acknowledge) if listening; then rm -f "$AUTO_STATE"; fi ;;
 *) echo "Usage: bash gateway.sh start|status|restart|ensure|acknowledge"; exit 2 ;;
esac
