"""Private historical COHR preview; no changes to the live collector."""
import argparse
import logging
import os
import sqlite3
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo
from engine import Flow, classify

ROOT = Path(__file__).resolve().parent
RUNTIME = Path("/root/trading/ASJR_OrderFlow_runtime/history")
DB = RUNTIME / "cohr.sqlite"
ET = ZoneInfo("America/New_York")

def clock(day, hour, minute=0):
    return int(datetime(day.year, day.month, day.day, hour, minute, tzinfo=ET).timestamp())

def connect_db():
    RUNTIME.mkdir(mode=0o700, parents=True, exist_ok=True)
    db = sqlite3.connect(DB, timeout=10)
    db.execute("PRAGMA journal_mode=WAL")
    db.executescript("""
        CREATE TABLE IF NOT EXISTS jobs(
            day TEXT, segment TEXT, kind TEXT, start INTEGER, stop INTEGER,
            cursor INTEGER, state TEXT, count INTEGER DEFAULT 0,
            PRIMARY KEY(day, segment, kind));
        CREATE TABLE IF NOT EXISTS ticks(
            id INTEGER PRIMARY KEY, day TEXT, segment TEXT, kind TEXT,
            ts INTEGER, price REAL, size REAL, bid REAL, ask REAL,
            bs REAL, az REAL, exchange TEXT, conditions TEXT);
        CREATE INDEX IF NOT EXISTS ticks_date_kind_time ON ticks(day, kind, ts, id);
    """)
    return db

def setup(db):
    now = datetime.now(ET)
    today = now.date()
    yesterday = today - timedelta(days=1)
    while yesterday.weekday() >= 5:
        yesterday -= timedelta(days=1)
    cutoff = int(now.timestamp()) - 60
    windows = [(yesterday, "RTH", clock(yesterday,9,30), clock(yesterday,16)),
               (today, "PRE", clock(today,4), min(cutoff,clock(today,9,30))),
               (today, "RTH", clock(today,9,30), min(cutoff,clock(today,16)))]
    for day, seg, start, stop in windows:
        if start >= stop:
            continue
        for kind in ("TRADES", "BID_ASK"):
            db.execute("INSERT OR IGNORE INTO jobs VALUES(?,?,?,?,?,?,?,0)",
                       (day.isoformat(),seg,kind,start,stop,start,"PENDING"))
    db.commit()

def shared_fenced(runtime):
    return any((Path(runtime)/n).exists() for n in ('enable_shared_import_v2','shared_import_pilot_approval.json','shared_import_port_hold','shared_live_writer_unclean','shared_import_coverage_hold.json'))

def download():
    live=RUNTIME.parent/'live'
    if shared_fenced(live):
        raise SystemExit('Shared importer ownership or hold; legacy history download refused')
    from ib_insync import IB, Stock
    logging.disable(logging.CRITICAL)
    db = connect_db()
    setup(db)
    ib = IB()
    ib.RequestTimeout = 45
    ib.RaiseRequestErrors = True
    def log(s):
        print("HISTORY | "+s,flush=True)
    try:
        ib.connect("127.0.0.1",4002,clientId=183,readonly=True,timeout=20)
        contract, = ib.qualifyContracts(Stock("COHR","SMART","USD"))
        log("CONNECTED COHR client=183")
        # Each page commits its cursor atomically; no dedup by price/size, since
        # identical trades within one second can be legitimate distinct prints.
        while True:
            jobs = db.execute("""SELECT day,segment,kind,start,stop,cursor FROM jobs
              WHERE state IN ('PENDING','PARTIAL') ORDER BY kind DESC, day DESC, segment""").fetchall()
            if not jobs:
                log("NO PENDING PAGES; inspect per-stream status")
                break
            for day,seg,kind,start,stop,cursor in jobs:
                if shared_fenced(live):
                    log('STOP shared importer ownership or hold')
                    return 1
                if cursor >= stop:
                    db.execute("UPDATE jobs SET state='BOUNDARY_REACHED' WHERE day=? AND segment=? AND kind=?",(day,seg,kind))
                    db.commit()
                    continue
                t0=time.monotonic()
                # One request at a time. BID_ASK counts twice; 25s spacing
                # keeps this worker below 60 weighted requests per 10 minutes.
                try:
                    page=ib.reqHistoricalTicks(contract,
                        datetime.fromtimestamp(cursor,timezone.utc),"",1000,
                        kind,seg=="RTH",False)
                except Exception as exc:
                    # Leave the cursor unchanged; manual retry after resolving error.
                    log(f"STOP {day} {seg} {kind} {type(exc).__name__} code={getattr(exc,'code','unknown')}")
                    return 1
                if not page:
                    db.execute("UPDATE jobs SET state='EMPTY_UNVERIFIED' WHERE day=? AND segment=? AND kind=?",(day,seg,kind))
                    db.commit()
                    log(f"{day} {seg} {kind} EMPTY_UNVERIFIED")
                else:
                    rows=[]
                    last=max(int(t.time.timestamp()) for t in page)
                    for t in page:
                        ts=int(t.time.timestamp())
                        if not cursor <= ts < stop:
                            continue
                        if kind=="TRADES":
                            if float(t.price)>0 and float(t.size)>0:
                                rows.append((day,seg,kind,ts,float(t.price),float(t.size),None,None,None,None,t.exchange,t.specialConditions))
                        else:
                            rows.append((day,seg,kind,ts,None,None,float(t.priceBid),float(t.priceAsk),float(t.sizeBid),float(t.sizeAsk),None,None))
                    if last < cursor:
                        log("STOP non-advancing API page")
                        return 1
                    nxt=min(stop,last+1)
                    state="BOUNDARY_REACHED" if nxt>=stop else "PARTIAL"
                    with db:
                        db.executemany("""INSERT INTO ticks(day,segment,kind,ts,price,size,bid,ask,bs,az,exchange,conditions)
                           VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",rows)
                        db.execute("""UPDATE jobs SET cursor=?,state=?,count=count+?
                         WHERE day=? AND segment=? AND kind=?""",(nxt,state,len(rows),day,seg,kind))
                    log(f"{day} {seg} {kind} {state} added={len(rows)}")
                ib.sleep(max(0,25-(time.monotonic()-t0)))
    finally:
        ib.disconnect()
        db.close()
    return 0

def history_snapshot(db, day, minutes):
    flow=Flow()
    # Historical trade/quote streams have second precision. Only use quotes
    # from strictly earlier seconds; ambiguous same-second order is unknown.
    quotes=iter(db.execute("""SELECT ts,bid,ask FROM ticks
        WHERE day=? AND kind='BID_ASK' ORDER BY ts,id""",(day,)))
    q=next(quotes,None)
    prev=None
    for ts,price,size in db.execute("""SELECT ts,price,size FROM ticks
        WHERE day=? AND kind='TRADES' ORDER BY ts,id""",(day,)):
        while q and q[0]<ts:
            prev=q
            q=next(quotes,None)
        side=classify(price,prev[1],prev[2],ts-prev[0]) if prev else "unknown"
        flow.add(ts,price,size,side)
    jobs=db.execute("""SELECT segment,kind,state,count FROM jobs WHERE day=?
                       ORDER BY segment,kind""",(day,)).fetchall()
    complete=bool(jobs) and all(r[2]=="BOUNDARY_REACHED" for r in jobs)
    s=flow.snapshot(minutes)
    s.update(day=day,symbol="COHR",watchlist=["COHR"],selected="COHR",active=[],desired=[],
             status="HISTORY · BOUNDARY REACHED" if complete else "HISTORY · PARTIAL",
             connection="HISTORICAL",demo=False,age=None,error="",watch_error="",
             history=True,history_status="; ".join(f"{a} {b}: {c} ({d:,})" for a,b,c,d in jobs)
             or "No pages imported yet.")
    return s

def view():
    import uvicorn
    from fastapi import FastAPI, HTTPException
    from fastapi.responses import HTMLResponse
    from fastapi.staticfiles import StaticFiles
    from starlette.middleware.trustedhost import TrustedHostMiddleware
    db=connect_db()
    setup(db)
    db.close()
    app=FastAPI(docs_url=None,redoc_url=None,openapi_url=None)
    app.add_middleware(TrustedHostMiddleware,allowed_hosts=["localhost","127.0.0.1"])
    app.mount("/static",StaticFiles(directory=ROOT/"web"),name="static")
    cache={}
    @app.get("/")
    def home():
        with sqlite3.connect(DB) as d:
            days=[r[0] for r in d.execute("SELECT DISTINCT day FROM jobs ORDER BY day DESC")]
        html=(ROOT/"web/history_index.html").read_text()
        opts="".join(f'<option value="{day}">{day}</option>' for day in days)
        html=html.replace("Today's watchlist","Ticker").replace(
          '<button id="fit">','<label>Session <select id="historyDay">'+opts+'</select></label><button id="fit">')
        html=html.replace('/static/app.js','/static/history.js').replace(
          'Waiting for IBKR trades…','Waiting for historical ticks…')
        return HTMLResponse(html,headers={"Cache-Control":"no-store"})
    @app.get("/api/state")
    def state(day:str="",minutes:int=5,symbol:str="COHR"):
        if minutes not in (1,5,15) or symbol not in ("","COHR"):
            raise HTTPException(400,"Invalid selection")
        with sqlite3.connect(DB,timeout=10) as d:
            days=[r[0] for r in d.execute("SELECT DISTINCT day FROM jobs ORDER BY day DESC")]
            if not days:
                raise HTTPException(503,"No sessions")
            day=day or days[0]
            if day not in days:
                raise HTTPException(400,"Unknown session")
            key=(day,minutes)
            version=tuple(d.execute("SELECT state,count,cursor FROM jobs WHERE day=? ORDER BY segment,kind",(day,)).fetchall())
            old=cache.get(key)
            if old and old[0]==version:
                return old[1]
            # Consistent read transaction across trade and quote streams.
            d.execute("BEGIN")
            s=history_snapshot(d,day,minutes)
            cache[key]=(version,s)
            return s
    uvicorn.run(app,host="127.0.0.1",port=8767,workers=1,loop="asyncio")

if __name__=="__main__":
    os.umask(0o077)
    p=argparse.ArgumentParser()
    p.add_argument("mode",choices=["download","view"])
    args=p.parse_args()
    if args.mode=="download":
        raise SystemExit(download())
    view()
