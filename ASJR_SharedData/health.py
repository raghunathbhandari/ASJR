"""Sanitized shared import heartbeat and persistent operator holds.

No broker requests, order operations, database modifications or automatic marker clearance.
"""
import asyncio
import json
import logging
import math
import os
import tempfile
import time
from pathlib import Path

LOG=logging.getLogger("orderflow")
ENABLE="enable_shared_import_v2"
PORT_HOLD="shared_import_port_hold"
UNCLEAN="shared_live_writer_unclean"
COVERAGE_HOLD="shared_import_coverage_hold.json"
HEALTH="shared_import_health.json"
MAX_AGE=45
NAME="Shared API Data Import"
ACTION="Inspect shared importer; reconcile coverage and holds before restart"
EVIDENCE={
    "Importer ready","Importer idle or paused","Importer stopped intentionally",
    "Importer heartbeat missing or stale","Importer health evidence invalid",
    "Live persistence fault","Live persistence backlog exceeds threshold",
    "Historical worker stopped","IBKR port change requires operator verification",
    "Unclean live persistence; coverage unverified","Importer not connected",
    "Historical request failure","Importer stopped unexpectedly",
    "Interrupted capture; coverage review required",
}

def atomic_json(path,data):
    path=Path(path)
    with tempfile.NamedTemporaryFile(mode="w",dir=path.parent,prefix=".shared-health-",delete=False) as f:
        tmp=Path(f.name)
        try:
            json.dump(data,f,allow_nan=False)
            f.flush()
            os.fsync(f.fileno())
            os.replace(tmp,path)
            fd=os.open(path.parent,os.O_RDONLY|os.O_DIRECTORY)
            try:os.fsync(fd)
            finally:os.close(fd)
        finally:tmp.unlink(missing_ok=True)

def latch_port(runtime):
    atomic_json(Path(runtime)/PORT_HOLD,{"code":1300,"created":time.time()})

def latch_coverage(runtime,code):
    path=Path(runtime)/COVERAGE_HOLD
    if not path.exists():
        atomic_json(path,{"format":1,"detected":time.time(),"reason":code,"coverage":"unverified"})

def startup_blocked(runtime):
    root=Path(runtime)
    return (root/ENABLE).exists() and any((root/n).exists() for n in (PORT_HOLD,UNCLEAN,COVERAGE_HOLD))

def snapshot(owner,stopped=False,now=None):
    now=time.time() if now is None else now
    writer=owner.import_metrics()
    gap=getattr(owner,"gapfill",None)
    session=getattr(gap,"history_session",None)
    history=session.metrics() if session else {}
    task=getattr(owner,"gap_task",None)
    state=owner.state
    runtime=owner.runtime
    if owner.port_blocked or (runtime/PORT_HOLD).exists():
        status,evidence="FAIL","IBKR port change requires operator verification"
    elif writer.get("status")=="FAIL" or state=="IMPORT ERROR":
        status,evidence="FAIL","Live persistence fault"
    elif (runtime/COVERAGE_HOLD).exists():
        status,evidence="FAIL","Interrupted capture; coverage review required"
    elif stopped:
        status,evidence=("FAIL","Unclean live persistence; coverage unverified") if (runtime/UNCLEAN).exists() else ("SKIP","Importer stopped intentionally")
    elif writer.get("oldest_ms",0)>=2000 or writer.get("pending",0)>=max(1,writer.get("capacity",10000)//2):
        status,evidence="FAIL","Live persistence backlog exceeds threshold"
    elif state=="CONNECTED" and gap is not None and (task is None or task.done()):
        status,evidence="FAIL","Historical worker stopped"
    elif state in ("DEMO","STARTING","CONNECTING"):
        status,evidence="SKIP","Importer idle or paused"
    elif state!="CONNECTED":
        status,evidence="WARN","Importer not connected"
    elif history.get("last_error") not in (None,"cancelled"):
        status,evidence="WARN","Historical request failure"
    elif writer.get("status")=="READY":
        status,evidence="PASS","Importer ready"
    else:
        status,evidence="WARN","Importer idle or paused"
    # Explicit fixed fields only; no symbols, prices, account, raw exception text.
    fields=("accepted","committed","rejected","pending","capacity","oldest_ms","last_commit","last_commit_ms","persistence_p95_ms")
    safe={k:writer[k] for k in fields if type(writer.get(k)) in (int,float) and math.isfinite(writer[k])}
    safe_history={k:history[k] for k in ("connected","busy","connections","requests","next_retry_s","lease_held") if type(history.get(k)) in (int,float,bool)}
    return dict(format=1,ts=now,status=status,evidence=evidence,writer=safe,history=safe_history)

def publish(owner,stopped=False):
    atomic_json(owner.runtime/HEALTH,snapshot(owner,stopped))

async def heartbeat(owner):
    while True:
        try:publish(owner)
        except OSError:LOG.error("SHARED IMPORT | health heartbeat write failed")
        await asyncio.sleep(5)

def row(runtime,held=False,now=None):
    root=Path(runtime)
    now=time.time() if now is None else now
    def result(status,evidence):return dict(name=NAME,status=status,evidence=evidence,action=ACTION if status in ("WARN","FAIL","UNKNOWN") else "")
    if not (root/ENABLE).exists():return None
    if (root/PORT_HOLD).exists():return result("FAIL","IBKR port change requires operator verification")
    if (root/COVERAGE_HOLD).exists():return result("FAIL","Interrupted capture; coverage review required")
    try:
        with (root/HEALTH).open() as f:raw=f.read(16385)
        if len(raw)>16384:raise ValueError("oversize")
        data=json.loads(raw)
        ts=data.get("ts")
        if data.get("format")!=1 or type(ts) not in (int,float) or not math.isfinite(ts) or data.get("status") not in ("PASS","WARN","FAIL","SKIP") or data.get("evidence") not in EVIDENCE:raise ValueError("invalid")
    except FileNotFoundError:
        if (root/UNCLEAN).exists():return result("FAIL","Unclean live persistence; coverage unverified")
        return result("SKIP","Importer stopped intentionally") if held else result("FAIL","Importer heartbeat missing or stale")
    except (OSError,ValueError,TypeError,AttributeError):
        return result("FAIL","Importer health evidence invalid")
    if not -5<=now-ts<=MAX_AGE:
        if (root/UNCLEAN).exists():return result("FAIL","Unclean live persistence; coverage unverified")
        return result("SKIP","Importer stopped intentionally") if held else result("FAIL","Importer heartbeat missing or stale")
    if data["evidence"]=="Importer stopped intentionally" and not held:
        return result("FAIL","Importer stopped unexpectedly")
    return result(data["status"],data["evidence"])
