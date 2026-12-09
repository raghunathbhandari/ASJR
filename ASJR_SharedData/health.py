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
    "Capture resumed; historical gap unverified",
    "Secondary candle persistence fault","Secondary candle import degraded",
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

def latch_coverage(runtime,code,affected=(),now=None):
    # Private bounded incident history. A distinct incident invalidates any
    # prior scope/approval hash; never replace corrupt evidence or clear holds.
    path=Path(runtime)/COVERAGE_HOLD
    now=time.time() if now is None else now
    event=dict(detected=now,reason=code,affected=list(affected))
    if path.exists():
        try:
            with path.open() as stream:raw=stream.read(16385)
            data=json.loads(raw)
            if len(raw)>16384 or not isinstance(data,dict) or data.get("format")!=1:
                raise ValueError("Invalid coverage hold")
            events=data.get("events",[])
            if not isinstance(events,list) or len(events)>32 or any(not isinstance(x,dict) for x in events):
                raise ValueError("Invalid coverage events")
        except (OSError,ValueError,TypeError) as exc:
            raise OSError("Existing coverage hold cannot be safely extended") from exc
        if events:
            last=events[-1]
            if (last.get("reason")==code and last.get("affected")==event["affected"]
                    and type(last.get("detected")) in (int,float) and 0<=now-last["detected"]<=1):
                return
        else:data["legacy_scope_unknown"]=True
        if len(events)>=32:
            # Invalidate the scope again on each distinct overflow event. Do
            # not silently discard the fact that further incidents occurred.
            data["event_overflow"]=True
            data["last_overflow_epoch"]=now
            data["last_overflow_event"]=event
        else:
            events.append(event)
            data["events"]=events
    else:data={"format":1,"detected":now,"reason":code,"coverage":"unverified","events":[event]}
    atomic_json(path,data)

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
    multi=getattr(owner,"multi",None)
    candle=multi.metrics() if multi is not None else {}
    if status not in ("FAIL","SKIP") and candle.get("write_fault"):
        status,evidence="FAIL","Secondary candle persistence fault"
    elif status=="PASS" and any(candle.get(k) for k in ("registry_error","calendar_pending","stale_open","errors","recovery_windows")):
        status,evidence="WARN","Secondary candle import degraded"
    if status=="PASS" and (runtime/"shared_import_capture_gap_notice.json").is_file():
        status,evidence="WARN","Capture resumed; historical gap unverified"
    safe_candle={k:candle[k] for k in ("configured","active","pending_rows","recovery_windows","dropped","invalid","stored","write_fault","calendar_pending","stale_open","errors","registry_error") if type(candle.get(k)) in (int,bool)}
    # Explicit fixed fields only; no symbols, prices, account, raw exception text.
    fields=("accepted","committed","rejected","pending","capacity","oldest_ms","last_commit","last_commit_ms","persistence_p95_ms")
    safe={k:writer[k] for k in fields if type(writer.get(k)) in (int,float) and math.isfinite(writer[k])}
    safe_history={k:history[k] for k in ("connected","busy","connections","requests","next_retry_s","lease_held") if type(history.get(k)) in (int,float,bool)}
    processing=getattr(gap,"processing_metrics",lambda:{})()
    fields=("scheduler_p95_ms","scheduler_max_ms","scheduler_samples","tick_save_p95_ms","tick_build_p95_ms","tick_save_samples","tick_build_samples")
    safe_processing={k:processing[k] for k in fields if type(processing.get(k)) in (int,float) and math.isfinite(processing[k])}
    wake=getattr(owner,"health_wake_lag_ms",None)
    if type(wake) in (int,float) and math.isfinite(wake):safe_processing["health_wake_lag_ms"]=wake
    return dict(format=1,ts=now,status=status,evidence=evidence,writer=safe,history=safe_history,history_processing=safe_processing,candle=safe_candle)

def publish(owner,stopped=False):
    atomic_json(owner.runtime/HEALTH,snapshot(owner,stopped))

async def heartbeat(owner):
    due=time.monotonic()
    while True:
        owner.health_wake_lag_ms=round(max(0.,time.monotonic()-due)*1000,2)
        try:
            from .recovered_capture import auto_recover
            if auto_recover(owner):LOG.warning("SHARED IMPORT | capture resumed; historical gap unverified; evidence archived")
            publish(owner)
        except OSError:LOG.error("SHARED IMPORT | health heartbeat write failed")
        due=time.monotonic()+5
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
