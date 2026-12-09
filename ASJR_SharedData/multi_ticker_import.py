"""Phase B2: one-owner secondary streaming integration (opt-in candidate only).

No runtime initialization or broker connection at module import. Existing
HistorySession is the sole scheduler/lease for initial streams and recovery.
"""
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
import asyncio
import os
import time
import sqlite3
from .ticker_registry import RegistryStore, PRIMARY_FUTURES
from .candle_worker import CandleStore, CandleWorker, RecoveryWindow
from .referencefill import schedule_sessions, clock
from .history_session import HistoryDeferred
from .health import atomic_json
from .secondary_chart import SecondaryCharts

ET=ZoneInfo("America/New_York")
CALENDAR_REFRESH=1800
GAP_CHECK=300
ERROR_RETRY=60
CANDLE_HOLD="secondary_candle_persistence_hold.json"

def session_plan(con_id,sessions,now):
    """Use broker dates and windows; never assume a holiday/overnight session.
    Restrict secondary stock/ETF scope to 04:00–20:00 ET SMART.
    """
    cutoff=int(now)//60*60
    target=datetime.fromtimestamp(now,ET).date().isoformat()
    by_day={}
    for day,a,b in sessions:
        if day>target:continue
        lo=max(a,clock(day,4));hi=min(b,clock(day,20))
        lo=(lo+59)//60*60;hi=hi//60*60
        if lo<hi:by_day.setdefault(day,[]).append((lo,hi))
    previous=max((d for d in by_day if d<target),default=None)
    windows=[]
    for day in (previous,target):
        if day not in by_day:continue
        merged=[]
        for a,b in sorted(by_day[day]):
            if merged and a<=merged[-1][1]:
                merged[-1]=(merged[-1][0],max(b,merged[-1][1]))
            else:merged.append((a,b))
        for a,b in merged:
            stop=min(b,cutoff)
            if stop>a:windows.append(RecoveryWindow(con_id,day,a,stop))
    is_open=any(a<=now<b for a,b in by_day.get(target,[]))
    return dict(target=target,previous=previous,current_known=target in by_day,
                open=is_open,windows=windows)

def stock_contract(meta):
    from ib_insync import Stock
    return Stock(meta.symbol,"SMART","USD",conId=meta.con_id,primaryExchange=meta.primary_exchange)

class MultiTickerImport:
    def __init__(self,owner,registry,clock_fn=time.time,mono=time.monotonic,contract_for=stock_contract):
        self.owner=owner
        if os.path.lexists(owner.runtime/CANDLE_HOLD):
            raise RuntimeError("Secondary candle persistence hold; reviewed recovery required")
        self.clock,self.mono,self.contract_for=clock_fn,mono,contract_for
        self.store=RegistryStore(owner.runtime)
        self.worker=CandleWorker(CandleStore(owner.db),clock_fn,mono)
        self.registry=registry
        self.worker.apply_registry(registry)
        self.calendar={}
        self.calendar_retry={}
        self.plans={}
        self.next_check=0.
        self.next_reload=0.
        self.registry_error=False
        self.reset_ids=set()
        self.pacing_pending=False
        self.paused=False
        self.turn=0
        self.charts=SecondaryCharts(self)

    def secondary(self,symbol):
        return next((x.instrument for x in self.registry.secondary if x.instrument.symbol==symbol),None)

    def all_symbols(self):
        return [p.symbol for p in self.registry.primary]+[x.instrument.symbol for x in self.registry.secondary]

    def chart_state(self,symbol,minutes):
        meta=self.secondary(symbol)
        if meta is None:raise ValueError("Unknown secondary ticker")
        return self.charts.snapshot(meta,minutes,self.clock())

    def primary_settings(self):
        return ({p.symbol:p.enabled for p in self.registry.primary},
                {p.symbol:p.symbol in PRIMARY_FUTURES for p in self.registry.primary})

    def reload(self):
        if self.mono()<self.next_reload:return
        self.next_reload=self.mono()+2
        try:
            r=self.store.load()
            if r.revision<self.registry.revision or (r.revision==self.registry.revision and r!=self.registry):
                raise ValueError("Registry revision mismatch")
            if len(r.desired_ticks())>self.owner.limit:
                raise ValueError("Primary stream limit exceeded")
        except (ValueError,OSError,TypeError):
            self.registry_error=True
            return
        self.registry_error=False
        if r==self.registry:return
        self.registry=r
        self.worker.apply_registry(r)
        settings,types=self.primary_settings()
        selected=self.owner.selected
        self.owner.apply_watchlist(settings,types)
        if self.secondary(selected) is not None:self.owner.selected=selected
        for k in list(self.calendar):
            if k not in self.worker.desired:self.calendar.pop(k,None)
        for k in list(self.calendar_retry):
            if k not in self.worker.desired:self.calendar_retry.pop(k,None)
        for k in list(self.plans):
            if k not in self.worker.desired:self.plans.pop(k,None)
        self.next_check=0

    def connectivity(self,code):
        if code in (1100,1101,1300,10197):
            self.paused=True
            self.worker.accept_updates=False
            self.worker.updated.clear()
            self.worker.epoch+=1
            self.next_check=0
        elif code==1102 and not self.owner.reconnect_required and not self.owner.port_blocked:
            self.paused=False
            self.worker.accept_updates=True
            self.next_check=0

    def connected(self):
        self.paused=False
        self.worker.accept_updates=True
        self.next_check=0

    def disconnected(self):
        if self.owner.ib and self.owner.ib.isConnected():
            raise RuntimeError("Old live socket not confirmed disconnected")
        self.worker.disconnected()
        self.paused=True
        self.worker.accept_updates=False
        self.reset_ids.clear()
        self.next_check=0

    def broker_error(self,req_id,code,msg,contract):
        if code==162 and "pacing" in str(msg).lower():
            self.pacing_pending=True
        if code==10225 or code in (101,162,200,354,420,10089,10167,10186,10189):
            for key,(bars,_,_) in self.worker.active.items():
                if getattr(bars,"reqId",None)==req_id:
                    self.reset_ids.add(req_id)
                    self.worker.errors[key]="BROKER "+str(code)
                    self.worker.updated.pop(key,None)
                    return True
        return False

    def _plan(self,key):
        entry=self.calendar.get(key)
        if entry is None:return
        plan=session_plan(key,entry[1],self.clock())
        self.plans[key]=plan
        allowed={(w.day,w.start) for w in plan["windows"]}
        # Drop only obsolete date windows after a valid broker calendar response.
        for w in list(self.worker.windows):
            if w.con_id==key and (w.day,w.start) not in allowed:
                self.worker.windows.pop(w,None);self.worker.retry.pop(w,None)
        # Avoid requeuing fully stored windows on every five-minute check.
        needed=[]
        for w in plan["windows"]:
            if self.worker.store.missing(key,w.start,w.stop):
                needed.append(w)
            else:
                for old in list(self.worker.windows):
                    if (old.con_id,old.day,old.start)==(key,w.day,w.start):
                        self.worker.windows.pop(old,None);self.worker.retry.pop(old,None)
        self.worker.queue_windows(needed)

    def persist_fault(self):
        """Keep durable evidence until a separately reviewed recovery."""
        if self.worker.write_fault and not os.path.lexists(self.owner.runtime/CANDLE_HOLD):
            h=self.worker.health()
            atomic_json(self.owner.runtime/CANDLE_HOLD,dict(format=1,created=self.clock(),
                reason="secondary_candle_persistence_unverified",
                pending_rows=h["pending_rows"],dropped=h["dropped"]))

    def maintenance(self):
        """Fast owner-loop work, no new broker requests or sleeps."""
        self.reload()
        if self.owner.ib and self.owner.ib.isConnected():
            for key,(_,_,meta) in list(self.worker.active.items()):
                if self.worker.desired.get(key)!=meta:self.worker._cancel(self.owner.ib,key)
            for req_id in list(self.reset_ids):
                self.worker.bar_reset(self.owner.ib,req_id)
                self.reset_ids.discard(req_id)
        if self.worker.pending:
            try:self.worker.flush()
            except sqlite3.OperationalError:
                # Keep buffered rows and latch a visible fault; no silent data loss.
                pass
        self.persist_fault()
        if self.mono()>=self.next_check:
            self.next_check=self.mono()+GAP_CHECK
            for key in self.worker.desired:self._plan(key)

    def _calendar_due(self,key):
        entry=self.calendar.get(key)
        today=datetime.fromtimestamp(self.clock(),ET).date().isoformat()
        return (self.mono()>=self.calendar_retry.get(key,0) and
                (entry is None or entry[0]!=today or self.mono()-entry[2]>=CALENDAR_REFRESH))

    async def step(self,session):
        """At most one API operation; called by existing history scheduler.
        Rotate calendar/recovery; a failing symbol never monopolizes the queue.
        """
        if self.pacing_pending:
            session.next_due=max(session.next_due,session.clock()+600)
            self.pacing_pending=False
        if self.paused or self.registry_error or self.worker.write_fault or not session.allowed() or session.delay()>0:return False
        w=self.worker
        if not w.stream_busy and w.mono()>=w.next_stream and any(k not in w.active and w.mono()>=w.stream_retry.get(k,0) for k in w.desired):
            try:
                if not await session.ensure():return False
            except HistoryDeferred:return False
            except Exception:
                # Historical socket trouble must not restart the healthy tick owner.
                return True
            try:
                # Reserve the same durable global history budget before the
                # live client starts its keepUpToDate historical subscription.
                await session.external_request(lambda:w.reconcile(self.owner.ib,self.contract_for,session.allowed))
                return True
            except HistoryDeferred:return False
            except asyncio.CancelledError:
                # ib_insync may have sent a keepUpToDate request before cancellation.
                # Only a confirmed disconnect can fence unknown subscription ownership.
                self.owner.reconnect_required=True
                raise
            except Exception:
                # Unknown cancellation/ownership: reconnect live socket, never duplicate.
                self.owner.reconnect_required=True
                return True
        keys=list(w.desired)
        for key in keys:
            if not self._calendar_due(key):continue
            # Let a ready recovery window alternate with calendar work.
            if self.turn%2 and await w.recover_one(session,self.contract_for):
                self.turn+=1;return True
            try:
                if not await session.ensure():return False
                meta=w.desired[key];epoch=w.epoch
                schedule=await session.reqHistoricalScheduleAsync(self.contract_for(meta),10,
                    endDateTime=datetime.fromtimestamp(self.clock(),timezone.utc),useRTH=False)
                if epoch!=w.epoch or w.desired.get(key)!=meta:return True
                sessions=schedule_sessions(schedule)
                if not sessions:raise ValueError("Empty broker calendar")
                day=datetime.fromtimestamp(self.clock(),ET).date().isoformat()
                self.calendar[key]=(day,sessions,self.mono())
                self.calendar_retry.pop(key,None)
                self._plan(key)
            except HistoryDeferred:return False
            except Exception:
                self.calendar_retry[key]=self.mono()+ERROR_RETRY
            self.turn+=1
            return True
        return await w.recover_one(session,self.contract_for)

    def metrics(self):
        h=self.worker.health()
        stale=0;calendar_pending=0;errors=0
        now=self.clock()
        for key in self.worker.desired:
            plan=self.plans.get(key)
            if not plan or not plan["current_known"] or not plan["previous"]:
                calendar_pending+=1
            if plan and plan["open"] and (key not in self.worker.active or now-self.worker.updated.get(key,0)>90):
                stale+=1
            if key in self.worker.errors:errors+=1
        return dict(configured=h["configured"],active=h["active"],pending_rows=h["pending_rows"],
                    recovery_windows=h["recovery_windows"],dropped=h["dropped"],invalid=h["invalid"],
                    stored=h["stored"],write_fault=h["write_fault"],calendar_pending=calendar_pending,
                    stale_open=stale,errors=errors,registry_error=self.registry_error)
