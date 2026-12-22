#!/usr/bin/env bash
set -euo pipefail
umask 077
ROOT="$(cd -- "$(dirname -- "$0")" && pwd)"
RUNTIME=/root/trading/ASJR_OrderFlow_runtime
P=/root/trading/venv_new/bin/python
SERVICE=asjr-orderflow-watchdog.service
TIMER=asjr-orderflow-watchdog.timer
mkdir -p "$RUNTIME"
if [[ $# -eq 0 ]]; then set -- status; fi
case "$1" in
 start)
    install -m 0644 "$ROOT/$SERVICE" "/etc/systemd/system/$SERVICE"
    install -m 0644 "$ROOT/$TIMER" "/etc/systemd/system/$TIMER"
    systemctl daemon-reload
    systemctl enable --now "$TIMER"
    echo "WATCHDOG | enabled at boot; intentional BOT stop respected"
    ;;
 off|stop)
    systemctl disable --now "$TIMER"
    systemctl stop "$SERVICE"
    echo "WATCHDOG | disabled; Gateway and BOT untouched"
    ;;
 status)
    systemctl is-enabled "$TIMER" 2>/dev/null || true
    systemctl is-active "$TIMER" 2>/dev/null || true
    [[ ! -e "$RUNTIME/watchdog_hold" ]] || echo "WATCHDOG | intentional BOT stop; automatic startup suspended"
    [[ -s "$RUNTIME/watchdog_discord_webhook" ]] && echo "WATCHDOG | Discord configuration exists; test-alert verifies delivery" || echo "WATCHDOG | Discord webhook not configured"
    journalctl -u "$SERVICE" -n 8 --no-pager
    printf 'GIT REPORT TIMER | '; systemctl is-active asjr-orderflow-report.timer 2>/dev/null || true
    if [[ -s "$RUNTIME/incident_report_repo" ]]; then echo "GIT REPORT | destination configured (visibility verified at publish)"; else echo "GIT REPORT | private destination not configured"; fi
    journalctl -u asjr-orderflow-report.service -n 4 --no-pager
    ;;
 report) exec "$P" "$ROOT/incident_report.py" --show ;;
 publish-report) exec "$P" "$ROOT/incident_report.py" --force ;;
 configure-git-report)
    "$P" "$ROOT/incident_report.py" --configure
    install -m 0644 "$ROOT/asjr-orderflow-report.service" /etc/systemd/system/asjr-orderflow-report.service
    install -m 0644 "$ROOT/asjr-orderflow-report.timer" /etc/systemd/system/asjr-orderflow-report.timer
    systemctl daemon-reload
    systemctl enable --now asjr-orderflow-report.timer
    ;;
 off-git-report)
    systemctl disable --now asjr-orderflow-report.timer
    systemctl stop asjr-orderflow-report.service
    ;;
 test-alert) exec "$P" "$ROOT/watchdog.py" --test-alert ;;
 reset-budget) exec "$P" "$ROOT/watchdog.py" --reset-budget ;;
 configure-alert)
    read -rsp "Discord webhook URL (hidden): " url; echo
    if [[ ! "$url" =~ ^https://(discord\.com|discordapp\.com)/api/webhooks/[0-9]+/[A-Za-z0-9_-]+$ ]]; then echo "Invalid Discord webhook URL"; exit 1; fi
    tmp="$(mktemp "$RUNTIME/.webhook.XXXXXX")"
    printf '%s\n' "$url" > "$tmp"; chmod 600 "$tmp"; mv -f "$tmp" "$RUNTIME/watchdog_discord_webhook"
    unset url
    exec "$P" "$ROOT/watchdog.py" --test-alert
    ;;
 configure-heartbeat)
    read -rsp "External heartbeat URL (hidden): " url; echo
    if [[ ! "$url" =~ ^https://(hc-ping\.com|healthchecks\.io/ping)/[A-Za-z0-9_-]+$ ]]; then echo "Unsupported heartbeat URL"; exit 1; fi
    tmp="$(mktemp "$RUNTIME/.heartbeat.XXXXXX")"
    printf '%s\n' "$url" > "$tmp"; chmod 600 "$tmp"; mv -f "$tmp" "$RUNTIME/watchdog_heartbeat"
    unset url
    echo "WATCHDOG | external heartbeat configured; configure missed-ping Discord notifications at provider"
    ;;
 *) echo "Usage: bash watchdog.sh start|off|status|configure-alert|test-alert|reset-budget|configure-heartbeat|report|configure-git-report|publish-report|off-git-report"; exit 2 ;;
esac
