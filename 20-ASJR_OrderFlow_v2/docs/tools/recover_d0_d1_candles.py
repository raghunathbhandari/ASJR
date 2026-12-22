#!/usr/bin/env python3
"""Manual D0/D-1 MES/MNQ/COHR 1-min OHLCV repair, using existing V1 history lease.
No orders, ticks, new live subscriptions, deletes, or importer activation."""
import asyncio
import fcntl
import math
import os
import sqlite3
import time
from contextlib import closing
from copy import copy
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
from december_ohlcv import RUNTIME, HISTORY_LOCK, shared_fenced
from futuresfeed import ranges
from referencefill import ReferenceFill, schedule_sessions, smart_start, clock, early_bounds
from sessionlevels import trading_day
from maintenance import active
from resource_guard import GUARD

SYMBOLS=("MES","MNQ","COHR")
ET=ZoneInfo("America/New_York")
UK=ZoneInfo("Europe/London")
last_request=0.0

def utc(t):return datetime.fromtimestamp(t,timezone.utc)
def say(*a):print(datetime.now(UK).strftime("%Y-%m-%d %H:%M:%S %Z"),*a,flush=True)

def guard():
    if shared_fenced(RUNTIME):raise RuntimeError("Shared import ownership or hold; manual import refused")
    if active() or GUARD.sample():raise RuntimeError("Maintenance/resource guard active; rerun later")

async def paced(call):
    global last_request
    await asyncio.sleep(max(0,25-(time.monotonic()-last_request)))
    guard()
    last_request=time.monotonic()
    return await call()

def valid_rows(bars,lo,hi):
    rows={}
    for b in bars:
        if not isinstance(b.date,datetime) or b.date.tzinfo is None:continue
        t=int(b.date.timestamp())
        o,h,l,c,v=map(float,(b.open,b.high,b.low,b.close,b.volume))
        if not lo<=t<hi or t%60 or not all(map(math.isfinite,(o,h,l,c,v))):continue
        if not 0<l<=min(o,c)<=max(o,c)<=h or v<0:continue
        wap=float(getattr(b,"average",0) or 0)
        rows[t]=(o,h,l,c,v,wap if math.isfinite(wap) else 0)
    return rows

def missing(db,symbol,key,lo,hi):
    if symbol!="COHR":
        present={r[0] for r in db.execute("SELECT ts FROM future_bars WHERE storage_key=? AND ts>=? AND ts<?",(key,lo,hi))}
    else:
        present={r[0] for r in db.execute("SELECT ts FROM reference_bars WHERE symbol=? AND ts>=? AND ts<? UNION SELECT ts FROM candle_backfill WHERE symbol=? AND ts>=? AND ts<?",(symbol,lo,hi,symbol,lo,hi))}
    keys=(key,"OVERNIGHT:"+symbol,"SMART_EVENING:"+symbol) if symbol=="COHR" else (key,)
    for k in keys:
        present.update(r[0] for r in db.execute("SELECT DISTINCT (ts/60)*60 FROM ticks WHERE symbol=? AND kind='trade' AND ts>=? AND ts<?",(k,lo,hi)))
    return sorted(set(range(lo,hi,60))-present)

def report(db,symbol,key,day,lo,hi):
    absent=missing(db,symbol,key,lo,hi)
    n=(hi-lo)//60
    say("COVERAGE",symbol,day,f"{n-len(absent)}/{n}",f"absent={len(absent)}")
    groups=[]
    for t in absent:
        if groups and groups[-1][1]+60==t:groups[-1][1]=t
        else:groups.append([t,t])
    for a,b in groups[:30]:
        say("ABSENT",symbol,utc(a).astimezone(UK).isoformat(),utc(b).astimezone(UK).isoformat())
    if len(groups)>30:say("Additional absent ranges:",len(groups)-30)
    return len(absent)

async def download(ib,db,symbol,c,key,day,lo,hi,segment):
    if hi<=lo:return 0
    absent=missing(db,symbol,key,lo,hi)
    if not absent:
        say("COMPLETE",symbol,day,segment,"no missing candles")
        return 0
    # Fetch the bounded official window, but insert only initially absent minutes.
    say("REQUEST",symbol,day,segment,utc(lo).isoformat(),utc(hi).isoformat())
    bars=await paced(lambda:ib.reqHistoricalDataAsync(c,endDateTime=utc(hi),durationStr="1 D",
        barSizeSetting="1 min",whatToShow="TRADES",useRTH=False,formatDate=2,
        keepUpToDate=False,timeout=25))
    guard()
    needed=set(absent)&set(missing(db,symbol,key,lo,hi))
    rows={t:v for t,v in valid_rows(bars,lo,hi).items() if t in needed}
    before=db.total_changes
    with db:
        if symbol!="COHR":
            db.executemany("INSERT OR IGNORE INTO future_bars VALUES(?,?,?,?,?,?,?)",
                [(key,t,*v[:5]) for t,v in rows.items()])
        else:
            db.executemany("INSERT OR IGNORE INTO reference_bars VALUES(?,?,?,?,?,?,?,?,?)",
                [(symbol,day,t,*v) for t,v in rows.items()])
    # Leave existing scheduler checkpoints intact. A sparse response is not complete coverage.
    say("RESULT",symbol,day,segment,f"valid_returned={len(rows)}",f"new_rows={db.total_changes-before}")
    return report(db,symbol,key,day,lo,hi)

async def run():
    from ib_insync import IB, Stock, Future
    if not (RUNTIME/"ticks.sqlite").is_file():raise RuntimeError("Existing live database missing")
    guard()
    # Exclusive against normal history worker; bounded wait, never stop live collection.
    with (RUNTIME/HISTORY_LOCK).open("a") as lease:
        end=time.monotonic()+180
        while True:
            guard()
            try:
                fcntl.flock(lease,fcntl.LOCK_EX|fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic()>=end:raise RuntimeError("History lease busy; retry later")
                await asyncio.sleep(2)
        # Allow the preceding historical request to clear before taking over its client ID.
        await asyncio.sleep(25)
        guard()
        with closing(sqlite3.connect(RUNTIME/"ticks.sqlite",timeout=3)) as db:
            db.execute("PRAGMA busy_timeout=3000")
            ib=IB()
            ib.RaiseRequestErrors=True
            failures=0
            try:
                await ib.connectAsync("127.0.0.1",4002,clientId=184,readonly=True,timeout=10)
                cutoff=int(time.time())//60*60
                for symbol in SYMBOLS:
                    try:
                        if symbol=="COHR":
                            target=Stock("COHR","SMART","USD")
                            key=symbol
                        else:
                            info=db.execute("SELECT storage_key,expiry FROM future_contracts WHERE root=?",(symbol,)).fetchone()
                            if not info or not info[1] or len(info[1])<6:raise RuntimeError("Futures contract not registered")
                            key=info[0]
                            target=Future(symbol,info[1],"CME",currency="USD")
                        cs=await paced(lambda:asyncio.wait_for(ib.qualifyContractsAsync(target),15))
                        if len(cs)!=1:raise RuntimeError("Contract qualification ambiguous")
                        c=cs[0]
                        if not c.conId or c.symbol!=symbol or c.currency!="USD":raise RuntimeError("Contract mismatch")
                        if symbol!="COHR" and (key!=f"FUT:{symbol}:{c.conId}" or c.secType!="FUT" or c.exchange!="CME"):
                            raise RuntimeError("Futures contract does not match stored contract")
                        if symbol=="COHR" and (c.secType!="STK" or c.exchange!="SMART"):
                            raise RuntimeError("Unexpected COHR contract")
                        today=trading_day(cutoff,symbol!="COHR")
                        sched=await paced(lambda:asyncio.wait_for(ib.reqHistoricalScheduleAsync(c,10,
                            endDateTime=utc(cutoff),useRTH=symbol=="COHR"),25))
                        sessions=schedule_sessions(sched) if symbol=="COHR" else ranges(sched,cutoff,limit=10)
                        prior=max((d for d,a,b in sessions if d<today),default=None)
                        if not prior:
                            say("UNVERIFIED",symbol,today,"No confirmed prior session")
                            failures+=1
                        days=(today,prior) if prior else (today,)
                        if symbol=="COHR" and any(d==today for d,a,b in sessions):
                            guard()
                            ReferenceFill(db).record_calendar(symbol,today,sched)
                        for day in days:
                            windows=[(a,b) for d,a,b in sessions if d==day]
                            segments=[]
                            if symbol=="COHR":
                                if day>="2026-12-07":
                                    ea,eb=early_bounds(day)
                                    segments.append(("early",ea,eb))
                                if windows:
                                    for a,b in windows:
                                        segments.extend([("rth",a,b),("pre",smart_start(day),a),("post",b,clock(day,20))])
                                elif day==today and cutoff<=clock(day,9,30):
                                    # Before RTH the schedule can omit today's session. Try only the
                                    # elapsed overnight window; no invented candles or calendar writes.
                                    say("UNVERIFIED",symbol,day,"Current RTH schedule pending; overnight only")
                                    segments.append(("pre",smart_start(day),clock(day,9,30)))
                                else:
                                    say("UNVERIFIED",symbol,day,"No confirmed broker session")
                                    failures+=1
                            elif windows:
                                segments=[("CME",a,b) for a,b in windows]
                            else:
                                say("UNVERIFIED",symbol,day,"No confirmed broker session")
                                failures+=1
                            for seg,lo,hi in segments:
                                hi=min(hi,cutoff)
                                if hi<=lo:continue
                                try:
                                    request_contract=copy(c) if seg=="early" else c
                                    if seg=="early":request_contract.exchange="EARLY"
                                    remaining=await download(ib,db,symbol,request_contract,key,day,lo,hi,seg)
                                    if remaining:failures+=1
                                except Exception as exc:
                                    guard()
                                    if not ib.isConnected():raise
                                    say("FAILED",symbol,day,seg,type(exc).__name__,str(exc))
                                    failures+=1
                    except Exception as exc:
                        guard()
                        if not ib.isConnected():raise
                        say("FAILED",symbol,type(exc).__name__,str(exc))
                        failures+=1
            finally:
                ib.disconnect()
            say("FINISHED",f"incomplete_or_failed_windows={failures}",
                "Absent minutes may be no-trade minutes; check Data Logs after cache refresh.")
            return 1 if failures else 0

if __name__=="__main__":
    os.umask(0o077)
    try:raise SystemExit(asyncio.run(run()))
    except Exception as exc:
        say("STOP",type(exc).__name__,str(exc))
        raise SystemExit(1)
