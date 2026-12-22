"""Read-only evidence for potentially incomplete captured minutes.

Completed historical cursors are not proof of all exchange prints.
No automatic replacement, deletion or marker clearance.
"""
import math
import sqlite3
from pathlib import Path

def plan(runtime,storage_key,day,start,stop,bin_cents,big_size):
    if type(start) is not int or type(stop) is not int or start%60 or stop%60 or not 0<stop-start<=86400:
        raise ValueError("Use minute-aligned interval of at most 24 hours")
    if not isinstance(storage_key,str) or not storage_key or len(storage_key)>80:
        raise ValueError("Invalid storage key")
    if type(bin_cents) is not int or bin_cents<=0 or type(big_size) not in (int,float) or not math.isfinite(big_size) or big_size<=0:
        raise ValueError("Invalid footprint settings")
    db=sqlite3.connect((Path(runtime)/"ticks.sqlite").resolve().as_uri()+"?mode=ro",uri=True,timeout=2)
    try:
        db.execute("BEGIN")
        captured={ts:(count,volume) for ts,count,volume in db.execute(
            """SELECT ts/60*60,count(*),sum(size) FROM ticks
               WHERE symbol=? AND kind='trade' AND ts>=? AND ts<? GROUP BY ts/60*60""",(storage_key,start,stop))}
        jobs={}
        for window,kind,done,cursor in db.execute(
            """SELECT start,kind,done,cursor FROM gap_tick_jobs WHERE symbol=? AND day=? AND start>=? AND start<?""",
            (storage_key,day,start//300*300,stop)):
            jobs.setdefault(window,{})[kind]=bool(done and cursor>=window+300)
        ready={ts for ts, in db.execute("""SELECT ts FROM gap_tick_minutes
                  WHERE symbol=? AND day=? AND bin_cents=? AND big_size=? AND ts>=? AND ts<?""",
                  (storage_key,day,bin_cents,big_size,start,stop))}
        built={window for window, in db.execute("""SELECT start FROM gap_tick_built WHERE symbol=? AND day=?
                  AND bin_cents=? AND big_size=? AND start>=? AND start<?""",
                  (storage_key,day,bin_cents,big_size,start//300*300,stop))}
        bars={}
        if storage_key.startswith("FUT:"):
            bars.update(db.execute("SELECT ts,volume FROM future_bars WHERE storage_key=? AND ts>=? AND ts<?",(storage_key,start,stop)))
        elif ":" not in storage_key:
            bars.update(db.execute("SELECT ts,volume FROM candle_backfill WHERE symbol=? AND day=? AND ts>=? AND ts<?",(storage_key,day,start,stop)))
            bars.update(db.execute("SELECT ts,volume FROM reference_bars WHERE symbol=? AND day=? AND ts>=? AND ts<?",(storage_key,day,start,stop)))
        result=[]
        for ts in range(start,stop,60):
            window=ts//300*300
            complete=all(jobs.get(window,{}).get(k,False) for k in ("BID_ASK","TRADES")) and window in built
            n,volume=captured.get(ts,(0,0))
            official=bars.get(ts)
            if complete and ts in ready and official is not None:
                status="REVIEW_REPLACEMENT" if n else "REVIEW_HISTORICAL"
            elif official is not None and official==0 and complete and not n:
                status="REVIEW_ZERO_VOLUME"
            else:status="MISSING_EVIDENCE"
            result.append(dict(minute=ts,captured_trades=n,captured_volume=volume,official_volume=official,
                               both_cursors_and_build=complete,historical_minute=ts in ready,status=status))
        return dict(status="REVIEW_REQUIRED",coverage_certified=False,storage_key=storage_key,day=day,
                    minutes=result,raw_ticks_modified=False,marker_cleared=False)
    finally:db.close()
