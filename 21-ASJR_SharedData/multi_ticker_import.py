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
import math
from .ticker_registry import RegistryStore, PRIMARY_FUTURES, PRIMARY, QualifiedStock, symbol_key
from .candle_worker import CandleStore, CandleWorker, RecoveryWindow
from .referencefill import schedule_sessions, clock
from .history_session import HistoryDeferred
from .health import atomic_json
from .secondary_chart import SecondaryCharts
from .sessionlevels import trading_day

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
        self.add_jobs={}
        self.watch_cache=None
        self.watch_due=0.

    def secondary(self,symbol):
        return next((x.instrument for x in self.registry.secondary if x.instrument.symbol==symbol),None)

    def all_symbols(self):
        return [p.symbol for p in self.registry.primary]+[x.instrument.symbol for x in self.registry.secondary]

    def chart_state(self,symbol,minutes):
        meta=self.secondary(symbol)
        if meta is None:raise ValueError("Unknown secondary ticker")
        return self.charts.snapshot(meta,minutes,self.clock())

    def _apply(self,r):
        selected=self.owner.selected
        self.registry=r
        self.worker.apply_registry(r)
        settings,types=self.primary_settings()
        self.owner.apply_watchlist(settings,types)
        if self.secondary(selected) is not None:self.owner.selected=selected
        for mapping in (self.calendar,self.calendar_retry,self.plans):
            for k in list(mapping):
                if k not in self.worker.desired:mapping.pop(k,None)
        self.next_check=0
        self.watch_due=0

    def command(self,data):
        """Only registry/data controls, not orders or arbitrary contract metadata."""
        if not isinstance(data,dict):raise ValueError("Invalid ticker command")
        action=data.get("action");revision=data.get("revision")
        if type(revision) is not int or revision!=self.registry.revision:
            raise ValueError("Registry changed; reload")
        s=symbol_key(data.get("symbol"))
        if self.registry_error or self.worker.write_fault:raise ValueError("Registry or candle recovery hold")
        if action=="add" and set(data)=={"action","revision","symbol"}:
            if s in self.all_symbols() or s in PRIMARY:raise ValueError("Ticker already registered")
            if self.add_jobs.get(s,{}).get("state") in ("QUEUED","QUALIFYING"):return
            pending=sum(j["state"] in ("QUEUED","QUALIFYING") for j in self.add_jobs.values())
            if len(self.registry.secondary)+pending>=self.registry.secondary_capacity:raise ValueError("Secondary capacity reached")
            # Bounded job memory; completed jobs may be replaced on explicit retry.
            for name in list(self.add_jobs):
                if self.add_jobs[name]["state"] not in ("QUEUED","QUALIFYING"):self.add_jobs.pop(name)
            self.add_jobs[s]={"state":"QUEUED","revision":revision}
        elif action in ("primary","secondary") and set(data)=={"action","revision","symbol","enabled"}:
            if type(data["enabled"]) is not bool:raise ValueError("Boolean enabled required")
            def change(r):
                updated=r.set_primary(s,data["enabled"]) if action=="primary" else r.set_secondary(s,data["enabled"])
                if len(updated.desired_ticks())>self.owner.limit:raise ValueError("Primary capacity exceeded")
                return updated
            self._apply(self.store.update(revision,change))
        elif action=="backfill" and set(data)=={"action","revision","symbol"}:
            meta=self.secondary(s)
            if meta is None or meta.con_id not in self.worker.desired:raise ValueError("Enable secondary ticker first")
            if meta.con_id not in self.calendar:
                self.calendar_retry.pop(meta.con_id,None)
            self._plan(meta.con_id)
            self.next_check=0
        elif action=="remove" and set(data)=={"action","revision","symbol"}:
            raise ValueError("Removal requires verified broker order/position state; Phase D pending")
        else:raise ValueError("Unsupported ticker command")
        self.watch_due=0

    def remove_verified(self,meta,revision):
        """Private execution-owner callback; only after serialized broker checks."""
        if type(revision) is not int or self.registry_error or self.worker.write_fault:
            raise ValueError("Registry or candle recovery hold")
        if self.secondary(meta.symbol)!=meta or self.registry.revision!=revision:
            raise ValueError("Registry changed; reload")
        self._apply(self.store.update(revision,lambda r:r.remove_secondary(meta.symbol,verified_clear=True)))
        self.add_jobs.pop(meta.symbol,None)

    async def qualify_one(self,session):
        for symbol,job in list(self.add_jobs.items()):
            if job["state"]!="QUEUED":continue
            try:
                if not await session.ensure():return False
            except Exception:
                return False
            job["state"]="QUALIFYING"
            try:
                from ib_insync import Stock
                details=await session.reqContractDetailsAsync(Stock(symbol,"SMART","USD"))
                matches={}
                for d in details:
                    contract=d.contract
                    if (contract.symbol,contract.secType,contract.currency)!=(symbol,"STK","USD"):continue
                    if contract.primaryExchange not in ("NASDAQ","NYSE","ARCA","AMEX","BATS","IEX","NYSEARCA","ISLAND","NYSEAMERICAN"):continue
                    meta=QualifiedStock(symbol,contract.conId,contract.primaryExchange,str(d.minTick))
                    matches[meta.con_id]=meta
                if len(matches)!=1:raise ValueError("Ambiguous or unsupported US stock/ETF")
                # Compare-and-swap current registry, not stale request revision;
                # another operator action during qualification invalidates result.
                revision=job["revision"]
                if revision!=self.registry.revision:raise ValueError("Registry changed; retry Add")
                self._apply(self.store.update(revision,lambda r:r.add_secondary(next(iter(matches.values())))))
                # Advance queued adds accepted in the same revision, not arbitrary edits.
                for other in self.add_jobs.values():
                    if other is not job and other["state"]=="QUEUED" and other["revision"]==revision:other["revision"]=self.registry.revision
                job["state"]="ADDED"
            except asyncio.CancelledError:
                job["state"]="QUEUED"
                raise
            except HistoryDeferred:
                job["state"]="QUEUED"
                return False
            except Exception:
                job["state"]="FAILED"
            finally:self.watch_due=0
            return True
        return False

    def _primary_close(self,s,key,now):
        """Exact last minute of a broker-known prior session, not settlement."""
        future=s in PRIMARY_FUTURES
        target=trading_day(now,future)
        if future:
            if key.endswith(":unresolved"):return None
            sessions=self.owner.future_fill.schedules.get(key,(0,[]))[1]
            dates=sorted({d for d,_,_ in sessions})
            if target not in dates or dates.index(target)==0:return None
            prev=dates[dates.index(target)-1]
            end=max(b for d,_,b in sessions if d==prev)
            row=self.owner.db.execute("SELECT close FROM future_bars WHERE storage_key=? AND ts=?",(key,end-60)).fetchone()
            basis="Prior CME session last minute close; estimate, not settlement"
        else:
            session=self.owner.db.execute("SELECT rth_end FROM reference_sessions WHERE symbol=? AND target_day=?",(s,target)).fetchone()
            if not session:return None
            end=session[0]
            row=self.owner.db.execute("SELECT close FROM reference_bars WHERE symbol=? AND ts=?",(s,end-60)).fetchone()
            basis="Prior broker-calendar RTH last minute close; estimate"
        if end>now or not row or row[0] is None or not math.isfinite(row[0]) or row[0]<=0:return None
        return row[0],end,basis

    def secondary_status(self,k,now):
        """A recent callback alone is not evidence of a current market bar."""
        if k not in self.worker.desired:return "DISABLED"
        if self.registry_error or self.worker.write_fault or k in self.worker.errors:return "ERROR / UNVERIFIED"
        if self.paused or self.owner.state!="CONNECTED" or not self.worker.accept_updates:return "WAITING / STALE"
        if k not in self.worker.active:return "SUBSCRIBING"
        if not self.plans.get(k,{}).get("open"):return "CLOSED / UNVERIFIED"
        bar=self.worker.developing.get(k)
        updated=self.worker.updated.get(k)
        if (bar is None or updated is None or not 0<=now-updated<=30
                or not 0<=now-bar.ts<120):return "WAITING / STALE"
        return "BACKFILLING" if any(w.con_id==k for w in self.worker.windows) else "LIVE"

    def watch_rows(self):
        now=self.clock()
        if self.watch_cache is not None and self.mono()<self.watch_due:return self.watch_cache
        rows=[]
        for p in self.registry.primary:
            s=p.symbol;key=self.owner.storage_key(s)
            trade=self.owner.db.execute("SELECT ts,price FROM ticks WHERE symbol=? AND kind='trade' ORDER BY ts DESC,id DESC LIMIT 1",(key,)).fetchone()
            age=None if trade is None else max(0,now-trade[0])
            ready=bool(p.enabled and not self.registry_error and not self.paused and self.owner.state=="CONNECTED" and s in self.owner.active and len(self.owner.active[s][1])==2 and age is not None and age<=30)
            reference=self._primary_close(s,key,now)
            change=(trade[1]/reference[0]-1)*100 if reference and trade and trade[0]>=reference[1] and trade[1] is not None and math.isfinite(trade[1]) and trade[1]>0 else None
            rows.append(dict(symbol=s,mode="ticks",enabled=p.enabled,price=trade[1] if trade else None,age=age,
                change_pct=change,change_basis=reference[2] if reference else "Prior session close unavailable",
                status="DISABLED" if not p.enabled else "LIVE" if ready else "WAITING / STALE",trade_ready=False))
        for entry in self.registry.secondary:
            meta=entry.instrument;k=meta.con_id
            bar=self.worker.developing.get(k)
            saved=self.owner.db.execute("SELECT ts,close FROM secondary_candles WHERE con_id=? ORDER BY ts DESC LIMIT 1",(k,)).fetchone()
            price=bar.close if bar else saved[1] if saved else None
            updated=self.worker.updated.get(k)
            age=max(0,now-updated) if updated is not None else None
            plan=self.plans.get(k,{})
            prev=plan.get("previous");prior=None
            if prev:
                # Estimated comparison to last available prior RTH minute, only
                # when nominal close minute is actually stored; early closes not certified.
                prior=self.owner.db.execute("SELECT close FROM secondary_candles WHERE con_id=? AND ts=?",(k,clock(prev,15,59))).fetchone()
            change=(price/prior[0]-1)*100 if price is not None and prior and prior[0]>0 else None
            status=self.secondary_status(k,now)
            rows.append(dict(symbol=meta.symbol,mode="candles",enabled=entry.enabled,price=price,age=age,
                change_pct=change,change_basis="Available prior 15:59 ET close; estimate",status=status,trade_ready=False))
        self.watch_cache=rows
        self.watch_due=self.mono()+2
        return rows

    def backfill_status(self,key):
        w=self.worker
        windows=[x for x in w.windows if x.con_id==key]
        task=getattr(self.owner,"gap_task",None)
        plan=self.plans.get(key)
        if key not in w.desired:status="DISABLED"
        elif self.registry_error or w.write_fault:status="BLOCKED"
        elif w.recovery_key==key:status="RUNNING"
        elif self.paused or getattr(self.owner,"state",None)!="CONNECTED":status="PAUSED"
        elif task is None or task.done():status="WORKER STOPPED"
        elif key not in self.calendar or not plan:status="WAITING FOR CALENDAR"
        elif windows:
            status="RETRY WAIT" if all(w.retry.get(x,0)>self.mono() for x in windows) else "QUEUED"
        elif any(k[0]==key for k in w.pending):status="SAVING"
        elif plan.get("windows"):status="NO QUEUED GAPS"
        else:status="NO CLOSED WINDOW"
        return dict(status=status,windows=len(windows))

    def setup_state(self):
        return dict(registry=self.registry.to_dict(),watch_rows=self.watch_rows(),
                    backfill={e.instrument.symbol:self.backfill_status(e.instrument.con_id) for e in self.registry.secondary},
                    add_jobs={s:j["state"] for s,j in self.add_jobs.items()},
                    candle_health=self.metrics(),remove_available=False)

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
            self.watch_due=0
            return
        if self.registry_error:self.watch_due=0
        self.registry_error=False
        if r==self.registry:return
        self._apply(r)

    def connectivity(self,code):
        self.watch_due=0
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
        self.watch_due=0
        self.paused=False
        self.worker.accept_updates=True
        self.next_check=0

    def disconnected(self):
        self.watch_due=0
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
                    self.watch_due=0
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
        if await self.qualify_one(session):return True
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
