#!/usr/bin/env bash
set -euo pipefail
umask 077
ROOT="$(cd -- "$(dirname -- "$0")" && pwd)"
RUNTIME=/root/trading/ASJR_OrderFlow_runtime
P=/root/trading/venv_new/bin/python
SESSION=orderflow_bot
UNIT=asjr-orderflow-v1.service
if [[ "${1:-}" == healthcheck ]]; then exec "$P" "$ROOT/diagnostics.py"; fi
if [[ "${1:-}" == resolve ]]; then exec "$P" "$ROOT/recovery.py"; fi
mkdir -p "$RUNTIME"
exec 9>"$RUNTIME/bot-control.lock"
flock -w 10 9
session_exists() { tmux has-session -t "=$SESSION" 2>/dev/null; }
port_listens() { ss -H -ltn 'sport = :8765' | grep -q .; }
start_bot() {
    if [[ -e "$RUNTIME/live/shared_import_port_hold" || -e "$RUNTIME/live/shared_live_writer_unclean" ]]; then
        if ! session_exists; then echo 'ORDERFLOW | REFUSED | shared importer recovery hold'; return 1; fi
    fi
    if [[ -e "$RUNTIME/live/shared_import_coverage_hold.json" && ! -e "$RUNTIME/live/enable_shared_import_v2" ]] && ! session_exists; then
        echo "ORDERFLOW | REFUSED | capture hold without approved shared owner"; return 1
    fi
    if [[ "${OF_WATCHDOG_START:-0}" == 1 && -e "$RUNTIME/watchdog_hold" ]]; then echo "ORDERFLOW | REFUSED | intentional stop"; return 1; fi
    if session_exists; then if [[ "${OF_WATCHDOG_START:-0}" != 1 && ! -e "$RUNTIME/live/enable_shared_import_v2" && ! -e "$RUNTIME/live/shared_import_pilot_approval.json" ]]; then rm -f "$RUNTIME/watchdog_hold"; fi; echo "ORDERFLOW | ALREADY RUNNING | tmux $SESSION"; return; fi
    if tmux has-session -t "=orderflow_probe" 2>/dev/null; then echo "ORDERFLOW | REFUSED | probe running"; return 1; fi
    if systemctl is-active --quiet "$UNIT"; then
        echo "ORDERFLOW | REFUSED | legacy systemd service active; use migrate"; return 1
    fi
    if port_listens; then echo "ORDERFLOW | REFUSED | port 8765 occupied"; return 1; fi
    if ! ss -H -ltn 'sport = :4002' | grep -q .; then
        if [[ -e "$RUNTIME/live/enable_shared_import_v2" || -e "$RUNTIME/live/shared_import_pilot_approval.json" ]]; then
            echo "ORDERFLOW | REFUSED | approved shared startup requires Gateway readiness"; return 1
        fi
        echo "ORDERFLOW | Gateway port down; collector will recover managed PAPER Gateway"
    fi
    if tmux has-session -t '=trading_bot' 2>/dev/null; then
        echo "ORDERFLOW | REFUSED | stop existing trading_bot first for pilot"; return 1
    fi
    test -x "$P"
    test -s "$ROOT/web/vendor/lightweight-charts.standalone.production.js"
    # Start a fresh shell in a detached VPS tmux session. No dependency on SSH.
    # Close the control lock FD before tmux starts a persistent server.
    rm -f "$RUNTIME/gateway_auto_hold"
    tmux new-session -d -s "$SESSION" -c "$ROOT" /bin/bash "$ROOT/run_tmux.sh" 9>&-
    sleep 2
    if session_exists; then
        if [[ "${OF_WATCHDOG_START:-0}" != 1 && ! -e "$RUNTIME/live/enable_shared_import_v2" && ! -e "$RUNTIME/live/shared_import_pilot_approval.json" ]]; then rm -f "$RUNTIME/watchdog_hold"; fi
        echo "ORDERFLOW | STARTED | tmux $SESSION | API readiness pending"
    else echo "ORDERFLOW | FAILED | inspect private VPS logs"; return 1; fi
}
case "${1:-}" in
    start) start_bot ;;
    migrate)
        if systemctl is-active --quiet "$UNIT"; then systemctl stop "$UNIT"; fi
        start_bot ;;
    off|stop)
        : > "$RUNTIME/gateway_auto_hold"
        : > "$RUNTIME/watchdog_hold"
        if systemctl is-active --quiet "$UNIT"; then systemctl stop "$UNIT"; fi
        if session_exists; then
            tmux send-keys -t "=$SESSION:" C-c
            for i in {1..10}; do session_exists || break; sleep 1; done
            if session_exists; then echo "ORDERFLOW | STOP PENDING | no forced kill"; exit 1; fi
        fi
        echo "ORDERFLOW | TMUX STOPPED" ;;
    status)
        if session_exists; then echo "ORDERFLOW | TMUX RUNNING"; else echo "ORDERFLOW | TMUX STOPPED"; fi
        if systemctl is-active --quiet "$UNIT"; then echo "ORDERFLOW | LEGACY SYSTEMD ACTIVE"; fi
        "$P" "$ROOT/health.py" ;;
    logs)
        # Only fixed operational messages, no portfolio/account values or raw market data.
        if [[ -f "$RUNTIME/orderflow.log" ]]; then
            grep -E 'API connection ready|Subscribed [A-Z0-9.]+ (BidAsk|Last)|Collector failed|GATEWAY AUTO \||GATEWAY \| (PORT READY|NOT READY)|IBKR (10089|10189|10197) req=|Uvicorn running|Application startup complete' "$RUNTIME/orderflow.log" | tail -15 || true
        else echo "ORDERFLOW | No tmux log yet"; fi ;;
    *) echo "Usage: bash bot.sh start|migrate|off|status|healthcheck|resolve|logs"; exit 2 ;;
esac
