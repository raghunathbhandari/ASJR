"""Nonblocking historical OHLCV gap recovery; never synthesise order flow."""
import asyncio
import fcntl
import logging
import math
import os
import sqlite3
import time
from datetime import datetime, timezone,timedelta
from copy import copy
from collections import deque
from zoneinfo import ZoneInfo
from .engine import Flow,day_et, session_start,active_profile_cache
from .chart_analytics import enrich_vwap,enrich_range,opening_range,equity_session
from .historical_merge import candle_values,historical_candles
from .tickbackfill import TickBackfill, merge_tick_data, log_history_error
from .referencefill import ReferenceFill, merge_chart_history
from .chartarchive import ChartArchive, START as ARCHIVE_START
from .sessionprofiles import previous_profile, current_profile
from .referencefill import smart_start, clock, overnight_bounds
from .december_ohlcv import DecemberCandles, allowed as history_allowed, floor_for, SYMBOLS
from .history_session import HistorySession, HistoryDeferred
from .repair_scope import load_scope,next_repair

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

def overnight_day(ts):
    d=datetime.fromtimestamp(ts,ET)
    return (d.date()+timedelta(days=int(d.hour>=18))).isoformat()

def merge_snapshot(flow, recovered, minutes, now=None, full=False):
    s = flow.snapshot(minutes)
    if not full:
        if not flow.bars:
            return dict(s,backfilled_minutes=0,missing_minutes=0,backfill_volume=0.)
        lo,hi=session_start(flow),max(flow.bars)
        recovered={ts:b for ts,b in recovered.items() if lo<=ts<hi and ts not in flow.bars}
    else:
        recovered={ts:b for ts,b in recovered.items() if ts not in flow.bars}
    groups={}
    for ts,b in sorted({**recovered,**flow.bars}.items()):
        groups.setdefault(ts//(minutes*60)*(minutes*60),[]).append((ts,b))
    original={b["time"]:b for b in s["bars"]}
    result=[]
    historical_values=historical_candles(groups,recovered,minutes)
    for key,parts in sorted(groups.items()):
        a=original.get(key,{}).copy()
        n=sum(ts in recovered for ts,b in parts)
        a.update(time=key,**(historical_values.get(key) or candle_values(parts)),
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

def history_priority(active):
    return sorted(active.items(),key=lambda item: 0 if item[0]=="MES" else 1)

class GapFill:
    def __init__(self, db, runtime=None):
        self.db=db
        self.db.execute("""CREATE TABLE IF NOT EXISTS candle_backfill(
            symbol TEXT NOT NULL, day TEXT NOT NULL, ts INTEGER NOT NULL,
            open REAL NOT NULL, high REAL NOT NULL, low REAL NOT NULL,
            close REAL NOT NULL, volume REAL NOT NULL,
            PRIMARY KEY(symbol,ts))""")
        self.db.commit()
        self.cache={}
        self.last_attempt={}
        self.connection_retry={}
        self.december=DecemberCandles(db,runtime)
        self.last_tick_symbol=None
        self.db_version=self.db.execute('PRAGMA data_version').fetchone()[0]
        self.version_source=None
        self.cache_invalidations=0
        self.running_symbol=None
        self.running_task=None
        self.history_session=None
        self.repair_scope_invalid=False
        self.scheduler_samples=deque(maxlen=256)
        self.reference=ReferenceFill(db)
        self.archive=ChartArchive(db)
        self.tickfill=TickBackfill(db) if os.getenv('OF_TICK_BACKFILL','1')!='0' else None

    def refresh_external(self,collector=None):
        writer=getattr(collector,"live_writer",None)
        m=writer.metrics() if writer is not None else {}
        # Use the writer's observation only while healthy and recent. Its own
        # live commits do not change its data_version. Main-loop history writes
        # and other connections still invalidate. On stale/missing observation
        # conservatively revert to this connection's data_version.
        if (m.get("status")=="READY" and m.get("external_version") is not None
                and m.get("external_observation_age_ms") is not None
                and m["external_observation_age_ms"]<=500):
            source=writer
            version=m["external_version"]
        else:
            source=None
            version=self.db.execute('PRAGMA data_version').fetchone()[0]
        if source is not self.version_source or version!=self.db_version:
            self.version_source=source
            self.db_version=version
            self.cache_invalidations+=1
            self.cache.clear()
            self.reference.cache.clear();self.reference.chart_cache.clear();self.reference.swing_cache.clear();self.reference.v2_rows.clear()
            self.archive.cache.clear()
            if self.tickfill:self.tickfill.cache.clear()
            if collector is not None:
                collector.future_fill.cache.clear()
                collector.future_fill.archive.cache.clear()

    def processing_metrics(self):
        out={"scheduler_samples":len(self.scheduler_samples)}
        if self.scheduler_samples:
            values=sorted(self.scheduler_samples)
            out.update(scheduler_p95_ms=round(values[(95*len(values)+99)//100-1],2),scheduler_max_ms=round(values[-1],2))
        if self.tickfill:out.update(self.tickfill.processing_metrics())
        return out

    @staticmethod
    def live_pressure(collector):
        writer=getattr(collector,"live_writer",None)
        if writer is None:return False
        m=writer.metrics()
        return (m["status"]!="READY" or m["pending"]>=max(1,m["capacity"]//4)
                or m["oldest_ms"]>=250)

    @staticmethod
    def is_busy(exc):
        return getattr(exc,"sqlite_errorcode",0)&255 in (sqlite3.SQLITE_BUSY,sqlite3.SQLITE_LOCKED)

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

    def stock_tick_inputs(self,symbol,flow,now=None):
        """Use known positive-volume reference minutes, live ticks take precedence."""
        groups={}
        for day,route,rows in self.reference.profile_minutes(symbol,now):
            groups.setdefault((day,route),{}).update(rows)
        # Also preserve existing D0 gap repair minutes for the active Flow.
        if flow.day:
            groups.setdefault((flow.day,"SMART"),{}).update(self.rows(symbol,flow.day))
        out=[]
        for (day,route),rows in sorted(groups.items(),reverse=True):
            key=symbol if route=="SMART" else route+":"+symbol
            base=flow if route=="SMART" and flow.day==day else Flow(flow.bin_cents,flow.big_size,day=day,
                       day_fn=overnight_day if route in ("OVERNIGHT","SMART_EVENING") else day_et)
            rows={ts:b for ts,b in rows.items() if ts not in flow.bars and base.day_fn(ts)==day}
            out.append((key,base,rows))
        return out

    def stock_tick_days(self,symbol,now=None):
        floor=floor_for(symbol,self.december.runtime)
        if not floor:return None
        anchor,_=self.reference.anchor(symbol,now)
        session=self.reference.session(symbol,anchor)
        return {d for d in (anchor,session[0] if session else "") if d>=floor}

    def cancel_symbol(self,symbol):
        if self.running_symbol==symbol and self.running_task and not self.running_task.done():
            self.running_task.cancel()

    def next_work(self,collector,now=None,monotonic=None):
        """Globally prioritize eligible candles; MES wins ties within a stage."""
        now=int(time.time()) if now is None else int(now)
        mono=time.monotonic() if monotonic is None else monotonic
        self.refresh_external(collector)
        active=[]
        candles=[]
        candidates=dict(collector.active)
        history_only=set()
        qualification=[]
        if self.december.runtime is not None and collector.state=="CONNECTED":
            for symbol in SYMBOLS:
                if symbol in candidates or not history_allowed(collector,symbol) or mono<self.connection_retry.get(symbol,0):continue
                cached=self.december.history_contracts.get(symbol)
                if cached and cached[0]==day_et(now):
                    candidates[symbol]=(cached[1],("history",))
                    history_only.add(symbol)
                else:
                    qualification.append((symbol,None,None,symbol!="COHR",None,"qualify_history",None))
        for symbol,(contract,kinds) in history_priority(candidates):
            if (collector.state!="CONNECTED" or not kinds or symbol in collector.errors
                    or not collector.enabled.get(symbol,False) or (symbol not in collector.desired() and symbol not in history_only)
                    or mono<self.connection_retry.get(symbol,0)):
                continue
            flow=collector.flow(symbol)
            is_future=collector.futures.get(symbol,False)
            key=collector.storage_key(symbol)
            item=(symbol,contract,flow,is_future,key)
            active.append(item)
            floor=floor_for(symbol,self.december.runtime)
            if is_future:
                job=collector.future_fill.next_job(key,now,min_day=floor)
                if job is not None:
                    rank=0 if job[0]=="schedule" else 1 if overnight_day(job[1])<overnight_day(now) else 3
                    candles.append((rank,item+("future",job)))
            else:
                refjob=self.reference.next_job(symbol,now,min_day=floor)
                if refjob is not None:
                    anchor,(segment,day,lo,hi)=refjob
                    rank=0 if segment=="schedule" else (1 if segment=="rth" else 2) if day<anchor else 3
                    candles.append((rank,item+("reference",refjob)))
                wanted=missing_minutes(flow,self.rows(symbol,flow.day),now)
                if wanted and (not floor or flow.day>=floor) and mono-self.last_attempt.get(symbol,-1e9)>=300:
                    candles.append((3,item+("gap",wanted)))
        # Stable min preserves MES-first order only for equivalent ready work.
        if qualification:return qualification[0]
        if candles:
            return min(candles,key=lambda entry:entry[0])[1]
        if not self.tickfill:
            return None
        selected=None
        tick_due=self.tickfill.next_request<=mono
        if self.last_tick_symbol in [i[0] for i in active]:
            pos=next(i for i,v in enumerate(active) if v[0]==self.last_tick_symbol)+1
            active=active[pos:]+active[:pos]
        if tick_due:
            try:
                scopes=load_scope(self.december.runtime,now)
            except (OSError,ValueError,TypeError,OverflowError):
                if not self.repair_scope_invalid:LOG.warning('SHARED IMPORT | reviewed repair scope invalid; coverage hold remains')
                self.repair_scope_invalid=True
            else:
                self.repair_scope_invalid=False
                if scopes:
                    repair=next_repair(self.tickfill,active,scopes,now)
                    if repair is not None:return repair
        for item in active:
            symbol,contract,flow,is_future,key=item
            floor=floor_for(symbol,self.december.runtime)
            if is_future:
                days=collector.future_fill.eligible_tick_days(key,floor) if floor else None
                for base,rows in collector.future_fill.tick_inputs_all(key,flow):
                    if days is not None and base.day not in days:continue
                    starts=self.tickfill.schedule(key,base,rows,futures=True)
                    self.tickfill.build(key,base,starts)
                    if selected is None and tick_due:
                        job=self.tickfill.next_job(key,base,rows,futures=True,newest_first=True,scheduled_starts=starts)
                        if job is not None:selected=item+("tick",job)
            else:
                days=self.stock_tick_days(symbol,now)
                for storage,base,rows in self.stock_tick_inputs(symbol,flow,now):
                    if days is not None and base.day not in days:continue
                    positive={ts:b for ts,b in rows.items() if b["volume"]>0}
                    starts=self.tickfill.schedule(storage,base,positive,historical=True)
                    self.tickfill.build(storage,base,starts)
                    if selected is None and tick_due:
                        job=self.tickfill.next_job(storage,base,positive,newest_first=True,historical=True,scheduled_starts=starts)
                        if job is not None:selected=item+("tick",job)
        return selected

    async def run(self,collector):
        # Independent live collector; only one read-only historical API request.
        from ib_insync import IB
        from .maintenance import active as maintenance_active
        from .resource_guard import GUARD
        allowed=lambda: not maintenance_active() and not GUARD.sample() and not self.live_pressure(collector) and collector.state=="CONNECTED"
        session=HistorySession(self.december.runtime,IB,allowed)
        self.history_session=session
        try:
            await self._run_history(collector,session)
        finally:
            session.close()

    async def _run_history(self,collector,session):
        from .maintenance import active as maintenance_active
        from .resource_guard import GUARD
        prefer_secondary=True
        while True:
            if collector.state!='CONNECTED' or maintenance_active() or GUARD.sample():
                session.close()
                await asyncio.sleep(15)
                continue
            session.release_idle()
            if self.live_pressure(collector) or session.delay()>0:
                await asyncio.sleep(1)
                continue
            multi=getattr(collector,"multi",None)
            if multi is not None and multi.pacing_pending:
                session.next_due=max(session.next_due,session.clock()+600)
                multi.pacing_pending=False
                continue
            # Fair alternation when both groups have work; one scheduler and
            # one durable request budget. No independent history task.
            if multi is not None and prefer_secondary:
                self.running_task=asyncio.create_task(multi.step(session))
                try:
                    outcome=await asyncio.gather(self.running_task,return_exceptions=True)
                    if isinstance(outcome[0],Exception):raise outcome[0]
                    if outcome[0] is True:
                        prefer_secondary=False
                        await asyncio.sleep(1)
                        continue
                finally:self.running_task=None
            prefer_secondary=True
            started=time.perf_counter()
            try:
                try:work=self.next_work(collector)
                finally:self.scheduler_samples.append((time.perf_counter()-started)*1000)
            except sqlite3.OperationalError as exc:
                if self.db.in_transaction:self.db.rollback()
                if not self.is_busy(exc):raise
                LOG.warning('SHARED IMPORT | history scheduler deferred: SQLite busy')
                await asyncio.sleep(1)
                continue
            if work is None:
                # Next iteration may service secondary even when primary is idle.
                await asyncio.sleep(1 if multi is not None else 5)
                continue
            symbol,contract,flow,is_future,future_key,kind,payload=work
            async def recover_one():
                if not session.allowed():return
                historical=session
                started=time.monotonic()
                operation="connect"
                try:
                    if not await session.ensure():return
                    if not session.allowed() or not collector.enabled.get(symbol,False):return
                    if not (symbol in collector.active and symbol in collector.desired()) and not (
                            history_allowed(collector,symbol) and self.december.runtime is not None):
                        return
                    if kind not in ("qualify_history","december"):
                        active_contract=collector.active.get(symbol)
                        if active_contract and active_contract[0].conId!=contract.conId:return
                    self.connection_retry.pop(symbol,None)
                    operation=kind
                    if kind=="tick":self.last_tick_symbol=symbol
                    if kind=="gap":self.last_attempt[symbol]=time.monotonic()
                    if kind=="qualify_history":
                        await self.december.qualify_history(historical,symbol,collector)
                    elif kind=="future":
                        operation="schedule" if payload[0]=="schedule" else "history"
                        await collector.future_fill.recover(historical,contract,future_key,payload)
                    elif kind=="reference":
                        await self.reference.recover(historical,contract,symbol,payload)
                    elif kind=="gap":
                        end=max(payload)+60
                        span=end-min(payload)
                        duration="1 D" if span>3600 else "3600 S"
                        bars=await historical.reqHistoricalDataAsync(
                            contract,endDateTime=datetime.fromtimestamp(end,timezone.utc),
                            durationStr=duration,barSizeSetting="1 min",whatToShow="TRADES",
                            useRTH=False,formatDate=2,keepUpToDate=False,timeout=25)
                        if collector.enabled.get(symbol,False) and collector.flows.get(symbol) is flow:
                            n=self.store(symbol,flow,bars)
                            LOG.info("GAPFILL | %s | recovered_minutes=%d",symbol,n)
                    elif kind=="tick":
                        target=contract
                        if not is_future and payload[0].startswith("OVERNIGHT:"):
                            target=copy(contract);target.exchange="OVERNIGHT"
                        await self.tickfill.one_page(historical,target,payload,
                                                     futures=is_future,historical=not is_future)
                except asyncio.CancelledError:
                    session.close()
                    raise
                except HistoryDeferred:
                    return
                except Exception as exc:
                    if isinstance(exc,sqlite3.Error) and self.db.in_transaction:self.db.rollback()
                    delay=0
                    if operation in ("connect","qualify_history"):
                        delay=60
                        self.connection_retry[symbol]=time.monotonic()+delay
                    log_history_error("GAPFILL",symbol,operation,exc,int((time.monotonic()-started)*1000),delay)
            self.running_symbol=symbol
            self.running_task=asyncio.create_task(recover_one())
            try:
                outcome=await asyncio.gather(self.running_task,return_exceptions=True)
                if isinstance(outcome[0],Exception):raise outcome[0]
            finally:
                self.running_symbol=None
                self.running_task=None
            # Retain original cycle spacing and 25-second global request gate.
            await asyncio.sleep(20)

    def snapshot(self,symbol,flow,minutes,now=None):
        recovered=self.rows(symbol,flow.day)
        inputs=self.stock_tick_inputs(symbol,flow,now)
        all_rows={ts:b for _,_,rows in inputs for ts,b in rows.items()}
        s=merge_snapshot(flow,all_rows,minutes,now,full=True)
        floor=floor_for(symbol,self.december.runtime)
        days=self.stock_tick_days(symbol,now)
        eligible=[(key,base,rows) for key,base,rows in inputs if days is None or base.day in days]
        wanted={ts:b for _,_,rows in eligible for ts,b in rows.items() if b["volume"]>0}
        candle_only=sum(sum(b["volume"]>0 for b in rows.values()) for _,base,rows in inputs if floor and base.day<floor)
        ready={}
        coverage=[]
        for key,base,rows in eligible:
            positive={ts:b for ts,b in rows.items() if b["volume"]>0}
            valid={ts:d for ts,d in (self.tickfill.ready(key,base) if self.tickfill else {}).items() if ts in positive}
            ready.update(valid)
            coverage.append(dict(day=base.day,route="SMART evening" if key.startswith("SMART_EVENING:") else "OVERNIGHT" if key.startswith("OVERNIGHT:") else "SMART",
                                 recovered_minutes=len(valid),pending_minutes=len(positive)-len(valid)))
        s=merge_tick_data(s,flow,wanted,ready,minutes,historical=True)
        s["tick_pending_minutes"]=len(wanted)-s["tick_backfilled_minutes"]
        s["tick_profile_days"]=sorted({base.day for _,base,_ in eligible})
        s["tick_coverage_by_day"]=coverage
        s["reference_chart_bars"]=sum(b["source"]=="historical" for b in s["bars"])
        s.update(self.reference.snapshot(symbol,flow.bin_cents,now))
        anchor,asof=self.reference.anchor(symbol,now)
        session=self.reference.session(symbol,anchor)
        if session:
            prev,a,b=session
            prior=self.reference.read(symbol,prev,a,b)
            check=self.db.execute("SELECT stop FROM reference_windows WHERE symbol=? AND day=? AND segment='rth' AND start=?",(symbol,prev,a)).fetchone()
            s["previous_session_profile"]=previous_profile(prev,prior,.01,"Previous RTH",bool(check and check[0]>=b))
        else:s["previous_session_profile"]=None
        lo,hi=smart_start(anchor),clock(anchor,20)
        on0,on1=overnight_bounds(anchor)
        def in_session(ts):
            return ts<=asof and (lo<=ts<hi or (anchor<"2026-12-07" and on0<=ts<on1))
        # Filter recovered ticks by logical trading day, not the combined swing scope.
        today_ready={ts:ready[ts] for _,base,rows in eligible if base.day==anchor
                     for ts in rows if ts in ready}
        s["current_session_profile"]=current_profile(anchor,flow,today_ready,in_session)
        # Keep PDH/PDL/OVH/OVL; never expose stale D-1-only estimates as swing levels.
        refs={k:v for k,v in s["reference_levels"].items() if not k.endswith("_est")}
        swing=self.reference.swing_profile(symbol,flow,recovered,minutes,now)
        s["swing_profile"]=swing
        s["reference_levels"]=refs
        if swing:
            refs.update({k+"_est":swing[k] for k in ("poc","vah","val")})
        s["reference_status"]=s["reference_status"].replace("VP estimate: minute WAP",
            "VP estimate: full swing, 100 rows, 70% VA")
        if floor:
            s["tick_candle_only_minutes"]=candle_only
            s["reference_status"]+=" | Before "+floor+": candle history only; "+str(candle_only)+" positive-volume minutes outside tick recovery"
        s["reference_status"]+=" | D/D-1 tick recovery: "+", ".join(
            f"{v['day']} {v['route']} {v['recovered_minutes']}/{v['recovered_minutes']+v['pending_minutes']}" for v in coverage)
        if floor:
            self.archive.add(s,symbol,minutes,ARCHIVE_START,upper=now,stock=True)
        if active_profile_cache() is not None:
            enrich_vwap(s,flow,ready,minutes,equity_session)
            current=self.db.execute('SELECT rth_start,rth_end FROM reference_calendar WHERE symbol=? AND day=?',(symbol,anchor)).fetchone()
            opening=opening_range(self.db,symbol,anchor,*current,asof) if current else None
            enrich_range(s,opening)
        return s
