"""Manual December 1-6 OHLCV seed through the normal serial history worker."""
import asyncio
import fcntl
import os
from contextlib import closing
from copy import copy
from datetime import datetime, timezone
import logging
import math
from pathlib import Path
import sqlite3
import sys
import time
from .referencefill import clock, schedule_sessions, ReferenceFill
from .futuresfeed import ranges, resolve
from .engine import day_et

LOG=logging.getLogger("orderflow")
SYMBOLS=("COHR","MES","MNQ")
START="2026-12-01"
TICK_START="2026-12-07"
RUNTIME=Path("/root/trading/ASJR_OrderFlow_runtime/live")
MARKER="december_ohlcv_request"
HISTORY_LOCK="historical_import.lock"

def allowed(c,s):
    return s in SYMBOLS and c.enabled.get(s,False) and bool(c.futures.get(s,False))==(s!="COHR")

def floor_for(symbol,runtime):
    return TICK_START if runtime is not None and symbol in SYMBOLS else None

def windows(symbol,sessions):
    out=[]
    for day,a,b in sessions:
        if not START<=day<TICK_START:continue
        if symbol=="COHR":
            segments=(("rth",a,b),("pre",clock(day,4),a),("post",b,clock(day,20)))
        else:
            segments=(("future",a,b),)
        for kind,lo,hi in segments:
            if lo<hi:out.append((symbol,kind,day,lo,hi))
    return list(dict.fromkeys(out))

class DecemberCandles:
    def __init__(self,db,runtime=None):
        self.db=db
        self.runtime=Path(runtime) if runtime is not None else None
        self.initialized=False
        self.seed_contracts={}
        self.history_contracts={}

    def initialize(self):
        if self.runtime is None or not (self.runtime/MARKER).is_file():return False
        if self.initialized:return True
        with self.db:
            self.db.execute("""CREATE TABLE IF NOT EXISTS december_ohlcv_jobs(
                symbol TEXT, kind TEXT, day TEXT, start INTEGER, stop INTEGER,
                status TEXT DEFAULT 'pending', attempts INTEGER DEFAULT 0,
                retry_at REAL DEFAULT 0, count INTEGER DEFAULT 0,
                PRIMARY KEY(symbol,kind,day,start,stop))""")
            for s in SYMBOLS:
                self.db.execute("""INSERT OR IGNORE INTO december_ohlcv_jobs
                    (symbol,kind,day,start,stop) VALUES(?,?,?,?,?)""",(s,"schedule",START,0,clock(TICK_START,0)))
        self.initialized=True
        return True

    def next_job(self,collector,blocked=()):
        if not self.initialize():return None
        for job in self.db.execute("""SELECT symbol,kind,day,start,stop,attempts
            FROM december_ohlcv_jobs WHERE status='pending' AND retry_at<=?
            ORDER BY CASE kind WHEN 'schedule' THEN 0 ELSE 1 END,day DESC,
            CASE kind WHEN 'rth' THEN 0 WHEN 'future' THEN 0 WHEN 'pre' THEN 1
            WHEN 'post' THEN 2 ELSE 3 END,
            CASE symbol WHEN 'COHR' THEN 0 WHEN 'MES' THEN 1 ELSE 2 END,start DESC""",(time.time(),)):
            if job[0] not in blocked and allowed(collector,job[0]):return job
        return None

    async def qualify(self,ib,symbol,collector,seed=False):
        from ib_insync import Stock,Future
        if seed and symbol in self.seed_contracts:return self.seed_contracts[symbol]
        active=collector.active.get(symbol)
        c=active[0] if active else None
        if seed and symbol!="COHR" and c and not str(c.lastTradeDateOrContractMonth).startswith("202612"):
            c=None
        if c is None:
            if symbol!="COHR" and not seed:
                c=await resolve(ib,symbol)
            else:
                target=Stock(symbol,"SMART","USD") if symbol=="COHR" else Future(symbol,"202612","CME",currency="USD")
                found=await asyncio.wait_for(ib.qualifyContractsAsync(target),15)
                c=found[0] if len(found)==1 else None
        if not c or not c.conId or c.symbol!=symbol or c.currency!="USD":
            raise ValueError("Historical contract qualification failed")
        if symbol=="COHR" and (c.secType!="STK" or c.exchange!="SMART"):
            raise ValueError("Unexpected stock contract")
        if symbol!="COHR" and (c.secType!="FUT" or c.exchange!="CME" or
                (seed and not str(c.lastTradeDateOrContractMonth).startswith("202612"))):
            raise ValueError("Unexpected futures contract")
        if seed:self.seed_contracts[symbol]=c
        return c

    async def qualify_history(self,ib,symbol,collector):
        c=await self.qualify(ib,symbol,collector)
        if not allowed(collector,symbol):return
        active=collector.active.get(symbol)
        if active and active[0].conId!=c.conId:return
        if symbol!="COHR":
            key=collector.future_fill.register(symbol,c)
            if collector.future_keys.get(symbol)!=key:
                collector.flows.pop(symbol,None)
                collector.future_keys[symbol]=key
        self.history_contracts[symbol]=(day_et(time.time()),c)

    def defer(self,job):
        s,kind,day,lo,hi,attempts=job
        with self.db:
            self.db.execute("""UPDATE december_ohlcv_jobs SET attempts=attempts+1,
                retry_at=?,status=? WHERE symbol=? AND kind=? AND day=? AND start=? AND stop=?""",
                (time.time()+300,"unverified" if attempts>=2 else "pending",s,kind,day,lo,hi))

    def mark(self,job,count,status):
        self.db.execute("""UPDATE december_ohlcv_jobs SET status=?,count=?
            WHERE symbol=? AND kind=? AND day=? AND start=? AND stop=?""",
            (status,count,*job[:5]))

    async def recover(self,ib,job,collector,reference):
        s,kind,day,lo,hi,_=job
        c=await self.qualify(ib,s,collector,seed=True)
        if not allowed(collector,s) or not self.initialize():return
        if kind=="schedule":
            schedule=await asyncio.wait_for(ib.reqHistoricalScheduleAsync(c,14,
                endDateTime=datetime.fromtimestamp(hi,timezone.utc),useRTH=s=="COHR"),25)
            sessions=schedule_sessions(schedule) if s=="COHR" else ranges(schedule,hi,limit=14)
            jobs=windows(s,sessions)
            if not jobs:self.defer(job);return
            with self.db:
                self.db.executemany("""INSERT OR IGNORE INTO december_ohlcv_jobs
                    (symbol,kind,day,start,stop) VALUES(?,?,?,?,?)""",jobs)
                self.mark(job,len(jobs),"planned")
            LOG.info("DECEMBER OHLCV | %s | planned_windows=%d",s,len(jobs))
            return
        if kind=="overnight":
            with self.db:self.mark(job,0,"unavailable")
            return
        bars=await ib.reqHistoricalDataAsync(c,endDateTime=datetime.fromtimestamp(hi,timezone.utc),
            durationStr="1 D",barSizeSetting="1 min",whatToShow="TRADES",useRTH=kind=="rth",
            formatDate=2,keepUpToDate=False,timeout=25)
        if not allowed(collector,s):return
        rows={}
        for bar in bars:
            if not isinstance(bar.date,datetime) or bar.date.tzinfo is None:continue
            ts=int(bar.date.timestamp())
            if not lo<=ts<hi or ts%60:continue
            o,h,l,close,v=map(float,(bar.open,bar.high,bar.low,bar.close,bar.volume))
            if not all(math.isfinite(x) for x in (o,h,l,close,v)) or not (0<l<=min(o,close)<=max(o,close)<=h and v>=0):continue
            if s=="COHR":
                wap=float(getattr(bar,"average",0) or 0)
                rows[ts]=(s,day,ts,o,h,l,close,v,wap if math.isfinite(wap) else 0)
            else:rows[ts]=(f"FUT:{s}:{c.conId}",ts,o,h,l,close,v)
        if not rows:
            self.defer(job)
            LOG.info("DECEMBER OHLCV | %s | %s empty/unverified",s,kind)
            return
        with self.db:
            if s=="COHR":
                self.db.executemany("INSERT OR IGNORE INTO reference_bars VALUES(?,?,?,?,?,?,?,?,?)",rows.values())
                # Same window-response semantics as ReferenceFill, never overwrite a newer checkpoint.
                # A seed may advance a shorter checkpoint, never shorten one.
                self.db.execute("""INSERT INTO reference_windows VALUES(?,?,?,?,?,?)
                    ON CONFLICT(symbol,day,segment,start) DO UPDATE SET
                    stop=excluded.stop,count=excluded.count WHERE excluded.stop>reference_windows.stop""",
                    (s,day,kind,lo,hi,len(rows)))
            else:
                self.db.executemany("INSERT OR IGNORE INTO future_bars VALUES(?,?,?,?,?,?,?)",rows.values())
                self.db.execute("""INSERT INTO future_windows VALUES(?,?,?)
                    ON CONFLICT(storage_key,start) DO UPDATE SET stop=excluded.stop
                    WHERE excluded.stop>future_windows.stop""",
                    (f"FUT:{s}:{c.conId}",lo,min(hi,max(rows)+60)))
            self.mark(job,len(rows),"returned")
        if s=="COHR":
            for cache in (reference.cache,reference.chart_cache,reference.swing_cache):
                for key in list(cache):
                    if key[0]==s:del cache[key]
        else:collector.future_fill.cache.pop(f"FUT:{s}:{c.conId}",None)
        LOG.info("DECEMBER OHLCV | %s | %s %s returned_minutes=%d",s,day,kind,len(rows))

def shared_fenced(runtime):
    # Match the V1 ManualCandles import contract; retain fail-closed shared ownership.
    from .health import ENABLE,PORT_HOLD,UNCLEAN,COVERAGE_HOLD
    return any(os.path.lexists(Path(runtime)/name) for name in (ENABLE,PORT_HOLD,UNCLEAN,COVERAGE_HOLD,'shared_import_pilot_approval.json','shared_import_recovery_approval.json','secondary_candle_persistence_hold.json'))

def manual_allowed(runtime):
    return not shared_fenced(runtime)

async def manual_import():
    if not manual_allowed(RUNTIME):raise SystemExit('Shared import ownership or safety hold: manual seed disabled')
    from ib_insync import IB
    from types import SimpleNamespace
    from .futuresfeed import FuturesFill
    from .maintenance import active
    from .resource_guard import GUARD
    if not (RUNTIME/"ticks.sqlite").is_file():raise SystemExit("Existing runtime not found")
    # Exclusive lease against the updated normal history worker. Live collection is independent.
    with (RUNTIME/HISTORY_LOCK).open("a") as lease:
        try:fcntl.flock(lease,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:raise SystemExit("History request currently active; rerun after it releases the lease")
        with closing(sqlite3.connect(RUNTIME/"ticks.sqlite",timeout=10)) as db:
            reference=ReferenceFill(db)
            collector=SimpleNamespace(active={},enabled=dict.fromkeys(SYMBOLS,True),
                futures={"COHR":False,"MES":True,"MNQ":True},future_fill=FuturesFill(db))
            (RUNTIME/MARKER).touch(mode=0o600,exist_ok=True)
            seed=DecemberCandles(db,RUNTIME)
            seed.initialize()
            with db:
                db.execute("UPDATE december_ohlcv_jobs SET status='unavailable' WHERE kind='overnight' AND status IN ('pending','unverified')")
            ib=IB()
            ib.RaiseRequestErrors=True
            try:
                while True:
                    if not manual_allowed(RUNTIME):raise SystemExit('Shared import ownership or safety hold: stop manual seed')
                    if active() or GUARD.sample():
                        print("Historical import paused by maintenance/resource guard",flush=True)
                        await asyncio.sleep(30)
                        continue
                    job=seed.next_job(collector)
                    if job is None:
                        pending=db.execute("SELECT count(*) FROM december_ohlcv_jobs WHERE status='pending'").fetchone()[0]
                        if not pending:break
                        await asyncio.sleep(30)
                        continue
                    try:
                        if not ib.isConnected():
                            await ib.connectAsync("127.0.0.1",4002,clientId=184,readonly=True,timeout=10)
                        print("REQUEST",*job[:5],flush=True)
                        await seed.recover(ib,job,collector,reference)
                        row=db.execute("SELECT status,count FROM december_ohlcv_jobs WHERE symbol=? AND kind=? AND day=? AND start=? AND stop=?",job[:5]).fetchone()
                        print("RESULT",job[0],job[2],job[1],*row,flush=True)
                    except Exception as exc:
                        seed.defer(job)
                        print("FAILED",job[0],job[2],job[1],type(exc).__name__,str(exc),flush=True)
                        if not ib.isConnected():ib.disconnect()
                    await asyncio.sleep(25)
            finally:ib.disconnect()
            for row in db.execute("SELECT symbol,status,count(*),sum(count) FROM december_ohlcv_jobs GROUP BY symbol,status ORDER BY symbol,status"):
                print("SUMMARY",*row,flush=True)
            bad=db.execute("SELECT count(*) FROM december_ohlcv_jobs WHERE status IN ('pending','unverified')").fetchone()[0]
            print("FINISHED; unverified windows:",bad,flush=True)
            return 1 if bad else 0

def cli():
    if len(sys.argv)!=2 or sys.argv[1] not in ("start","status","run"):
        raise SystemExit("Usage: december_ohlcv.py run|status")
    if sys.argv[1]=="run":
        os.umask(0o077)
        raise SystemExit(asyncio.run(manual_import()))
    if sys.argv[1]=="start":
        if not manual_allowed(RUNTIME):raise SystemExit("Shared import ownership or safety hold: manual seed disabled")
        if not (RUNTIME/"ticks.sqlite").is_file():raise SystemExit("Existing live runtime not found")
        (RUNTIME/MARKER).touch(mode=0o600,exist_ok=True)
        print("Request registered. Use december_ohlcv.py run in tmux to import.")
        return
    try:
        with closing(sqlite3.connect((RUNTIME/"ticks.sqlite").as_uri()+"?mode=ro",uri=True,timeout=2)) as db:
            for row in db.execute("""SELECT symbol,day,kind,status,count,attempts
                FROM december_ohlcv_jobs ORDER BY symbol,day,kind"""):
                print(*row)
    except sqlite3.Error:
        print("December seed not initialized or runtime unavailable")

if __name__=="__main__":cli()
