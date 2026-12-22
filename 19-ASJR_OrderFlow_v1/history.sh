#!/usr/bin/env bash
set -euo pipefail
umask 077
ROOT="$(cd -- "$(dirname -- "$0")" && pwd)"
R=/root/trading/ASJR_OrderFlow_runtime/history
P=/root/trading/venv_new/bin/python
mkdir -p "$R"
if [[ "${1:-}" == view-run ]]; then exec "$P" -u "$ROOT/history.py" view >> "$R/view.log" 2>&1; fi
if [[ "${1:-}" == download-run ]]; then exec "$P" -u "$ROOT/history.py" download >> "$R/download.log" 2>&1; fi
exec 9>"$R/control.lock"
flock -w 5 9
case "${1:-}" in
 start)
   if ! ss -H -ltn 'sport = :4002' | grep -q .; then echo "HISTORY | Gateway not listening"; exit 1; fi
   if ! tmux has-session -t '=orderflow_history_view' 2>/dev/null; then
     if ss -H -ltn 'sport = :8767' | grep -q .; then echo "HISTORY | Preview port already occupied"; exit 1; fi
     tmux new-session -d -s orderflow_history_view -c "$ROOT" /bin/bash "$ROOT/history.sh" view-run 9>&-
   fi
   if ! tmux has-session -t '=orderflow_history_download' 2>/dev/null; then
     tmux new-session -d -s orderflow_history_download -c "$ROOT" /bin/bash "$ROOT/history.sh" download-run 9>&-
   fi
   echo "HISTORY | start requested | private preview 8767" ;;
 status)
   for s in orderflow_history_view orderflow_history_download; do
      if tmux has-session -t "=$s" 2>/dev/null; then echo "$s | RUNNING"; else echo "$s | STOPPED"; fi
   done
   if [[ -f "$R/download.log" ]]; then grep '^HISTORY |' "$R/download.log" | tail -12 || true; fi ;;
 off)
   for s in orderflow_history_download orderflow_history_view; do
     if tmux has-session -t "=$s" 2>/dev/null; then tmux send-keys -t "=$s:" C-c; fi
   done
   echo "HISTORY | stop requested; live BOT untouched" ;;
 *) echo "Usage: history.sh start|status|off"; exit 2 ;;
esac
