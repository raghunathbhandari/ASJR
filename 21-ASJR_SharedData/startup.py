"""Opt-in shared importer selection; no automatic activation or marker changes.

Production main calls this before starting uvicorn. The lock is held across
the whole runtime; the pre-existing unmodified deployment must first stop.
"""
from contextlib import contextmanager
from pathlib import Path
import fcntl
import json
import math
import re
import subprocess
import time
from .health import ENABLE,PORT_HOLD,UNCLEAN,COVERAGE_HOLD
from .reviewed_repair import REVIEWED

APPROVAL="shared_import_pilot_approval.json"
RECOVERY_APPROVAL="shared_import_recovery_approval.json"
LOCK="shared_import_owner.lock"
REQUIRED=("old_bot_stopped","history_stopped","execution_reconciled","backup_verified",
          "release_ci_passed","coverage_reviewed","no_maintenance","watchdog_wiring_ready",
          "operator_approval")

def legacy_fenced(runtime):
    root=Path(runtime)
    return any((root/name).exists() for name in (ENABLE,APPROVAL,RECOVERY_APPROVAL,PORT_HOLD,UNCLEAN,COVERAGE_HOLD,REVIEWED))

@contextmanager
def owner_lease(runtime):
    with (Path(runtime)/LOCK).open("a") as f:
        try:fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError as exc:raise RuntimeError("OrderFlow importer already owns runtime") from exc
        yield

def checked_commit():
    root=Path(__file__).resolve().parent.parent
    commit=subprocess.run(["git","rev-parse","HEAD"],cwd=root,check=True,capture_output=True,text=True,timeout=5).stdout.strip()
    if not re.fullmatch(r"[0-9a-f]{40}",commit):raise RuntimeError("Deployment commit not verified")
    dirty=subprocess.run(["git","status","--porcelain","--untracked-files=no"],cwd=root,check=True,capture_output=True,text=True,timeout=5).stdout
    if dirty.strip():raise RuntimeError("Deployment source modified")
    return commit

def capture_only_hold(runtime):
    """Recognized socket interruptions may remain pending during PAPER UAT.
    Never clear the evidence or interpret it as proof of historical coverage.
    Malformed/unknown/persistence/port incidents retain the original hard gate.
    """
    path=Path(runtime)/COVERAGE_HOLD
    try:
        if not path.is_file() or path.is_symlink():return False
        with path.open() as stream:raw=stream.read(16385)
        if len(raw)>16384:return False
        data=json.loads(raw)
        if not isinstance(data,dict) or data.get("format")!=1 or data.get("coverage")!="unverified" or data.get("event_overflow") or data.get("legacy_scope_unknown"):return False
        events=data.get("events")
        if not isinstance(events,list) or not 1<=len(events)<=32:return False
        for event in events:
            if not isinstance(event,dict) or event.get("reason") not in ("socket_interrupted",1100,1101):return False
            stamp=event.get("detected")
            if type(stamp) not in (int,float) or not math.isfinite(stamp):return False
            affected=event.get("affected")
            if not isinstance(affected,list) or not 1<=len(affected)<=2:return False
            for item in affected:
                if not isinstance(item,dict) or not isinstance(item.get("storage_key"),str) or not item["storage_key"]:return False
                for kind in ("quote","trade"):
                    key="last_accepted_"+kind
                    if key not in item:return False
                    last=item[key]
                    if last is not None and (type(last) is not int or last>stamp or last<0):return False
        return True
    except (OSError,ValueError,TypeError):return False

def select(runtime,commit=None,now=None):
    root=Path(runtime)
    if any((root/n).exists() for n in (PORT_HOLD,UNCLEAN)):
        raise RuntimeError("Import recovery hold; no automatic startup or rollback")
    if (root/RECOVERY_APPROVAL).exists():raise RuntimeError('Recovery approval still present; archive after reviewed stop')
    if not (root/ENABLE).exists():
        if (root/COVERAGE_HOLD).exists():raise RuntimeError("Import recovery hold; no legacy fallback")
        if (root/APPROVAL).exists() or (root/REVIEWED).exists():raise RuntimeError("Shared approval or reviewed repair present; reviewed rollback required")
        return False
    if not (root.parent/"watchdog_hold").is_file():raise RuntimeError("Hold existing watchdog before manual pilot start")
    if not (root/"ticks.sqlite").is_file():raise RuntimeError("Existing database required")
    approval=root/APPROVAL
    if approval.is_symlink() or not approval.is_file() or approval.stat().st_mode&0o077:
        raise RuntimeError("Private reviewed pilot approval required")
    with approval.open() as f:raw=f.read(16385)
    if len(raw)>16384:raise RuntimeError("Pilot approval invalid")
    data=json.loads(raw)
    if not isinstance(data,dict) or data.get("mode") not in ("READ_ONLY","PAPER") or any(data.get(k) is not True for k in REQUIRED):
        raise RuntimeError("Pilot evidence missing")
    paper=(root/"enable_mckv2_paper_execution").is_file()
    if paper!=(data["mode"]=="PAPER"):raise RuntimeError("PAPER marker and approved mode must match")
    if paper and not (root/"multi_ticker_registry.json").is_file():raise RuntimeError("Explicit ticker registry required for PAPER pilot")
    if (root/COVERAGE_HOLD).exists() and not (paper and data.get("shared_restart") is True and capture_only_hold(root)):
        raise RuntimeError("Import recovery hold; no automatic startup or rollback")
    actual=checked_commit() if commit is None else commit
    if data.get("commit")!=actual or not re.fullmatch(r"[0-9a-f]{40}",actual):
        raise RuntimeError("Pilot approval does not match deployment")
    now=time.time() if now is None else now
    stopped=data.get("last_history_stopped_epoch")
    approved=data.get("approved_epoch")
    if any(type(x) not in (int,float) or not math.isfinite(x) for x in (stopped,approved)) or not 0<=now-approved<=900:
        raise RuntimeError("Fresh approval not verified")
    cooldown=600
    if data.get("shared_restart") is True:
        if data["mode"]!="PAPER":raise RuntimeError("Routine restart is PAPER only")
        # Existing shared owner recorded every history request before sending.
        # Its durable deadline survives restart; never reset the history budget.
        from .history_session import pacing_deadline
        pacing_deadline(root,now,required=True)
        cooldown=60
    if now-stopped<cooldown:
        raise RuntimeError("Owner cooldown not verified")
    # A cooperative legacy manual worker must check the fence under this lease.
    from .december_ohlcv import HISTORY_LOCK
    lease=root/HISTORY_LOCK
    if not lease.is_file():raise RuntimeError("Historical lease not verified")
    with lease.open("a") as f:
        try:fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError as exc:raise RuntimeError("Historical owner still active") from exc
    return True
