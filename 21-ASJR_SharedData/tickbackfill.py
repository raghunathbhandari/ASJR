"""Paced, resumable historical trade/quote recovery from known OHLCV gaps."""
import asyncio
import json
import logging
import math
import time
from collections import deque
from datetime import datetime, timezone
from .engine import Flow, classify, day_et, value_area, session_start
from .maintenance import active as maintenance_active

LOG=logging.getLogger("orderflow")
PAGE=1000
WINDOW=300
PACE=25

def history_error(exc):
    """Fixed safe dashboard reason; raw broker detail stays in private VPS logs."""
    code=getattr(exc,"code",getattr(exc,"errorCode",0))
    code=code if type(code) is int and 0<code<=999999 else 0
    msg=str(getattr(exc,"message",str(exc))).lower()
    if code in (354,10089,10186,10187) or any(s in msg for s in ("no market data permission","not subscribed","requires subscription")):
        reason="permission"
    elif "pacing" in msg:
        reason="pacing"
    elif "different ip" in msg:
        reason="different_ip"
    elif "not supported" in msg or "unsupported" in msg or "not available for" in msg:
        reason="unsupported"
    elif "no data" in msg or "no historical data" in msg:
        reason="no_data"
    elif isinstance(exc,TimeoutError):
        reason="timeout"
    elif isinstance(exc,ConnectionError):
        reason="connection"
    else:
        reason="broker_error" if code else "local_error"
    return code,reason

def log_history_error(event,symbol,operation,exc,elapsed_ms,retry_s):
    code,reason=history_error(exc)
    LOG.warning("%s | %s | %s request failed: code=%d reason=%s elapsed_ms=%d retry_s=%d",
                event,symbol,operation,code,reason,elapsed_ms,retry_s)
    logging.getLogger("orderflow.history.private").warning(
        "%s %s %s broker error: %r",event,symbol,operation,exc)
    return reason


class TickBackfill:
    def __init__(self,db):
        self.db=db
        db.executescript("""
        CREATE TABLE IF NOT EXISTS gap_tick_jobs(
          symbol TEXT, day TEXT, start INTEGER, kind TEXT, cursor INTEGER,
          done INTEGER DEFAULT 0, PRIMARY KEY(symbol,day,start,kind));
        CREATE TABLE IF NOT EXISTS gap_ticks(
          id INTEGER PRIMARY KEY, symbol TEXT, day TEXT, start INTEGER, kind TEXT,
          ts INTEGER, price REAL, size REAL, bid REAL, ask REAL,
          bid_size REAL, ask_size REAL, exchange TEXT, conditions TEXT);
        CREATE INDEX IF NOT EXISTS gap_ticks_lookup ON gap_ticks(symbol,day,start,kind,ts,id);
        CREATE TABLE IF NOT EXISTS gap_tick_minutes(
          symbol TEXT, day TEXT, ts INTEGER, bin_cents INTEGER, big_size REAL,
          payload TEXT, PRIMARY KEY(symbol,day,ts,bin_cents,big_size));
        CREATE TABLE IF NOT EXISTS gap_tick_built(
          symbol TEXT, day TEXT, start INTEGER, bin_cents INTEGER, big_size REAL,
          PRIMARY KEY(symbol,day,start,bin_cents,big_size));
        """)
        self.cache={}
        self.retry={}
        self.failures={}
        self.route_retry={}
        self.next_request=0.
        self.save_samples=deque(maxlen=256)
        self.build_samples=deque(maxlen=256)

    def processing_metrics(self):
        out={}
        for name,samples in (("save",self.save_samples),("build",self.build_samples)):
            out[f"tick_{name}_samples"]=len(samples)
            if samples:
                values=sorted(samples)
                out[f"tick_{name}_p95_ms"]=round(values[(95*len(values)+99)//100-1],2)
        return out

    def candidates(self,flow,recovered,now=None, futures=False,historical=False):
        now=int(time.time()) if now is None else now
        if futures or historical:
            return {ts for ts in recovered if flow.day_fn(ts)==flow.day and ts not in flow.bars
                    and ts//WINDOW*WINDOW+WINDOW<=now//60*60}
        if not flow.bars or flow.day!=day_et(now):
            return set()
        lo,hi=session_start(flow),max(flow.bars)
        return {ts for ts in recovered if lo<=ts<hi and ts not in flow.bars
                and ts//WINDOW*WINDOW+WINDOW<=now//60*60}

    def schedule(self,symbol,flow,recovered,now=None,futures=False,historical=False):
        starts=sorted({ts//WINDOW*WINDOW for ts in self.candidates(flow,recovered,now,futures,historical)})
        if starts:
            existing=set(self.db.execute("SELECT start,kind FROM gap_tick_jobs WHERE symbol=? AND day=?",(symbol,flow.day)))
            missing=[(symbol,flow.day,start,kind,start) for start in starts
                     for kind in ("BID_ASK","TRADES") if (start,kind) not in existing]
            if missing:
                with self.db:
                    self.db.executemany("INSERT OR IGNORE INTO gap_tick_jobs VALUES(?,?,?,?,?,0)",missing)
        return starts

    def next_job(self,symbol,flow,recovered,futures=False,newest_first=False,historical=False,scheduled_starts=None):
        starts=set(self.schedule(symbol,flow,recovered,futures=futures,historical=historical)
                   if scheduled_starts is None else scheduled_starts)
        now=time.monotonic()
        if now<self.route_retry.get(symbol,0):return None
        direction="DESC" if newest_first else "ASC"
        for start,kind,cursor in self.db.execute("""SELECT start,kind,cursor
             FROM gap_tick_jobs WHERE symbol=? AND day=? AND done=0
             ORDER BY start """+direction+",CASE kind WHEN 'BID_ASK' THEN 0 ELSE 1 END",(symbol,flow.day)):
            if start in starts and now>=self.retry.get((symbol,flow.day,start,kind),0):
                return (symbol,flow.day,start,kind,cursor)
        return None

    def save_page(self,job,page):
        symbol,day,start,kind,cursor=job
        end=start+WINDOW
        if not page:
            return False
        last=max(int(t.time.timestamp()) for t in page)
        if last<cursor:
            return False
        rows=[]
        for tick in page:
            ts=int(tick.time.timestamp())
            if not cursor<=ts<end:
                continue
            if kind=="TRADES":
                p,v=float(tick.price),float(tick.size)
                if not (math.isfinite(p) and math.isfinite(v) and p>0 and v>0):
                    continue
                values=(p,v,None,None,None,None,str(tick.exchange),str(tick.specialConditions))
            else:
                b,a,bs,az=map(float,(tick.priceBid,tick.priceAsk,tick.sizeBid,tick.sizeAsk))
                if not all(math.isfinite(x) for x in (b,a,bs,az)):
                    continue
                values=(None,None,b,a,bs,az,"","")
            rows.append((symbol,day,start,kind,ts,*values))
        nxt=min(end,last+1)
        # Cursor and page are one atomic transaction; identical genuine prints
        # within a second are preserved rather than deduplicated by price/size.
        started=time.perf_counter()
        try:
            with self.db:
                changed=self.db.execute("""UPDATE gap_tick_jobs SET cursor=?,done=?
                    WHERE symbol=? AND day=? AND start=? AND kind=? AND cursor=? AND done=0""",
                    (nxt,int(nxt>=end),symbol,day,start,kind,cursor)).rowcount
                if changed!=1:
                    return False
                self.db.executemany("""INSERT INTO gap_ticks
                    (symbol,day,start,kind,ts,price,size,bid,ask,bid_size,ask_size,exchange,conditions)
                    VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""",rows)
        finally:self.save_samples.append((time.perf_counter()-started)*1000)
        return True

    def build(self,symbol,flow,starts):
        # Only publish windows with BOTH streams reaching the boundary.
        for start in starts:
            key=(symbol,flow.day,start,flow.bin_cents,flow.big_size)
            if self.db.execute("SELECT 1 FROM gap_tick_built WHERE symbol=? AND day=? AND start=? AND bin_cents=? AND big_size=?",key).fetchone():
                continue
            if self.db.execute("SELECT count(*) FROM gap_tick_jobs WHERE symbol=? AND day=? AND start=? AND done=1",key[:3]).fetchone()[0]!=2:
                continue
            started=time.perf_counter()
            qs=iter(self.db.execute("""SELECT ts,bid,ask FROM gap_ticks
                WHERE symbol=? AND day=? AND start=? AND kind='BID_ASK' ORDER BY ts,id""",key[:3]))
            q=next(qs,None)
            prev=None
            mins={}
            for ts,p,v in self.db.execute("""SELECT ts,price,size FROM gap_ticks
                WHERE symbol=? AND day=? AND start=? AND kind='TRADES' ORDER BY ts,id""",key[:3]):
                while q and q[0]<ts:
                    prev=q
                    q=next(qs,None)
                # Same-second sequencing is not known; strictly earlier quote only.
                side=classify(p,prev[1],prev[2],ts-prev[0]) if prev else "unknown"
                minute=ts//60*60
                if minute not in mins:
                    mins[minute]=Flow(flow.bin_cents,flow.big_size,day_fn=flow.day_fn)
                mins[minute].add(ts,p,v,side)
            with self.db:
                for ts,f in mins.items():
                    s=f.snapshot(1)
                    if not s["bars"]:
                        continue
                    payload=dict(bar=s["bars"][0],volumes=s["volumes"],trades=s["trades"],
                                 bubbles=s["bubbles"],profile=s["profile"])
                    self.db.execute("INSERT OR REPLACE INTO gap_tick_minutes VALUES(?,?,?,?,?,?)",
                        (symbol,flow.day,ts,flow.bin_cents,flow.big_size,json.dumps(payload,separators=(",",":"))))
                self.db.execute("INSERT INTO gap_tick_built VALUES(?,?,?,?,?)",key)
            self.build_samples.append((time.perf_counter()-started)*1000)
            self.cache.pop((symbol,flow.day,flow.bin_cents,flow.big_size),None)
            LOG.info("TICKFILL | %s | window complete, recovered_minutes=%d, day=%s, start=%d",symbol,len(mins),flow.day,start)

    def ready(self,symbol,flow):
        key=(symbol,flow.day,flow.bin_cents,flow.big_size)
        if key not in self.cache:
            self.cache[key]={ts:json.loads(payload) for ts,payload in self.db.execute(
                """SELECT ts,payload FROM gap_tick_minutes
                WHERE symbol=? AND day=? AND bin_cents=? AND big_size=?""",key)}
            # Keep the two displayed sessions cached, rather than evicting each on every chart poll.
            keep=set(sorted((k for k in self.cache if k[0]==symbol and k[2:]==key[2:]),key=lambda k:k[1])[-2:])
            for old in list(self.cache):
                if old[0]==symbol and old not in keep:
                    del self.cache[old]
        return self.cache[key]

    def defer(self,job,reason):
        key=job[:4]
        n=min(7,self.failures.get(key,0)+1)
        self.failures[key]=n
        delay=min(3600,300*2**(n-1))
        now=time.monotonic()
        if reason in ("permission","unsupported"):
            delay=max(delay,1800)
            self.route_retry[job[0]]=now+delay
        elif reason=="pacing":
            delay=max(delay,600)
            self.next_request=max(self.next_request,now+delay)
        self.retry[key]=now+delay
        return delay

    async def one_page(self,ib,contract,job,futures=False,historical=False):
        # Global pacing across all symbols; BID_ASK is counted twice by IBKR.
        delay=self.next_request-time.monotonic()
        if delay>0:
            # During a long pacing cooldown return to the scheduler, not a long sleep.
            if delay>PACE:return
            await asyncio.sleep(delay)
        from .resource_guard import GUARD
        if maintenance_active() or GUARD.sample():return
        self.next_request=time.monotonic()+PACE
        symbol,day,start,kind,cursor=job
        if not (futures or historical) and day!=day_et(time.time()):
            return
        started=time.monotonic()
        LOG.info("TICKFILL | %s | %s request day=%s start=%d cursor=%d",symbol,kind,day,start,cursor)
        try:
            page=await asyncio.wait_for(ib.reqHistoricalTicksAsync(
                contract,datetime.fromtimestamp(cursor,timezone.utc),"",PAGE,kind,False,False),45)
            elapsed=int((time.monotonic()-started)*1000)
            if not self.save_page(job,page):
                delay=self.defer(job,"empty")
                LOG.info("TICKFILL | %s | %s empty/unverified; retry_s=%d elapsed_ms=%d",symbol,kind,delay,elapsed)
            else:
                self.failures.pop(job[:4],None)
                self.retry.pop(job[:4],None)
                LOG.info("TICKFILL | %s | %s response ticks=%d elapsed_ms=%d",symbol,kind,len(page),elapsed)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            delay=self.defer(job,history_error(exc)[1])
            log_history_error("TICKFILL",symbol,kind,exc,int((time.monotonic()-started)*1000),delay)

from .historical_merge import historical_footprints,footprint_values

def merge_tick_data(s,flow,recovered,ready,minutes,futures=False,historical=False):
    # Only use historical ticks for minutes missing from the live tick flow.
    # Official recovered OHLCV remains authoritative for displayed candles.
    lo=session_start(flow)
    hi=max(flow.bars) if flow.bars else 0
    valid={ts:d for ts,d in ready.items() if (futures or historical or lo<=ts<hi) and ts in recovered and ts not in flow.bars}
    s["tick_backfilled_minutes"]=len(valid)
    s["tick_pending_minutes"]=max(0,s.get("backfilled_minutes",0)-len(valid))
    s["historical_trades"]=sum(d["trades"] for d in valid.values())
    s["historical_tick_volume"]=sum(sum(d["volumes"].values()) for d in valid.values())
    if not valid:
        return s
    bars={b["time"]:b for b in s["bars"]}
    # Do not mutate the live Flow's volumes or cached historical payload.
    volumes=dict(s["volumes"])
    profile={round(r["price"]*100):dict(r) for r in s["profile"]}
    bubbles=list(s["bubbles"])
    groups={}
    for ts,d in valid.items():
        groups.setdefault(ts//(minutes*60)*(minutes*60),[]).append(d)
        for side,v in d["volumes"].items():
            volumes[side]+=v
        for r in d["profile"]:
            k=round(r["price"]*100)
            a=profile.setdefault(k,dict(price=k/100,volume=0.,delta=0.,buy=0.,sell=0.,unknown=0.))
            for field in ("volume","delta","buy","sell","unknown"):
                a[field]+=r[field]
        bubbles.extend(dict(b,source="historical") for b in d["bubbles"])
    historical_values=historical_footprints(groups,bars,minutes)
    for key,parts in groups.items():
        b=bars.get(key)
        if not b:continue
        cached=historical_values.get(key)
        b["delta"]=(b["delta"] or 0)+(cached["delta"] if cached is not None else sum(d["bar"]["delta"] for d in parts))
        b["unknown"]=(b["unknown"] or 0)+(cached["unknown"] if cached is not None else sum(d["bar"]["unknown"] for d in parts))
        b["tick_backfilled_minutes"]=len(parts)
        b["footprint"]=cached["footprint"] if cached is not None else footprint_values(parts,b["footprint"])
    rows=[profile[k] for k in sorted(profile)]
    s.update(volumes=volumes,profile=rows,levels=value_area(rows),
             trades=s["trades"]+s["historical_trades"],
             bubbles=sorted(bubbles,key=lambda b:b["time"]))
    return s
