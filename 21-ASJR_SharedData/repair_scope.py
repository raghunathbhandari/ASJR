"""Explicit, bounded recovery evidence acquisition using the existing history owner.

A private reviewed scope binds to the exact persistent coverage hold. No new
broker client, no raw mutation, no automatic coverage certification or clearance.
"""
from datetime import datetime
import hashlib
import json
import math
import re
from pathlib import Path
from zoneinfo import ZoneInfo
from .engine import Flow,day_et
from .health import COVERAGE_HOLD,UNCLEAN
from .futuresfeed import trade_day

SCOPE="shared_import_repair_scope.json"
ET=ZoneInfo("America/New_York")
MAX_BYTES=16384
MAX_MINUTES=1440

def private_bytes(path):
    if path.is_symlink() or not path.is_file() or path.stat().st_mode&0o077:
        raise ValueError("Private regular recovery evidence required")
    with path.open("rb") as stream:raw=stream.read(MAX_BYTES+1)
    if not raw or len(raw)>MAX_BYTES:raise ValueError("Recovery evidence size invalid")
    return raw

def load_scope(runtime,now):
    if runtime is None:return ()
    root=Path(runtime)
    path=root/SCOPE
    if not path.exists() and not path.is_symlink():return ()
    scope,hold=read_evidence(root,stopped=False)
    return parse_scope(scope,hold,now)

def read_evidence(runtime,stopped=False):
    root=Path(runtime);scope=private_bytes(root/SCOPE)
    data=json.loads(scope)
    if not isinstance(data,dict):raise ValueError('Invalid repair scope')
    source=data.get('hold_source','coverage')
    if source=='coverage':marker=COVERAGE_HOLD
    elif source=='unclean' and stopped:marker=UNCLEAN
    else:raise ValueError('Unclean recovery requires stopped owner')
    return scope,private_bytes(root/marker)

def parse_scope(raw,hold,now):
    data=json.loads(raw)
    if not isinstance(data,dict) or data.get("format")!=1 or data.get("reviewed") is not True:
        raise ValueError("Reviewed repair scope required")
    if data.get("hold_sha256")!=hashlib.sha256(hold).hexdigest():
        raise ValueError("Repair scope does not match current hold")
    ranges=data.get("ranges")
    if not isinstance(ranges,list) or not 1<=len(ranges)<=16:
        raise ValueError("Repair scope range count invalid")
    seen=set();out=[]
    for entry in ranges:
        if not isinstance(entry,dict):raise ValueError("Repair range invalid")
        key,day,start,stop=(entry.get(k) for k in ("key","day","start","stop"))
        if not isinstance(key,str) or not re.fullmatch(r"(?:[A-Z][A-Z0-9.]{0,9}|FUT:(?:MES|MNQ):[1-9][0-9]{0,15})",key):
            raise ValueError("Unsupported repair route or contract")
        if not isinstance(day,str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}",day):
            raise ValueError("Repair session invalid")
        if type(start) is not int or type(stop) is not int or start%60 or stop%60 or not 0<stop-start<=86400 or stop>now:
            raise ValueError("Only bounded closed-minute ranges allowed")
        future=key.startswith("FUT:")
        for minute in range(start,stop,60):
            if (trade_day(minute) if future else day_et(minute))!=day:
                raise ValueError("Repair range crosses session")
            if not future and not 4<=datetime.fromtimestamp(minute,ET).hour<20:
                raise ValueError("Unsupported equity overnight repair")
            token=(key,minute)
            if token in seen:raise ValueError("Overlapping repair ranges")
            seen.add(token)
            if len(seen)>MAX_MINUTES:raise ValueError("Repair scope exceeds total minute limit")
        out.append((key,day,start,stop))
    return tuple(out)

def official_rows(db,key,day,start,stop):
    if key.startswith("FUT:"):
        rows=db.execute("SELECT ts,volume FROM future_bars WHERE storage_key=? AND ts>=? AND ts<?",(key,start,stop))
        volumes=dict(rows)
    else:
        volumes=dict(db.execute("SELECT ts,volume FROM candle_backfill WHERE symbol=? AND day=? AND ts>=? AND ts<?",(key,day,start,stop)))
        volumes.update(db.execute("SELECT ts,volume FROM reference_bars WHERE symbol=? AND day=? AND ts>=? AND ts<?",(key,day,start,stop)))
    return {ts:{"volume":v} for ts,v in volumes.items() if type(ts) is int and ts%60==0 and type(v) in (int,float) and math.isfinite(v) and v>0}

def next_repair(tickfill,active,scopes,now):
    # A synthetic session object is for scheduling only. The live Flow is never
    # changed; the ordinary merge still retains captured-minute precedence.
    for item in active:
        symbol,contract,flow,future,key=item
        if getattr(contract,"symbol",None)!=symbol:continue
        if future:
            if key!=f"FUT:{symbol}:{getattr(contract,'conId',None)}" or getattr(contract,"secType",None)!="FUT":continue
        elif getattr(contract,"secType",None)!="STK" or getattr(contract,"exchange",None)!="SMART":continue
        for storage,day,start,stop in scopes:
            if storage!=key:continue
            base=Flow(flow.bin_cents,flow.big_size,day=day,day_fn=trade_day if future else day_et)
            rows=official_rows(tickfill.db,key,day,start,stop)
            starts=tickfill.schedule(key,base,rows,now=now,futures=future,historical=not future)
            tickfill.build(key,base,starts)
            job=tickfill.next_job(key,base,rows,futures=future,historical=not future,scheduled_starts=starts)
            if job is not None:return item+("tick",job)
    return None
