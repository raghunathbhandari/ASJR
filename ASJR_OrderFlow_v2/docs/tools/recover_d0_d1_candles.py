#!/usr/bin/env python3
"""One-off 7–8 Dec 2026 COHR/MNQ 1-min OHLCV repair, using existing V1 history lease.
No orders, ticks, new live subscriptions, deletes, or importer activation."""
import asyncio
import fcntl
import math
import os
import sqlite3
import time
from contextlib import closing
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
from december_ohlcv import RUNTIME, HISTORY_LOCK, shared_fenced
from futuresfeed import ranges
from referencefill import ReferenceFill, schedule_sessions, smart_start, clock
from maintenance import active
from resource_guard import GUARD

DAYS=("2026-12-08","2026-12-07")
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
    if symbol=="MNQ":
        present={r[0] for r in db.execute("SELECT ts FROM future_bars WHERE storage_key=? AND ts>=? AND ts<?",(key,lo,hi))}
    else:
        present={r[0] for r in db.execute("SELECT ts FROM reference_bars WHERE symbol=? AND ts>=? AND ts<? UNION SELECT ts FROM candle_backfill WHERE symbol=? AND ts>=? AND ts<?",(symbol,lo,hi,symbol,lo,hi))}
    present.update(r[0] for r in db.execute("SELECT DISTINCT (ts/60)*60 FROM ticks WHERE symbol=? AND kind='trade' AND ts>=? AND ts<?",(key,lo,hi)))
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
    # Explicitly retry the official window, even when a live-derived candle exists.
    say("REQUEST",symbol,day,segment,utc(lo).isoformat(),utc(hi).isoformat())
    bars=await paced(lambda:ib.reqHistoricalDataAsync(c,endDateTime=utc(hi),durationStr="1 D",
        barSizeSetting="1 min",whatToShow="TRADES",useRTH=False,formatDate=2,
        keepUpToDate=False,timeout=25))
    guard()
    rows=valid_rows(bars,lo,hi)
    before=db.total_changes
    with db:
        if symbol=="MNQ":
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
                for symbol in ("COHR","MNQ"):
                    try:
                        if symbol=="COHR":
                            target=Stock("COHR","SMART","USD")
                            key=symbol
                        else:
                            info=db.execute("SELECT storage_key,expiry FROM future_contracts WHERE root='MNQ'").fetchone()
                            if not info or not info[1].startswith("202612"):raise RuntimeError("December MNQ contract not registered")
                            key=info[0]
                            target=Future("MNQ","202612","CME",currency="USD")
                        cs=await paced(lambda:asyncio.wait_for(ib.qualifyContractsAsync(target),15))
                        if len(cs)!=1:raise RuntimeError("Contract qualification ambiguous")
                        c=cs[0]
                        if not c.conId or c.symbol!=symbol or c.currency!="USD":raise RuntimeError("Contract mismatch")
                        if symbol=="MNQ" and (key!=f"FUT:MNQ:{c.conId}" or c.secType!="FUT"):
                            raise RuntimeError("MNQ contract does not match stored contract")
                        if symbol=="COHR" and (c.secType!="STK" or c.exchange!="SMART"):
                            raise RuntimeError("Unexpected COHR contract")
                        sched=await paced(lambda:asyncio.wait_for(ib.reqHistoricalScheduleAsync(c,10,
                            endDateTime=utc(clock("2026-12-08",17)),useRTH=symbol=="COHR"),25))
                        if symbol=="COHR":
                            sessions=[s for s in schedule_sessions(sched) if s[0] in DAYS]
                            if {d for d,a,b in sessions}==set(DAYS):
                                # Correct the D-1 calendar mapping only with actual broker evidence.
                                guard()
                                ReferenceFill(db).record_calendar(symbol,DAYS[0],sched)
                                say("CALENDAR","COHR","Broker confirms both trading dates")
                            else:
                                say("UNVERIFIED","COHR","Broker schedule does not confirm both dates; no calendar change")
                                failures+=1
                        else:
                            sessions=[s for s in ranges(sched,cutoff,limit=10) if s[0] in DAYS]
                        for day in DAYS:
                            windows=[(a,b) for d,a,b in sessions if d==day]
                            if not windows:
                                say("UNVERIFIED",symbol,day,"No confirmed broker session")
                                failures+=1
                                continue
                            for a,b in windows:
                                if symbol=="COHR":
                                    segments=[("rth",a,b),("pre",smart_start(day),a),("post",b,clock(day,20))]
                                else:
                                    segments=[("CME",a,b)]
                                for seg,lo,hi in segments:
                                    hi=min(hi,cutoff)
                                    if hi<=lo:continue
                                    # Requests bounded to the confirmed two dates and closed minutes.
                                    try:
                                        await download(ib,db,symbol,c,key,day,lo,hi,seg)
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
            say("FINISHED",f"failed_or_unverified_requests={failures}",
                "Absent minutes may be no-trade minutes; check Data Logs after cache refresh.")
            return 1 if failures else 0

if __name__=="__main__":
    os.umask(0o077)
    try:raise SystemExit(asyncio.run(run()))
    except Exception as exc:
        say("STOP",type(exc).__name__,str(exc))
        raise SystemExit(1)
