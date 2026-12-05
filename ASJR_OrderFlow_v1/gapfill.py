"""Nonblocking historical OHLCV gap recovery; never synthesise order flow."""
import asyncio
import logging
import math
import os
import time
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
from engine import day_et, session_start
from tickbackfill import TickBackfill, merge_tick_data
from referencefill import ReferenceFill, merge_chart_history

LOG = logging.getLogger("orderflow")
ET = ZoneInfo("America/New_York")

def missing_minutes(flow, recovered, now=None):
    now = int(time.time()) if now is None else now
    if not flow.bars or flow.day != day_et(now):
        return set()
    lo, hi = session_start(flow), min(max(flow.bars), now//60*60)
    return {ts for ts in range(lo,hi,60)
            if ts not in flow.bars and ts not in recovered
            and 4 <= datetime.fromtimestamp(ts,ET).hour < 20}

def merge_snapshot(flow, recovered, minutes, now=None):
    s = flow.snapshot(minutes)
    if not flow.bars:
        return dict(s,backfilled_minutes=0,missing_minutes=0,backfill_volume=0.)
    lo,hi=session_start(flow),max(flow.bars)
    recovered={ts:b for ts,b in recovered.items() if lo<=ts<hi and ts not in flow.bars}
    groups={}
    for ts,b in sorted({**recovered,**flow.bars}.items()):
        groups.setdefault(ts//(minutes*60)*(minutes*60),[]).append((ts,b))
    original={b["time"]:b for b in s["bars"]}
    result=[]
    for key,parts in sorted(groups.items()):
        a=original.get(key,{}).copy()
        n=sum(ts in recovered for ts,b in parts)
        a.update(time=key,open=parts[0][1]["open"],close=parts[-1][1]["close"],
            high=max(b["high"] for _,b in parts),low=min(b["low"] for _,b in parts),
            volume=sum(b["volume"] for _,b in parts),
            backfill_minutes=n,captured_minutes=len(parts)-n,
            backfill_volume=sum(b["volume"] for ts,b in parts if ts in recovered),
            source="historical" if n==len(parts) else "mixed" if n else "captured")
        a.setdefault("delta",None)
        a.setdefault("unknown",None)
        a.setdefault("footprint",[])
        result.append(a)
    s.update(bars=result,backfilled_minutes=len(recovered),
        missing_minutes=len(missing_minutes(flow,recovered,now)),
        backfill_volume=sum(b["volume"] for b in recovered.values()))
    return s

class GapFill:
    def __init__(self, db):
        self.db=db
        self.db.execute("""CREATE TABLE IF NOT EXISTS candle_backfill(
            symbol TEXT NOT NULL, day TEXT NOT NULL, ts INTEGER NOT NULL,
            open REAL NOT NULL, high REAL NOT NULL, low REAL NOT NULL,
            close REAL NOT NULL, volume REAL NOT NULL,
            PRIMARY KEY(symbol,ts))""")
        self.db.commit()
        self.cache={}
        self.last_attempt={}
        self.running_symbol=None
        self.running_task=None
        self.reference=ReferenceFill(db)
        self.tickfill=TickBackfill(db) if os.getenv('OF_TICK_BACKFILL','1')!='0' else None

    def rows(self,symbol,day):
        key=(symbol,day)
        if key not in self.cache:
            self.cache[key]={r[0]:dict(zip(
                ("time","open","high","low","close","volume"),r))
                for r in self.db.execute("""SELECT ts,open,high,low,close,volume
                    FROM candle_backfill WHERE symbol=? AND day=? ORDER BY ts""",key)}
            for old in list(self.cache):
                if old[0]==symbol and old!=key:
                    del self.cache[old]
        return self.cache[key]

    def store(self,symbol,flow,bars,now=None):
        wanted=missing_minutes(flow,self.rows(symbol,flow.day),now)
        rows=[]
        for b in bars:
            if not isinstance(b.date,datetime) or b.date.tzinfo is None:
                continue
            ts=int(b.date.timestamp())
            if ts not in wanted:
                continue
            o,h,l,c,v=map(float,(b.open,b.high,b.low,b.close,b.volume))
            if not all(math.isfinite(x) for x in (o,h,l,c,v)):
                continue
            if not (0<l<=min(o,c)<=max(o,c)<=h and v>=0):
                continue
            rows.append((symbol,flow.day,ts,o,h,l,c,v))
        if not rows:
            return 0
        self.db.executemany("""INSERT OR IGNORE INTO candle_backfill
             (symbol,day,ts,open,high,low,close,volume) VALUES(?,?,?,?,?,?,?,?)""",rows)
        self.db.commit()
        self.cache.pop((symbol,flow.day),None)
        return len(rows)

    def cancel_symbol(self,symbol):
        if self.running_symbol==symbol and self.running_task and not self.running_task.done():
            self.running_task.cancel()

    async def run(self,collector):
        # A separate async task and on-demand API client isolate historical
        # errors from the live subscription. No additional broker login.
        from ib_insync import IB
        while True:
            for symbol,(contract,kinds) in list(collector.active.items()):
                if (collector.state!="CONNECTED" or not kinds or symbol in collector.errors
                        or not collector.enabled.get(symbol,False) or symbol not in collector.desired()):
                    continue
                flow=collector.flow(symbol)
                is_future=collector.futures.get(symbol,False)
                future_key=collector.storage_key(symbol)
                future_job=collector.future_fill.next_job(future_key) if is_future else None
                recovered={} if is_future else self.rows(symbol,flow.day)
                wanted=set() if is_future else missing_minutes(flow,recovered)
                now=time.monotonic()
                candle_due=bool(wanted) and now-self.last_attempt.get(symbol,-1e9)>=300
                refjob=None if is_future else self.reference.next_job(symbol)
                job=None
                if self.tickfill and is_future:
                    for tickflow,tickrows in collector.future_fill.tick_inputs_all(future_key,flow):
                        starts=self.tickfill.schedule(future_key,tickflow,tickrows,futures=True)
                        self.tickfill.build(future_key,tickflow,starts)
                        if future_job is None and job is None:
                            job=self.tickfill.next_job(future_key,tickflow,tickrows,futures=True,newest_first=True)
                elif self.tickfill:
                    starts=self.tickfill.schedule(symbol,flow,recovered)
                    self.tickfill.build(symbol,flow,starts)
                    if not candle_due and refjob is None:
                        job=self.tickfill.next_job(symbol,flow,recovered)
                if not candle_due and refjob is None and job is None and future_job is None:
                    continue
                if candle_due:
                    self.last_attempt[symbol]=now
                async def recover_one():
                    historical=IB()
                    historical.RaiseRequestErrors=True
                    try:
                        await historical.connectAsync(
                            os.getenv("OF_IB_HOST","127.0.0.1"),
                            int(os.getenv("OF_IB_PORT","4002")),
                            clientId=int(os.getenv("OF_BACKFILL_CLIENT_ID","184")),
                            timeout=10,readonly=True)
                        if not collector.enabled.get(symbol,False):
                            return
                        if is_future:
                            if future_job is not None:
                                await collector.future_fill.recover(historical,contract,future_key,future_job)
                            elif job is not None:
                                await self.tickfill.one_page(historical,contract,job,futures=True)
                        elif candle_due:
                            # OHLCV has priority; no concurrent history requests.
                            end=max(wanted)+60
                            span=end-min(wanted)
                            duration="1 D" if span>3600 else "3600 S"
                            bars=await historical.reqHistoricalDataAsync(
                                contract,endDateTime=datetime.fromtimestamp(end,timezone.utc),
                                durationStr=duration,barSizeSetting="1 min",whatToShow="TRADES",
                                useRTH=False,formatDate=2,keepUpToDate=False,timeout=25)
                            if collector.enabled.get(symbol,False) and collector.flows.get(symbol) is flow:
                                n=self.store(symbol,flow,bars)
                                LOG.info("GAPFILL | %s | recovered_minutes=%d",symbol,n)
                        elif refjob is not None:
                            await self.reference.recover(historical,contract,symbol,refjob)
                        elif job is not None:
                            await self.tickfill.one_page(historical,contract,job)
                    except asyncio.CancelledError:
                        raise
                    except Exception as exc:
                        LOG.warning("GAPFILL | %s | request failed: %s",symbol,type(exc).__name__)
                    finally:
                        historical.disconnect()
                self.running_symbol=symbol
                self.running_task=asyncio.create_task(recover_one())
                try:
                    # Cancelling a disabled ticker must not stop the parent worker.
                    await asyncio.gather(self.running_task,return_exceptions=True)
                finally:
                    self.running_symbol=None
                    self.running_task=None
                await asyncio.sleep(15)
            await asyncio.sleep(5)

    def snapshot(self,symbol,flow,minutes,now=None):
        recovered=self.rows(symbol,flow.day)
        s=merge_snapshot(flow,recovered,minutes,now)
        if self.tickfill:
            s=merge_tick_data(s,flow,recovered,self.tickfill.ready(symbol,flow),minutes)
        s.update(self.reference.snapshot(symbol,flow.bin_cents,now))
        # Keep PDH/PDL/OVH/OVL; never expose stale D-1-only estimates as swing levels.
        refs={k:v for k,v in s["reference_levels"].items() if not k.endswith("_est")}
        swing=self.reference.swing_profile(symbol,flow,recovered,minutes,now)
        s["swing_profile"]=swing
        s["reference_levels"]=refs
        if swing:
            refs.update({k+"_est":swing[k] for k in ("poc","vah","val")})
        s["reference_status"]=s["reference_status"].replace("VP estimate: minute WAP",
            "VP estimate: full swing, 100 rows, 70% VA")
        return merge_chart_history(s,self.reference.chart_history(symbol,minutes,now))
