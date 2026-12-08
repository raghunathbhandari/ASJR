"""Explicit stopped-owner historical evidence recovery, never normal startup.

No new daemon, live data or execution client; one read-only history session,
existing SQLite/checkpoints and durable pacing. Never clears a hold or approval.
"""
import argparse
import asyncio
import hashlib
import json
import math
import os
import sqlite3
import subprocess
import time
from datetime import datetime,timezone
from pathlib import Path
from .engine import Flow,day_et
from .futuresfeed import trade_day
from .health import ENABLE,PORT_HOLD
from .startup import owner_lease,checked_commit,RECOVERY_APPROVAL
from .december_ohlcv import HISTORY_LOCK,RUNTIME
from .repair_scope import private_bytes,read_evidence,parse_scope
from .history_session import HistorySession,HistoryDeferred
from .tickbackfill import TickBackfill,WINDOW
from .maintenance import active as maintenance
from .resource_guard import GUARD

REQUIRED=("old_bot_stopped","history_stopped","execution_reconciled","backup_verified",
          "coverage_scope_reviewed","no_maintenance","operator_approval")
SESSIONS={"orderflow_bot","orderflow_probe","orderflow_history_download","orderflow_history_view","trading_bot"}
def sha(raw):return hashlib.sha256(raw).hexdigest()

def approval_for(runtime,now=None,commit=None):
    root=Path(runtime);now=time.time() if now is None else now
    if not (root/"ticks.sqlite").is_file() or not (root/HISTORY_LOCK).is_file():
        raise ValueError("Existing database and historical lease required")
    if not (root/ENABLE).is_file() or not (root.parent/"watchdog_hold").is_file():
        raise ValueError("Shared ownership marker and watchdog hold required")
    if (root/PORT_HOLD).exists() or (root/"enable_mckv2_paper_execution").exists():
        raise ValueError("Port or execution hold prevents recovery")
    raw=private_bytes(root/RECOVERY_APPROVAL);data=json.loads(raw)
    if not isinstance(data,dict) or data.get("format")!=1 or data.get("mode")!="HISTORY_RECOVERY_ONLY" or any(data.get(k) is not True for k in REQUIRED):
        raise ValueError("Stopped-owner recovery approval required")
    if data.get("commit")!=(checked_commit() if commit is None else commit):
        raise ValueError("Recovery approval does not match commit")
    approved,stopped=data.get("approved_epoch"),data.get("last_history_stopped_epoch")
    if any(type(x) not in (int,float) or not math.isfinite(x) for x in (approved,stopped)) or not 0<=now-approved<=900 or not 600<=now-stopped:
        raise ValueError("Recovery approval or pacing handoff expired")
    scope,hold=read_evidence(root,stopped=True)
    if data.get("scope_sha256")!=sha(scope) or data.get("hold_sha256")!=sha(hold):
        raise ValueError("Recovery scope/hold changed")
    ranges=parse_scope(scope,hold,now)
    budget=data.get("max_requests")
    specs=data.get("instruments")
    keys={r[0] for r in ranges}
    if type(budget) is not int or not 1<=budget<=20 or not isinstance(specs,dict) or set(specs)!=keys:
        raise ValueError("Recovery request budget/instrument scope invalid")
    for key,spec in specs.items():
        if not isinstance(spec,dict):raise ValueError("Invalid recovery instrument")
        con,bin_cents,big=(spec.get(k) for k in ("conId","bin_cents","big_size"))
        if (type(con) is not int or con<=0 or type(bin_cents) is not int or bin_cents<=0
                or type(big) not in (int,float) or not math.isfinite(big) or big<=0):
            raise ValueError("Exact contract and footprint settings required")
        if key.startswith("FUT:") and con!=int(key.rsplit(":",1)[1]):
            raise ValueError("Futures recovery contract mismatch")
    return dict(digest=sha(raw),ranges=ranges,specs=specs,budget=budget,commit=data["commit"])

def stopped_locally():
    # Supplemental checks only, never a substitute for positive broker evidence.
    ports=subprocess.run(["ss","-H","-ltn"],capture_output=True,text=True,timeout=5,check=True).stdout
    for line in ports.splitlines():
        fields=line.split()
        if len(fields)>=4 and fields[3].rsplit(":",1)[-1] in ("8765","8766","8767"):return False
    tmux=subprocess.run(["tmux","list-sessions","-F","#{session_name}"],capture_output=True,text=True,timeout=5)
    if tmux.returncode==0:
        if set(tmux.stdout.splitlines())&SESSIONS:return False
    elif not any(x in tmux.stderr.lower() for x in ("no server running","failed to connect to server","error connecting to")):
        return False
    unit=subprocess.run(["systemctl","show","-p","ActiveState","--value","asjr-orderflow-v1.service"],capture_output=True,text=True,timeout=5)
    return unit.returncode==0 and unit.stdout.strip() in ("inactive","failed")

def official(db,key,day,start,stop):
    fields="ts,open,high,low,close,volume"
    if key.startswith("FUT:"):
        return dict((r[0],r[1:]) for r in db.execute(f"SELECT {fields} FROM future_bars WHERE storage_key=? AND ts>=? AND ts<?",(key,start,stop)))
    args=(key,day,start,stop)
    rows=dict((r[0],r[1:]) for r in db.execute(f"SELECT {fields} FROM candle_backfill WHERE symbol=? AND day=? AND ts>=? AND ts<?",args))
    rows.update((r[0],r[1:]) for r in db.execute(f"SELECT {fields} FROM reference_bars WHERE symbol=? AND day=? AND ts>=? AND ts<?",args))
    return rows

def valid_bar(row):
    return len(row)==5 and all(type(x) in (int,float) and math.isfinite(x) for x in row) and 0<row[2]<=min(row[0],row[3])<=max(row[0],row[3])<=row[1] and row[4]>=0

def save_official(db,key,day,start,stop,bars,missing):
    rows=[]
    for bar in bars:
        if not isinstance(bar.date,datetime) or bar.date.tzinfo is None:continue
        ts=int(bar.date.timestamp())
        if ts not in missing or ts%60 or not start<=ts<stop:continue
        values=tuple(float(getattr(bar,k)) for k in ("open","high","low","close","volume"))
        if not valid_bar(values):continue
        rows.append((key,ts,*values) if key.startswith("FUT:") else (key,day,ts,*values))
    with db:
        if key.startswith("FUT:"):
            db.executemany("INSERT OR IGNORE INTO future_bars VALUES(?,?,?,?,?,?,?)",rows)
        else:
            db.executemany("INSERT OR IGNORE INTO candle_backfill VALUES(?,?,?,?,?,?,?,?)",rows)
    return len(rows)

def contract_matches(contract,key,con):
    if getattr(contract,"conId",None)!=con or getattr(contract,"currency",None)!="USD":return False
    if key.startswith("FUT:"):
        return getattr(contract,"secType",None)=="FUT" and getattr(contract,"symbol",None)==key.split(":")[1] and getattr(contract,"exchange",None)=="CME"
    return getattr(contract,"secType",None)=="STK" and getattr(contract,"symbol",None)==key and getattr(contract,"exchange",None)=="SMART"

async def recover(db,session,approval,contract_factory,now=None,sleep=asyncio.sleep):
    now=time.time() if now is None else now
    tickfill=TickBackfill(db)
    contracts={};review_minutes=0;zero_minutes=0
    def result(status,reason):
        return dict(status=status,reason=reason,requests=session.calls,review_minutes=review_minutes,zero_volume_minutes=zero_minutes,
                    raw_ticks_modified=False,marker_cleared=False,coverage_certified=False)
    async def ready():
        if session.calls>=approval["budget"] or not session.allowed():return False
        delay=session.delay()
        if delay>30:return False
        if delay:await sleep(delay+.01)
        return await session.ensure()
    try:
        for key,day,start,stop in approval["ranges"]:
            spec=approval["specs"][key];con=spec["conId"]
            if key not in contracts:
                if not await ready():return result("DEFERRED","Guard, pacing, lease or request budget")
                qualified=await asyncio.wait_for(session.qualifyContractsAsync(contract_factory(key,con)),20)
                if len(qualified)!=1 or not contract_matches(qualified[0],key,con):
                    return result("BLOCKED","Exact contract qualification failed")
                contracts[key]=qualified[0]
            contract=contracts[key]
            candles=official(db,key,day,start,stop)
            missing=set(range(start,stop,60))-set(candles)
            if missing:
                if not await ready():return result("DEFERRED","Guard, pacing, lease or request budget")
                bars=await session.reqHistoricalDataAsync(contract,endDateTime=datetime.fromtimestamp(stop,timezone.utc),
                    durationStr="1 D",barSizeSetting="1 min",whatToShow="TRADES",useRTH=False,formatDate=2,keepUpToDate=False,timeout=25)
                if not session.allowed():return result("DEFERRED","Recovery approval or guard changed")
                save_official(db,key,day,start,stop,bars,missing)
                candles=official(db,key,day,start,stop)
            if set(candles)!=set(range(start,stop,60)) or any(not valid_bar(row) for row in candles.values()):
                return result("BLOCKED","Missing or invalid official OHLCV; no coverage claim")
            future=key.startswith("FUT:")
            flow=Flow(spec["bin_cents"],spec["big_size"],day=day,day_fn=trade_day if future else day_et)
            positive={ts:{"volume":row[4]} for ts,row in candles.items() if row[4]>0}
            zero_minutes+=len(candles)-len(positive)
            starts=tickfill.schedule(key,flow,positive,now=now,futures=future,historical=not future)
            if set(starts)!={ts//WINDOW*WINDOW for ts in positive}:return result("DEFERRED","Historical window not closed")
            while starts:
                if not session.allowed():return result("DEFERRED","Recovery approval or guard changed")
                tickfill.build(key,flow,starts)
                job=tickfill.next_job(key,flow,positive,futures=future,historical=not future,scheduled_starts=starts)
                if job is None:break
                if not await ready():return result("DEFERRED","Guard, pacing, lease or request budget")
                _,_,_,kind,cursor=job
                page=await asyncio.wait_for(session.reqHistoricalTicksAsync(contract,datetime.fromtimestamp(cursor,timezone.utc),"",1000,kind,False,False),45)
                if not session.allowed():return result("DEFERRED","Recovery approval or guard changed")
                if not tickfill.save_page(job,page):return result("BLOCKED","Empty or non-advancing historical page")
            available=tickfill.ready(key,flow)
            if any(ts not in available for ts in positive):return result("BLOCKED","Both historical streams and built minutes required")
            review_minutes+=len(positive)
        return result("REVIEW_REQUIRED","Evidence collected; independently verify OHLCV, projections and all affected streams")
    except HistoryDeferred:
        return result("DEFERRED","Historical pacing or resource guard")
    except (sqlite3.Error,TimeoutError,ConnectionError,OSError,RuntimeError,ValueError):
        if db.in_transaction:db.rollback()
        return result("BLOCKED","Historical recovery failed; inspect private local evidence")

async def run(runtime):
    root=Path(runtime)
    with owner_lease(root):
        commit=checked_commit()
        initial=approval_for(root,commit=commit)
        if not stopped_locally():raise RuntimeError("Local owner stop not verified")
        if os.getenv("OF_IB_HOST","127.0.0.1")!="127.0.0.1" or os.getenv("OF_IB_PORT","4002")!="4002" or os.getenv("OF_BACKFILL_CLIENT_ID","184")!="184":
            raise ValueError("Recovery requires existing paper Gateway and history owner 184")
        def allowed():
            try:
                return (approval_for(root,commit=commit)["digest"]==initial["digest"] and not maintenance() and not GUARD.sample() and stopped_locally())
            except (OSError,ValueError,RuntimeError,subprocess.SubprocessError):return False
        from ib_insync import IB,Contract
        def factory(key,con):
            future=key.startswith("FUT:")
            return Contract(conId=con,secType="FUT" if future else "STK",exchange="CME" if future else "SMART",currency="USD",includeExpired=future)
        db=sqlite3.connect(root/"ticks.sqlite",timeout=.1)
        session=HistorySession(root,IB,allowed)
        try:
            if db.execute("PRAGMA journal_mode").fetchone()[0].lower()!="wal":raise ValueError("Existing WAL database required")
            return await recover(db,session,initial,factory)
        finally:
            try:session.close()
            finally:db.close()

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runtime",required=True)
    args=parser.parse_args()
    if Path(args.runtime).resolve()!=RUNTIME.resolve():raise SystemExit("Only existing private live runtime is supported")
    result=asyncio.run(run(RUNTIME))
    print(json.dumps(result,allow_nan=False))
    return 0 if result["status"]=="REVIEW_REQUIRED" else 1

if __name__=="__main__":raise SystemExit(main())
