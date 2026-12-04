#!/usr/bin/env bash
set -euo pipefail
unit=asjr-orderflow-v1.service
case "${1:-}" in
  start) systemctl start "$unit" ;;
  off|stop) systemctl stop "$unit" ;;
  status) systemctl status "$unit" --no-pager ;;
  logs) journalctl -u "$unit" -n 50 --no-pager ;;
  *) echo "Usage: bash bot.sh start|off|status|logs"; exit 2 ;;
esac
