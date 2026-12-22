"""PAPER-only recovery of short transient capture incidents.

Archive exact original hold with committed recovery evidence. This does NOT
certify historical coverage or edit ticks. Persistent data-loss warnings stay
visible; hard incidents and invalid evidence remain blocking.
"""
import hashlib
import json
import math
import os
import sqlite3
import time
from pathlib import Path
from .health import COVERAGE_HOLD, PORT_HOLD, atomic_json

NOTICE="shared_import_capture_gap_notice.json"
WARNING="Capture resumed; historical gap unverified"
MAX_OUTAGE=120
TRANSIENT={"socket_interrupted",1100,1101}

def recovered(root,now=None):
    root=Path(root)
    now=time.time() if now is None else now
    if not (root/"enable_mckv2_paper_execution").is_file() or (root/PORT_HOLD).exists():
        raise ValueError("PAPER transient recovery only")
    path=root/COVERAGE_HOLD
    if not path.is_file() or path.is_symlink():raise ValueError("No valid capture hold")
    raw=path.read_bytes()
    if len(raw)>16384:raise ValueError("Capture hold oversized")
    hold=json.loads(raw)
    if not isinstance(hold,dict):raise ValueError("Invalid capture hold")
    events=hold.get("events")
    if (hold.get("format")!=1 or hold.get("event_overflow") or hold.get("legacy_scope_unknown")
        or not isinstance(events,list) or not 1<=len(events)<=32):
        raise ValueError("Capture scope is not bounded")
    scope={}
    for event in events:
        if not isinstance(event,dict):raise ValueError("Invalid incident")
        stamp=event.get("detected")
        if event.get("reason") not in TRANSIENT or type(stamp) not in (int,float) or not math.isfinite(stamp) or stamp>now:
            raise ValueError("Non-transient capture incident")
        affected=event.get("affected")
        if not isinstance(affected,list) or not 1<=len(affected)<=2:raise ValueError("Unknown capture scope")
        for item in affected:
            if not isinstance(item,dict):raise ValueError("Invalid affected stream")
            key=item.get("storage_key")
            if not isinstance(key,str) or not key:raise ValueError("Unknown storage key")
            for kind in ("quote","trade"):
                last=item.get("last_accepted_"+kind)
                if type(last) is not int or not 0<=stamp-last<=MAX_OUTAGE:raise ValueError("Previous capture freshness unverified")
                old=scope.get((key,kind))
                scope[key,kind]=(min(old[0],last),max(old[1],stamp)) if old else (last,stamp)
    marker=root/"shared_live_writer_unclean"
    # While online, bind evidence to the current writer, never old/history rows.
    run=json.loads(marker.read_text()).get("run_id")
    if type(run) is not int:raise ValueError("Active writer identity unavailable")
    db=sqlite3.connect((root/"ticks.sqlite").resolve().as_uri()+"?mode=ro",uri=True,timeout=.1)
    evidence=[]
    try:
        for (key,kind),(last,stamp) in sorted(scope.items()):
            first=db.execute("SELECT min(received) FROM ticks WHERE symbol=? AND kind=? AND ts>=? AND ts<? AND run_id=? AND received>? AND received<=?",
                             (key,kind,int(stamp),int(stamp)+MAX_OUTAGE+1,run,stamp,stamp+MAX_OUTAGE)).fetchone()[0]
            newest=db.execute("SELECT max(received) FROM ticks WHERE symbol=? AND kind=? AND ts>=? AND ts<=? AND run_id=?",
                              (key,kind,int(now)-30,int(now)+1,run)).fetchone()[0]
            if first is None or newest is None or not 0<=now-newest<=30:raise ValueError("Fresh committed recovery not yet confirmed: "+key+" "+kind)
            evidence.append(dict(storage_key=key,kind=kind,last_accepted=last,first_committed_after_event=first,last_committed=newest))
    finally:db.close()
    return dict(sha256=hashlib.sha256(raw).hexdigest(),hold=hold,original_hold_utf8=raw.decode("utf-8"),recovery=evidence,reviewed_epoch=now,
                historical_coverage="unverified",writer_run=run)

def archive(root,proof):
    """Call with the current owner or after a clean stopped-owner backup."""
    root=Path(root)
    path=root/COVERAGE_HOLD
    raw=path.read_bytes()
    digest=hashlib.sha256(raw).hexdigest()
    if digest!=proof["sha256"] or proof.get("original_hold_utf8")!=raw.decode("utf-8"):raise ValueError("New capture incident; review again")
    dest=root/("shared_import_capture_gap_"+digest+".json")
    if dest.exists():
        old=json.loads(dest.read_text())
        if old.get("sha256")!=digest or hashlib.sha256(old.get("original_hold_utf8","").encode("utf-8")).hexdigest()!=digest:raise ValueError("Existing capture archive differs")
    else:atomic_json(dest,proof)
    # Notice must be durable before releasing the blocking incident.
    atomic_json(root/NOTICE,dict(format=1,latest_archive=dest.name,warning=WARNING,
                                historical_coverage="unverified"))
    path.unlink()
    fd=os.open(root,os.O_RDONLY|os.O_DIRECTORY)
    try:os.fsync(fd)
    finally:os.close(fd)
    return dest.name

def auto_recover(owner):
    root=owner.runtime
    if not (root/COVERAGE_HOLD).exists() or owner.state!="CONNECTED" or owner.port_blocked or owner.errors:
        return False
    if owner.import_metrics().get("status")!="READY":return False
    # Require both subscriptions and fresh live trade/quote on each desired stream.
    clock=time.monotonic()
    for s in owner.desired():
        last=owner.last_trade.get(s);q=owner.quotes.get(s)
        if len(owner.active.get(s,(None,[]))[1])<2 or last is None or q is None or not 0<=clock-last<=30 or not 0<=clock-q[3]<=15:return False
    try:
        proof=recovered(root)
        archive(root,proof)
        return True
    except (OSError,ValueError,TypeError,KeyError,sqlite3.Error):
        return False
