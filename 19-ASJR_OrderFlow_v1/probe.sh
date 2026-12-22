#!/usr/bin/env bash
set -euo pipefail
umask 077
ROOT="$(cd -- "$(dirname -- "$0")" && pwd)"
R=/root/trading/ASJR_OrderFlow_runtime
P=/root/trading/venv_new/bin/python
S=orderflow_probe
mkdir -p "$R"
case "${1:-}" in
 run)
    exec "$P" -u "$ROOT/tick_probe.py" > "$R/tick_probe.log" 2>&1 ;;
 start)
    exec 9>"$R/bot-control.lock"
    flock -w 10 9
    if tmux has-session -t "=$S" 2>/dev/null; then echo "PROBE | ALREADY RUNNING"; exit 0; fi
    if systemctl is-active --quiet asjr-orderflow-v1.service || tmux has-session -t '=orderflow_bot' 2>/dev/null || tmux has-session -t '=trading_bot' 2>/dev/null; then
       echo "PROBE | REFUSED | Stop trading and OrderFlow BOTs before testing"; exit 1
    fi
    if ! ss -H -ltn 'sport = :4002' | grep -q .; then echo "PROBE | REFUSED | Gateway not listening"; exit 1; fi
    : > "$R/tick_probe.log"
    tmux new-session -d -s "$S" -c "$ROOT" /bin/bash "$ROOT/probe.sh" run 9>&-
    echo "PROBE | START REQUESTED | tmux $S";;
 status)
    if tmux has-session -t "=$S" 2>/dev/null; then echo "PROBE | RUNNING"; else echo "PROBE | NOT RUNNING"; fi
    if [[ -f "$R/tick_probe.log" ]]; then
        grep -E '^[0-9T:+-]+ PROBE \|' "$R/tick_probe.log" | tail -15 || true
    else echo "PROBE | NO TEST RESULT"; fi ;;
 *) echo "Usage: probe.sh start|status"; exit 2 ;;
esac
