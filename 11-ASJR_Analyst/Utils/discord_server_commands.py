"""Admin-only, allowlisted ASJR server operations through the existing Discord bot.

This module does NOT register commands or start a bot. It is imported once by
the existing external Discord on_message handler. NO arbitrary shell, pipes,
redirection, user-supplied paths or executable arguments are accepted.

Commands: !runSCommand help|bot|uptime|disk|git|version|rvol|top|
          ibkr-raw|tests|final|logs [all|rvol|errors] [1..50]|
          files [reports|raw|processed|state]
"""
from __future__ import annotations

import fcntl
import os
import re
import subprocess
import time
from collections import deque
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

REPO_ROOT = Path("/root/trading/ASJR")
ALLOWED_IDS_ENV = "ASJR_DISCORD_GIT_ALLOWED_IDS"
ALLOWED_CHANNELS_ENV = "ASJR_DISCORD_SCOMMAND_ALLOWED_CHANNEL_IDS"
LOCK_PATH = Path("/tmp/asjr_discord_scommand.lock")
MAX_MESSAGE = 1700
PYTHON = Path("/root/trading/venv_new/bin/python")
ET = ZoneInfo("America/New_York")
HELP = (
    "ASJR | ADMIN COMMANDS\n"
    "!runSCommand bot | uptime | disk | git | version\n"
    "!runSCommand rvol | top | ibkr-raw | tests | final\n"
    "!runSCommand logs [all|rvol|errors] [1..50]\n"
    "!runSCommand files [reports|raw|processed|state]\n"
    "!runSCommand bridge-start | bridge-status\n"
    "!runSCommand gateway-start | gateway-status | gateway-restart\n"
    "!runSCommand orderflow-start | orderflow-migrate | orderflow-off\n"
    "!runSCommand orderflow-status | orderflow-logs | orderflow-restart\n"
    "!runSCommand orderflow-test | orderflow-test-status | orderflow-healthcheck | orderflow-resolve\n"
    "!runSCommand watchdog-status | watchdog-test-alert\n"
    "!runSCommand history-start | history-status | history-off\n"
    "Read-only tools/tests plus fixed lifecycle operations. Git pull/push remain !gitpull / !gitpush."
)
SECRET = re.compile(
    r"(?i)(password|passphrase|secret|api[_-]?key|auth[_-]?token|"
    r"discord[_-]?token|private[_-]?key|bearer\s+[A-Za-z0-9])"
)
URL_CREDENTIALS = re.compile(r"(https?://)[^\s/@]+@", re.IGNORECASE)


def _ids(value):
    return {v.strip() for v in value.split(",") if v.strip()}


def _authorized(author_id, is_admin, channel_id, guild_id, *, allowed_ids=None,
                allowed_channels=None):
    # Both a Discord Administrator role AND an explicit numeric user ID.
    if is_admin is not True or guild_id is None:
        return False
    uid = str(author_id).strip()
    configured = (_ids(os.environ.get(ALLOWED_IDS_ENV, ""))
                  if allowed_ids is None
                  else {str(x).strip() for x in allowed_ids})
    if not uid.isdecimal() or uid not in configured:
        return False
    channels = (_ids(os.environ.get(ALLOWED_CHANNELS_ENV, ""))
                if allowed_channels is None
                else {str(x).strip() for x in allowed_channels})
    return not channels or str(channel_id) in channels


def _short(value):
    # No raw tracebacks, secrets or huge output in Discord.
    lines = []
    for line in str(value).splitlines():
        if SECRET.search(line):
            lines.append("[redacted sensitive line]")
        else:
            lines.append(URL_CREDENTIALS.sub(r"\1[redacted]@", line)[:250])
    text = "\n".join(lines)
    return text[:MAX_MESSAGE - 80] if text else "(no output)"


def _run(argv, root, *, timeout=15):
    try:
        result = subprocess.run(
            argv, cwd=str(root), capture_output=True, text=True,
            timeout=timeout, check=False, stdin=subprocess.DEVNULL,
        )
        return result.returncode, _short(
            (result.stdout or "") + ("\n" + result.stderr if result.stderr else "")
        )
    except subprocess.TimeoutExpired:
        return 124, "Timed out after %ss" % timeout
    except OSError as exc:
        return 127, _short("%s: %s" % (type(exc).__name__, exc))


def _latest_day(root):
    lake = root / "ASJR_Analyst" / "DataLake"
    if not lake.is_dir():
        return None
    valid = []
    for entry in lake.iterdir():
        if not entry.is_dir() or entry.is_symlink():
            continue
        try:
            datetime.strptime(entry.name, "%Y-%m-%d")
        except ValueError:
            continue
        valid.append(entry)
    return sorted(valid, key=lambda p: p.name)[-1] if valid else None


def _logs(root, args):
    if len(args) > 2:
        return "USAGE | !runSCommand logs [all|rvol|errors] [1..50]"
    topic = "errors"
    count = 20
    if args:
        if args[0].isdigit():
            count = int(args[0])
        elif args[0] in ("all", "errors", "rvol"):
            topic = args[0]
        else:
            return "USAGE | !runSCommand logs [all|rvol|errors] [1..50]"
    if len(args) == 2:
        if args[0].isdigit() or not args[1].isdigit():
            return "USAGE | !runSCommand logs [all|rvol|errors] [1..50]"
        count = int(args[1])
    if not 1 <= count <= 50:
        return "DENIED | Log line count must be 1..50"
    day = _latest_day(root)
    if day is None:
        return "LOGS | No DataLake day found"
    files = [f for f in (day / "reports").glob("asjr_pipeline_*.log")
             if f.is_file() and not f.is_symlink()]
    if not files:
        return "LOGS | No pipeline logs in latest DataLake day"
    path = max(files, key=lambda f: f.stat().st_mtime)
    # A bounded tail is enough for 5-minute health; do not expose full logs.
    buf = deque(maxlen=count)
    with path.open("r", encoding="utf-8", errors="replace") as reader:
        for line in reader:
            tag = line.upper()
            if (topic == "rvol" and not any(
                    x in tag for x in ("RUDRA-PREMARKET", "RUDRA WAP", "RVOL5"))):
                continue
            if (topic == "errors" and not any(
                    x in tag for x in ("ERROR", "EXCEPTION", "FAILED", "TIMEOUT"))):
                continue
            buf.append(line.rstrip())
    return "LOGS | %s | %s\n%s" % (
        day.name, topic, _short("\n".join(buf)))


def _files(root, args):
    if len(args) != 1 or args[0] not in ("reports", "raw", "processed", "state"):
        return "USAGE | !runSCommand files [reports|raw|processed|state]"
    if args[0] == "state":
        directory = root / "ASJR_Analyst" / "state"
    else:
        day = _latest_day(root)
        if day is None:
            return "FILES | No DataLake day found"
        directory = day / args[0]
    if not directory.is_dir() or directory.is_symlink():
        return "FILES | Directory not found"
    names = sorted(f.name for f in directory.iterdir()
                   if f.is_file() and not f.is_symlink())[-35:]
    return "FILES | %s\n%s" % (args[0], "\n".join(names) or "(empty)")


def _orderflow_restart(root):
    """Fixed recovery sequence, under the existing admin command lock.
    Never kill Gateway, cancel orders, or clear the execution journal.
    """
    results = []
    def step(label, script, action, timeout):
        code, output = _run(["/bin/bash", "ASJR_OrderFlow_v1/" + script, action],
                            root, timeout=timeout)
        results.append("%s | exit=%s\n%s" % (label, code, output))
        return code, output

    def gateway_ready(code, output):
        return code == 0 and "GATEWAY | PORT 4002 LISTENING" in output

    code, output = step("GATEWAY BEFORE", "gateway.sh", "status", 10)
    step("BOT BEFORE", "bot.sh", "status", 15)
    ready = gateway_ready(code, output)
    if not ready and code == 0:
        started, _ = step("GATEWAY START", "gateway.sh", "start", 20)
        if started == 0:
            for attempt in range(3):
                if attempt:
                    time.sleep(2)
                code, output = step("GATEWAY CHECK", "gateway.sh", "status", 10)
                if gateway_ready(code, output):
                    ready = True
                    break
    outcome = "GATEWAY NOT READY — finish IBKR login / authentication; bot not restarted"
    if ready:
        code, _ = step("BOT STOP", "bot.sh", "off", 25)
        if code == 0:
            code, _ = step("BOT START", "bot.sh", "start", 20)
            outcome = "BOT START REQUESTED" if code == 0 else "BOT START FAILED"
        else:
            outcome = "BOT STOP FAILED — no duplicate start"
    code, output = step("GATEWAY AFTER", "gateway.sh", "status", 10)
    gateway_ok = gateway_ready(code, output)
    code, output = step("BOT AFTER", "bot.sh", "status", 15)
    if outcome == "BOT START REQUESTED":
        if (gateway_ok and code == 0 and "ORDERFLOW | TMUX RUNNING" in output
                and "connection=CONNECTED" in output):
            outcome = "BOT RESTARTED | collector connected (execution handshake not tested)"
        else:
            outcome = "BOT START REQUESTED | final readiness not confirmed"
    _, logs = _run(["/bin/bash", "ASJR_OrderFlow_v1/bot.sh", "logs"], root, timeout=15)
    # Preserve final checks and result under Discord's message limit.
    # Earlier checks are condensed if needed; logs are a short operational tail.
    before = "\n".join(results[:-2])
    after = "\n".join(results[-2:])
    tail = "\n".join(logs.splitlines()[-4:])
    return ("SCOMMAND | ORDERFLOW-RESTART | " + outcome
            + "\n" + before[:550] + "\n" + after[:600]
            + "\nLOGS (recent)\n" + tail[:350])[:MAX_MESSAGE]

def _execute(tokens, root):
    command, *args = tokens
    if command in ("help", "?") and not args:
        return HELP
    if command == "logs":
        return _logs(root, args)
    if command == "files":
        return _files(root, args)
    if args:
        return "DENIED | This command does not accept arguments\n" + HELP

    if command == "orderflow-restart":
        return _orderflow_restart(root)

    python = str(PYTHON)
    scan = "RudraScanner/scan_now.py"
    commands = {
        "history-start": (["/bin/bash", "ASJR_OrderFlow_v1/history.sh", "start"], 20),
        "history-status": (["/bin/bash", "ASJR_OrderFlow_v1/history.sh", "status"], 10),
        "history-off": (["/bin/bash", "ASJR_OrderFlow_v1/history.sh", "off"], 10),
        "orderflow-test": (["/bin/bash", "ASJR_OrderFlow_v1/probe.sh", "start"], 20),
        "orderflow-test-status": (["/bin/bash", "ASJR_OrderFlow_v1/probe.sh", "status"], 10),
        "gateway-start": (["/bin/bash", "ASJR_OrderFlow_v1/gateway.sh", "start"], 20),
        "gateway-status": (["/bin/bash", "ASJR_OrderFlow_v1/gateway.sh", "status"], 10),
        "gateway-restart": (["/bin/bash", "ASJR_OrderFlow_v1/gateway.sh", "restart"], 85),
        "orderflow-start": (["/bin/bash", "ASJR_OrderFlow_v1/bot.sh", "start"], 20),
        "orderflow-migrate": (["/bin/bash", "ASJR_OrderFlow_v1/bot.sh", "migrate"], 45),
        "orderflow-off": (["/bin/bash", "ASJR_OrderFlow_v1/bot.sh", "off"], 25),
        "orderflow-status": (["/bin/bash", "ASJR_OrderFlow_v1/bot.sh", "status"], 15),
        "orderflow-logs": (["/bin/bash", "ASJR_OrderFlow_v1/bot.sh", "logs"], 15),
        "orderflow-healthcheck": ([python, "ASJR_OrderFlow_v1/diagnostics.py", "--compact"], 35),
        "orderflow-resolve": ([python, "ASJR_OrderFlow_v1/recovery.py", "--compact"], 150),
        "watchdog-status": (["/bin/bash", "ASJR_OrderFlow_v1/watchdog.sh", "status"], 15),
        "watchdog-test-alert": (["/bin/bash", "ASJR_OrderFlow_v1/watchdog.sh", "test-alert"], 15),
        "bridge-start": ([python, "RudraScanner/ResearchBridge/install_bridge.py"], 45),
        "bridge-status": (["systemctl", "is-active", "asjr-research-bridge.service"], 10),
        "uptime": (["uptime"], 10),
        "disk": (["df", "-h", str(root)], 10),
        "git": (["git", "status", "--short", "--untracked-files=no"], 10),
        "version": (["git", "log", "-1", "--format=%h %cs %s"], 10),
        "rvol": ([python, scan, "--rvol-status"], 25),
        "top": ([python, scan, "--top"], 25),
        "ibkr-raw": ([python, scan, "--ibkr-raw"], 25),
        "tests": ([python, scan, "--self-test"], 90),
        "final": ([python, scan, "--final-check"], 90),
        "bot": (["tmux", "has-session", "-t", "trading_bot"], 10),
    }
    entry = commands.get(command)
    if entry is None:
        return "DENIED | Unknown admin operation\n" + HELP
    code, output = _run(entry[0], root, timeout=entry[1])
    if command == "bot":
        if code == 0:
            return "BOT | RUNNING | tmux trading_bot"
        if code == 1:
            return "BOT | STOPPED | tmux trading_bot"
    return "SCOMMAND | %s | exit=%s\n%s" % (
        command.upper(), code, output)


def run_scommand(text, author_id, *, is_admin=False, guild_id=None,
                 channel_id=None, repo_root=REPO_ROOT, allowed_ids=None,
                 allowed_channels=None):
    """Single synchronous handler; run with asyncio.to_thread() on Discord.

    Server-owned predefined operations only. An Administrator role alone
    does NOT grant access; an explicit numeric Discord ID is also required.
    """
    if not _authorized(author_id, is_admin, channel_id, guild_id,
                       allowed_ids=allowed_ids, allowed_channels=allowed_channels):
        return "SCOMMAND | DENIED | Discord admin + user ID required"
    parts = str(text).strip().split()
    if not parts or parts[0].lower() != "!runscommand":
        return "SCOMMAND | UNKNOWN COMMAND"
    if len(parts) > 5 or len(str(text)) > 150:
        return "SCOMMAND | DENIED | Command too long"
    if len(parts) == 1:
        return HELP
    root = Path(repo_root).resolve()
    if not root.is_dir():
        return "SCOMMAND | FAILED | ASJR repo missing"
    LOCK_PATH.parent.mkdir(parents=True, exist_ok=True)
    try:
        with LOCK_PATH.open("a+") as guard:
            try:
                fcntl.flock(guard.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                return "SCOMMAND | BUSY | Another server command is running"
            return _execute([p.lower() for p in parts[1:]], root)
    except Exception as exc:
        return "SCOMMAND | ERROR | %s" % _short(type(exc).__name__)
