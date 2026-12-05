"""Paced, resumable historical trade/quote recovery from known OHLCV gaps."""
import asyncio
import json
import logging
import math
import time
from datetime import datetime, timezone
from engine import Flow, classify, day_et, value_area, session_start
from maintenance import active as maintenance_active

LOG=logging.getLogger("orderflow")
PAGE=1000
WINDOW=300
PACE=25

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
        self.next_request=0.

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
        for start in starts:
            for kind in ("BID_ASK","TRADES"):
                self.db.execute("INSERT OR IGNORE INTO gap_tick_jobs VALUES(?,?,?,?,?,0)",
                    (symbol,flow.day,start,kind,start))
        self.db.commit()
        return starts

    def next_job(self,symbol,flow,recovered,futures=False,newest_first=False,historical=False):
        starts=set(self.schedule(symbol,flow,recovered,futures=futures,historical=historical))
        now=time.monotonic()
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
        with self.db:
            self.db.executemany("""INSERT INTO gap_ticks
                (symbol,day,start,kind,ts,price,size,bid,ask,bid_size,ask_size,exchange,conditions)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""",rows)
            self.db.execute("""UPDATE gap_tick_jobs SET cursor=?,done=?
                WHERE symbol=? AND day=? AND start=? AND kind=? AND cursor=?""",
                (nxt,int(nxt>=end),symbol,day,start,kind,cursor))
        return True

    def build(self,symbol,flow,starts):
        # Only publish windows with BOTH streams reaching the boundary.
        for start in starts:
            key=(symbol,flow.day,start,flow.bin_cents,flow.big_size)
            if self.db.execute("SELECT 1 FROM gap_tick_built WHERE symbol=? AND day=? AND start=? AND bin_cents=? AND big_size=?",key).fetchone():
                continue
            if self.db.execute("SELECT count(*) FROM gap_tick_jobs WHERE symbol=? AND day=? AND start=? AND done=1",key[:3]).fetchone()[0]!=2:
                continue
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

    async def one_page(self,ib,contract,job,futures=False,historical=False):
        # Global pacing across all symbols; BID_ASK is counted twice by IBKR.
        delay=self.next_request-time.monotonic()
        if delay>0:
            await asyncio.sleep(delay)
        from resource_guard import GUARD
        if maintenance_active() or GUARD.sample():return
        self.next_request=time.monotonic()+PACE
        symbol,day,start,kind,cursor=job
        if not (futures or historical) and day!=day_et(time.time()):
            return
        try:
            if cursor==start:LOG.info("TICKFILL | %s | %s window start day=%s start=%d",symbol,kind,day,start)
            page=await asyncio.wait_for(ib.reqHistoricalTicksAsync(
                contract,datetime.fromtimestamp(cursor,timezone.utc),"",PAGE,kind,False,False),45)
            if not self.save_page(job,page):
                self.retry[job[:4]]=time.monotonic()+300
                LOG.info("TICKFILL | %s | %s empty/unverified; retry",symbol,kind)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            self.retry[job[:4]]=time.monotonic()+300
            LOG.warning("TICKFILL | %s | %s request failed: %s",symbol,kind,type(exc).__name__)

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
    for key,parts in groups.items():
        b=bars.get(key)
        if not b:
            continue
        fp={r["cents"]:dict(r) for r in b["footprint"]}
        b["delta"]=(b["delta"] or 0)+sum(d["bar"]["delta"] for d in parts)
        b["unknown"]=(b["unknown"] or 0)+sum(d["bar"]["unknown"] for d in parts)
        b["tick_backfilled_minutes"]=len(parts)
        for d in parts:
            for r in d["bar"]["footprint"]:
                a=fp.setdefault(r["cents"],dict(cents=r["cents"],buy=0.,sell=0.,unknown=0.))
                for side in ("buy","sell","unknown"):
                    a[side]+=r[side]
        b["footprint"]=[fp[k] for k in sorted(fp)]
    rows=[profile[k] for k in sorted(profile)]
    s.update(volumes=volumes,profile=rows,levels=value_area(rows),
             trades=s["trades"]+s["historical_trades"],
             bubbles=sorted(bubbles,key=lambda b:b["time"]))
    return s
