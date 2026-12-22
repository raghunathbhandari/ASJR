"""Strict read-only replacement candidate, never changes raw capture or holds.

Only closed SMART equity or exact futures-contract minutes are supported.
Historical evidence is not proof of exchange completeness; operator review
and integration into the selected-flow restore/merge remain required.
"""
import math
import hashlib
import json
import sqlite3
import time
from pathlib import Path
from .engine import Flow,classify
from .coverage_review import plan

MAX_PRINTS=20000

def replacement(runtime,key,day,minute,bin_cents,big_size,now=None,include_prints=False):
    now=time.time() if now is None else now
    if type(minute) is not int or minute%60 or minute+60>now:
        raise ValueError("Only closed minute")
    if ":" in key and not key.startswith("FUT:"):
        raise ValueError("Unsupported historical route")
    review=plan(runtime,key,day,minute,minute+60,bin_cents,big_size)["minutes"][0]
    if review["status"] not in ("REVIEW_REPLACEMENT","REVIEW_HISTORICAL"):
        return dict(status="BLOCKED",reason="Missing matched historical evidence")
    db=sqlite3.connect((Path(runtime)/"ticks.sqlite").resolve().as_uri()+"?mode=ro",uri=True,timeout=2)
    try:
        db.execute("BEGIN")
        window=minute//300*300
        cursors=db.execute("SELECT kind,done,cursor FROM gap_tick_jobs WHERE symbol=? AND day=? AND start=?",(key,day,window)).fetchall()
        if {k for k,done,cursor in cursors if done and cursor>=window+300}!={"BID_ASK","TRADES"}:
            return dict(status="BLOCKED",reason="Cursor evidence changed")
        built=db.execute("SELECT 1 FROM gap_tick_built WHERE symbol=? AND day=? AND start=? AND bin_cents=? AND big_size=?",(key,day,window,bin_cents,big_size)).fetchone()
        ready=db.execute("SELECT 1 FROM gap_tick_minutes WHERE symbol=? AND day=? AND ts=? AND bin_cents=? AND big_size=?",(key,day,minute,bin_cents,big_size)).fetchone()
        if not built or not ready:return dict(status="BLOCKED",reason="Build evidence changed")
        if key.startswith("FUT:"):
            official=db.execute("SELECT open,high,low,close,volume FROM future_bars WHERE storage_key=? AND ts=?",(key,minute)).fetchone()
        else:
            official=db.execute("SELECT open,high,low,close,volume FROM reference_bars WHERE symbol=? AND day=? AND ts=?",(key,day,minute)).fetchone()
            if official is None:official=db.execute("SELECT open,high,low,close,volume FROM candle_backfill WHERE symbol=? AND day=? AND ts=?",(key,day,minute)).fetchone()
        quotes=iter(db.execute("""SELECT ts,bid,ask FROM gap_ticks WHERE symbol=? AND day=? AND start=? AND kind='BID_ASK' AND ts<? ORDER BY ts,id""",(key,day,window,minute+60)))
        q=next(quotes,None);previous=None
        flow=Flow(bin_cents,big_size,day_fn=lambda _:day)
        count=0
        prints=[]
        digest=hashlib.sha256()
        def hash_row(row):
            digest.update(json.dumps(row,separators=(',',':'),allow_nan=False).encode()+b'\n')
        hash_row((key,day,minute,bin_cents,float(big_size),official))
        captured_count=0
        for row in db.execute("SELECT id,run_id,ts,price,size,side FROM ticks WHERE symbol=? AND kind='trade' AND ts>=? AND ts<? ORDER BY ts,id",(key,minute,minute+60)):
            captured_count+=1
            if captured_count>MAX_PRINTS:return dict(status='BLOCKED',reason='Captured minute exceeds review budget')
            hash_row(('captured',*row))
        for ts,price,size in db.execute("""SELECT ts,price,size FROM gap_ticks WHERE symbol=? AND day=? AND start=? AND kind='TRADES' AND ts>=? AND ts<? ORDER BY ts,id""",(key,day,window,minute,minute+60)):
            if not all(type(x) in (int,float) and math.isfinite(x) for x in (ts,price,size)) or price<=0 or size<=0:
                return dict(status="BLOCKED",reason="Invalid historical print")
            while q and q[0]<ts:previous=q;q=next(quotes,None)
            side="unknown"
            if previous and all(type(x) in (int,float) and math.isfinite(x) for x in previous):
                side=classify(price,previous[1],previous[2],ts-previous[0])
            flow.add(ts,price,size,side);count+=1
            if count>MAX_PRINTS:return dict(status='BLOCKED',reason='Historical minute exceeds review budget')
            record=(ts,price,size,side)
            hash_row(('historical',*record))
            if include_prints:prints.append(record)
        volume=sum(flow.volumes.values())
        if not official or not count or not all(type(x) in (int,float) and math.isfinite(x) for x in official):
            return dict(status="BLOCKED",reason="Missing or invalid official OHLCV")
        if not math.isclose(volume,official[4],rel_tol=0,abs_tol=1e-8):
            return dict(status="BLOCKED",reason="Historical trade volume does not match official OHLCV",historical_volume=volume,official_volume=official[4])
        bar=flow.bars[minute]
        if any(not math.isclose(bar[k],value,rel_tol=0,abs_tol=1e-8) for k,value in zip(("open","high","low","close"),official[:4])):
            return dict(status="BLOCKED",reason="Historical trade prices do not match official OHLCV")
        result=dict(status="REVIEW_REQUIRED",coverage_certified=False,raw_ticks_modified=False,marker_cleared=False,
                    minute=minute,historical_volume=volume,projection=flow.full_snapshot(1),
                    evidence_sha256=digest.hexdigest(),
                    reason="Matching OHLCV is necessary, not sufficient; do not sum captured and recovered prints")
        if include_prints:result["prints"]=tuple(prints)
        return result
    finally:db.close()
