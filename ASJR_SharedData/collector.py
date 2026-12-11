"""Independent, read-only IBKR collector. Raw data stays outside Git."""
import asyncio
import csv
import logging
import math
import os
import re
import sqlite3
import tempfile
import time
from datetime import datetime, time as day_time, timedelta
from zoneinfo import ZoneInfo
from pathlib import Path
from .engine import Flow, FlowSnapshotCache, classify, day_et
from .gapfill import GapFill
from .december_ohlcv import floor_for
from .futuresfeed import ROOTS, trade_day, bounds, resolve, FuturesFill
from .maintenance import active as maintenance_active
from ASJR_OrderFlow_v1.gateway_recovery import ensure_gateway, acknowledge_gateway
from .live_writer import LiveTickWriter, WriterFault, SQL as LIVE_INSERT
from .health import PORT_HOLD, COVERAGE_HOLD, latch_port, latch_coverage, publish, heartbeat
from .reviewed_repair import load_reviewed,restore_rows,annotate
from .ticker_registry import RegistryStore
from .multi_ticker_import import MultiTickerImport,CANDLE_HOLD
from .sessionlevels import SessionLevels

LOG = logging.getLogger("orderflow")
ROOT = Path(__file__).resolve().parent.parent / 'ASJR_OrderFlow_v1'  # existing config location, not import ownership

def read_watchlist_settings(path, include_types=False):
    with Path(path).open(newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames not in (["ticker"], ["ticker","enabled"], ["ticker","enabled","futures"]):
            raise ValueError("CSV header must be ticker or ticker,enabled")
        entries = {}
        types = {}
        for row in reader:
            symbol = row["ticker"].strip().upper()
            if not re.fullmatch(r"[A-Z][A-Z0-9.]{0,9}", symbol):
                raise ValueError("Invalid US ticker: " + symbol)
            enabled = row.get("enabled","1").strip().lower()
            if enabled not in ("1","0","true","false"):
                raise ValueError("Invalid enabled flag for "+symbol)
            entries.setdefault(symbol,enabled in ("1","true"))
            flag=row.get("futures","0").strip().lower()
            if flag not in ("0","1","true","false"):
                raise ValueError("Invalid futures flag for "+symbol)
            types.setdefault(symbol,flag in ("1","true"))
    if not 1 <= len(entries) <= 5:
        raise ValueError("Watchlist must contain 1–5 distinct tickers")
    return (entries,types) if include_types else entries

def read_watchlist(path):
    return list(read_watchlist_settings(path))

class Collector:
    def __init__(self, watchlist, runtime, demo=False):
        self.path = Path(watchlist)
        self.runtime = Path(runtime)
        self.runtime.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.db = sqlite3.connect(self.runtime / "ticks.sqlite")
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("CREATE TABLE IF NOT EXISTS ticks(id INTEGER PRIMARY KEY, run_id INTEGER, symbol TEXT, kind TEXT, ts INTEGER, received REAL, price REAL, size REAL, bid REAL, ask REAL, bid_size REAL, ask_size REAL, side TEXT, exchange TEXT, conditions TEXT)")
        self.db.execute("CREATE INDEX IF NOT EXISTS ticks_symbol_kind_ts ON ticks(symbol,kind,ts)")
        self.db.commit()
        self.run_id = time.time_ns()
        self.demo = demo
        self.gapfill = None if demo or os.getenv("OF_GAPFILL","1")=="0" else GapFill(self.db,self.runtime)
        self.enabled,self.futures = read_watchlist_settings(self.path,True)
        self.watchlist = list(self.enabled)
        self.selected = next((s for s in self.watchlist if self.enabled[s]),self.watchlist[0])
        self.limit = int(os.getenv("OF_ACTIVE_LIMIT","2"))
        if not 1 <= self.limit <= 2:
            raise ValueError("OF_ACTIVE_LIMIT must be 1 or 2 for V1")
        self.multi=None
        registry_store=RegistryStore(self.runtime)
        if not demo and os.path.lexists(self.runtime/CANDLE_HOLD):
            self.db.close()
            raise RuntimeError("Secondary candle persistence hold; reviewed recovery required")
        # Private explicit registry opt-in inside the already fenced shared candidate.
        # No automatic creation/migration or change to the legacy V1 importer.
        if not demo and os.path.lexists(registry_store.path):
            try:
                registry=registry_store.load()
                if self.gapfill is None or len(registry.desired_ticks())>self.limit:
                    raise ValueError("Shared history and verified primary capacity required")
                self.multi=MultiTickerImport(self,registry)
                self.enabled,self.futures=self.multi.primary_settings()
                self.watchlist=list(self.enabled)
                self.selected=next(iter(registry.desired_ticks()),self.watchlist[0])
            except BaseException:
                self.db.close()
                raise
        self.bin_cents = int(os.getenv("OF_BIN_CENTS","10"))
        self.big_size = float(os.getenv("OF_BIG_SHARES","500"))
        if self.bin_cents <= 0 or not math.isfinite(self.big_size) or self.big_size <= 0:
            raise ValueError("Invalid profile bin or Big Trade threshold")
        self.flows = {}
        self.future_fill=FuturesFill(self.db)
        self.future_keys={s:info[0] for s in self.watchlist if self.futures.get(s) and (info:=self.future_fill.info(s))}
        self.future_resolved_day={}

        self.quotes = {}
        self.last_trade = {}
        self.last_capture = {}
        self.active = {}
        self.requested = {}
        self.failed = {}
        self.errors = {}
        self.state = "STARTING"
        self.connection_error = ""
        self.watch_error = ""
        self.ib = None
        self.gap_task = None
        self.live_writer = None
        self.reconnect_required=False
        self.port_blocked=(self.runtime/PORT_HOLD).exists()
        if self.port_blocked:self.state='PORT CHANGE'
        self.reconnect_attempts=0
        self.connection_events=0
        self.last_connection_code=None
        try:
            self.reviewed_repairs={} if demo else load_reviewed(self.runtime)
        except (OSError,ValueError,TypeError,sqlite3.Error) as exc:
            try:latch_coverage(self.runtime,'reviewed_repair_invalid')
            finally:self.db.close()
            raise RuntimeError('Reviewed repair verification failed; coverage hold') from exc

    def storage_key(self,s):
        return self.future_keys.get(s,"FUT:"+s+":unresolved") if self.futures.get(s) else s

    def flow(self, s):
        if s not in self.flows:
            is_future=self.futures.get(s,False)
            key=self.storage_key(s)
            threshold=float(os.getenv("OF_"+s+"_BIG_CONTRACTS","20" if s=="MES" else "10")) if is_future else self.big_size
            if not math.isfinite(threshold) or threshold<=0:threshold=20 if s=="MES" else 10
            flow = Flow(25 if is_future else self.bin_cents,threshold,day_fn=trade_day if is_future else day_et)
            if not self.demo:
                # Restore previous captured trades, not quotes or freshness.
                # raw() inserts before flow().add(); exclude this process's rows.
                et = ZoneInfo("America/New_York")
                today = datetime.now(et).date()
                last=None
                if not self.enabled.get(s,False):
                    # Disabled symbols can be viewed after midnight/restart.
                    last=self.db.execute("SELECT max(ts) FROM ticks WHERE symbol=? AND kind='trade'",(key,)).fetchone()[0]
                    if last is not None:
                        today=datetime.fromtimestamp(last,et).date()
                start = int(datetime.combine(today, day_time.min, et).timestamp())
                stop = int(datetime.combine(today + timedelta(days=1), day_time.min, et).timestamp())
                if is_future:
                    start,stop=bounds(trade_day(last if last is not None else int(time.time())))
                runs = set()
                rows=self.db.execute(
                    "SELECT run_id,ts,price,size,side FROM ticks WHERE symbol=? AND kind='trade' "
                    "AND ts>=? AND ts<? AND run_id<>? ORDER BY ts,id",
                    (key,start,stop,self.run_id))
                try:rows,repaired=restore_rows(rows,self.reviewed_repairs,key,start,stop,flow)
                except ValueError:
                    self.mark_capture_gap("reviewed_repair_settings_mismatch",force=True,symbol=s)
                    raise
                for run, ts, price, size, side in rows:
                    flow.add(ts,price,size,side if side in ("buy","sell","unknown") else "unknown")
                    if run is not None:runs.add(run)
                flow.reviewed_repair_minutes=repaired
                flow.gaps = len(runs)
                if flow.trades:
                    LOG.info("Restored captured %s trades=%d",s,flow.trades)
            self.flows[s] = flow
        return self.flows[s]

    def desired(self):
        if self.multi is not None:return list(self.multi.registry.desired_ticks())
        ordered=[self.selected]+[s for s in self.watchlist if s!=self.selected]
        return [s for s in ordered if self.enabled.get(s,False)][:self.limit]

    def watchlist_state(self):
        state=dict(watchlist=self.watchlist,enabled=self.enabled.copy(),futures=self.futures.copy(),selected=self.selected,
                    desired=self.desired(),active=list(self.active),limit=self.limit)
        if self.multi is not None:
            state["multi_ticker"]=self.multi.registry.to_dict()
            state["candle_health"]=self.multi.metrics()
            state["watch_rows"]=self.multi.watch_rows()
            state["watchlist"]=self.multi.all_symbols()
            state["enabled"].update({x.instrument.symbol:x.enabled for x in self.multi.registry.secondary})
        return state

    def reload(self):
        if self.multi is not None:
            self.multi.reload()
            return
        try:
            settings,types=read_watchlist_settings(self.path,True)
            if settings!=self.enabled or types!=self.futures:
                self.apply_watchlist(settings,types)
            self.watch_error = ""
        except (OSError, ValueError, AttributeError) as exc:
            self.watch_error = str(exc)[:200] # retain previous valid list

    def selectable(self,s):
        return s in self.watchlist or (self.multi is not None and self.multi.secondary(s) is not None)

    def select(self,s):
        if not self.selectable(s):
            raise ValueError("Symbol not in Today's Watchlist")
        self.selected = s

    def apply_watchlist(self,settings,types=None):
        before=self.enabled
        types=dict(self.futures if types is None else types)
        for s in settings:
            if types.get(s,False)!=self.futures.get(s,False):
                if s in self.active:self.cancel(s)
                if self.gapfill:self.gapfill.cancel_symbol(s)
                self.flows.pop(s,None);self.failed.pop(s,None);self.errors.pop(s,None);self.requested.pop(s,None)
                self.future_keys.pop(s,None);self.future_resolved_day.pop(s,None)
                info=self.future_fill.info(s) if types.get(s) else None
                if info:self.future_keys[s]=info[0]
        self.futures=types
        self.enabled=dict(settings)
        self.watchlist=list(settings)
        self.last_capture={s:v for s,v in self.last_capture.items() if s in settings}
        if self.selected not in settings:
            self.selected=next((s for s in settings if settings[s]),self.watchlist[0])
        for s in before:
            if before[s] and not settings.get(s,False):
                if s in self.active:self.cancel(s)
                if self.gapfill:self.gapfill.cancel_symbol(s)
                LOG.info("WATCHLIST | %s | DISABLED",s)
        self.watch_error=""

    def save_watchlist(self,settings,types=None):
        if self.multi is not None:raise ValueError("Use reviewed multi-ticker registry; legacy changes disabled")
        types=self.futures if types is None else types
        tmp=None
        try:
            with tempfile.NamedTemporaryFile(mode="w",newline="",encoding="utf-8",
                    dir=self.path.parent,prefix=".watchlist-",delete=False) as f:
                tmp=Path(f.name)
                w=csv.writer(f,lineterminator="\n")
                w.writerow(["ticker","enabled","futures"])
                w.writerows([[s,int(enabled),int(types.get(s,False))] for s,enabled in settings.items()])
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp,self.path)
            tmp=None
        finally:
            if tmp is not None:tmp.unlink(missing_ok=True)
        self.apply_watchlist(settings,types)

    def add_ticker(self,symbol,futures=False):
        s=symbol.strip().upper()
        if not re.fullmatch(r"[A-Z][A-Z0-9.]{0,9}",s):
            raise ValueError("Enter one US ticker, e.g. COHR")
        if type(futures) is not bool or (futures and s not in ROOTS):
            raise ValueError("Futures pilot supports MES and MNQ only")
        settings,types=read_watchlist_settings(self.path,True)
        if s not in settings:
            if len(settings)>=5:
                raise ValueError("Watchlist is full (maximum 5 tickers)")
            settings[s]=True
        types[s]=futures
        self.save_watchlist(settings,types)
        # Adding a ticker never changes the chart selection.
        return self.watchlist

    def set_enabled(self,symbol,enabled):
        s=symbol.strip().upper()
        settings,types=read_watchlist_settings(self.path,True)
        if s not in settings or type(enabled) is not bool:
            raise ValueError("Saved ticker and boolean enabled flag required")
        settings[s]=enabled
        self.save_watchlist(settings,types)
        LOG.info("WATCHLIST | %s | %s",s,"ENABLED" if enabled else "DISABLED")
        return self.watchlist_state()

    def saved_asof(self,s,flow):
        """Anchor disabled charts to their latest stored trading date, not tomorrow."""
        et=ZoneInfo("America/New_York")
        now=int(time.time())
        days=[flow.day] if flow.day else []
        if self.gapfill:
            d=self.db.execute("SELECT max(target_day) FROM reference_sessions WHERE symbol=?",(s,)).fetchone()[0]
            if d:days.append(d)
        if not days:return now
        day=datetime.fromisoformat(max(days)).date()
        end=int(datetime.combine(day+timedelta(days=1),day_time.min,et).timestamp())-1
        return min(now,end)

    def raw(self, s, kind, ts, received, price=None, size=None, bid=None, ask=None,
            bid_size=None, ask_size=None, side=None, exchange="", conditions=""):
        row=(self.run_id,self.storage_key(s),kind,ts,received,price,size,bid,ask,bid_size,ask_size,side,exchange,conditions)
        if self.live_writer is None:
            # Offline direct-call fixtures and existing restore tests only.
            self.db.execute(LIVE_INSERT,row)
        else:
            self.live_writer.enqueue(row)

    def import_metrics(self):
        return self.live_writer.metrics() if self.live_writer is not None else {"status":"NOT STARTED"}

    def _writer_check(self):
        if self.live_writer is not None:self.live_writer.check()

    def note_capture(self,s,kind,ts):
        key=self.storage_key(s)
        entry=self.last_capture.get(s)
        if entry is None or entry['storage_key']!=key:
            entry=self.last_capture[s]={'storage_key':key,'quote':None,'trade':None}
        previous=entry[kind]
        entry[kind]=ts if previous is None else max(previous,ts)

    def quote(self,s,ts,bid,ask,bs,az):
        if not all(math.isfinite(x) for x in (bid,ask,bs,az)):
            return
        now = time.time()
        self.raw(s,"quote",ts,now,bid=bid,ask=ask,bid_size=bs,ask_size=az)
        self.note_capture(s,"quote",ts)
        self.quotes[s] = (ts,bid,ask,time.monotonic())

    def trade(self,s,ts,price,size,exchange="",conditions=""):
        if not (math.isfinite(price) and math.isfinite(size) and price>0 and size>0):
            return
        q = self.quotes.get(s)
        side = "unknown"
        if q and 0 <= ts-q[0] <= 2:
            side = classify(price,q[1],q[2],time.monotonic()-q[3])
        self.raw(s,"trade",ts,time.time(),price,size,side=side,exchange=exchange,conditions=conditions)
        self.note_capture(s,"trade",ts)
        if (self.storage_key(s),ts//60*60) in self.reviewed_repairs:
            self.mark_capture_gap("late_print_after_reviewed_repair",force=True,symbol=s)
            return  # Preserve raw print; never silently add it to a replaced minute.
        self.flow(s).add(ts,price,size,side)
        self.last_trade[s] = time.monotonic()

    def on_ticks(self,tickers):
        from ib_insync.objects import TickByTickAllLast, TickByTickBidAsk
        if self.state not in ('CONNECTED','IMPORT ERROR'):return
        for t in tickers:
            s = t.contract.symbol
            if s not in self.active or not self.enabled.get(s,False) or t.contract.conId!=self.active[s][0].conId:
                continue
            for tick in t.tickByTicks:
                ts = int(tick.time.timestamp())
                try:
                    if isinstance(tick,TickByTickBidAsk):
                        self.quote(s,ts,float(tick.bidPrice),float(tick.askPrice),float(tick.bidSize),float(tick.askSize))
                    elif isinstance(tick,TickByTickAllLast):
                        # Preserve the received print and its exchange/condition; no MBO inference.
                        self.trade(s,ts,float(tick.price),float(tick.size),tick.exchange,tick.specialConditions)
                except WriterFault:
                    if self.state!="IMPORT ERROR":
                        LOG.error("SHARED IMPORT | live persistence failed; coverage unverified")
                    self.state="IMPORT ERROR"
                    self.connection_error="Live tick persistence unconfirmed; reconcile before restart"
                    # Remaining callbacks are counted as rejected rather than applied to Flow.
                    continue

    def invalidate_freshness(self):
        self.quotes.clear()
        self.last_trade.clear()

    def pause_history(self):
        if self.gapfill:
            task=self.gapfill.running_task
            if task is not None and not task.done():task.cancel()

    def connection_metrics(self):
        return dict(state=self.state,last_code=self.last_connection_code,
                    events=self.connection_events,reconnect_required=self.reconnect_required,
                    port_blocked=self.port_blocked,reconnect_attempts=self.reconnect_attempts)

    def mark_capture_gap(self,reason,force=False,symbol=None):
        if self.demo or (not force and not self.active):return
        names=[symbol] if symbol is not None else sorted(self.active)
        affected=[]
        for s in names:
            key=self.storage_key(s)
            entry=self.last_capture.get(s,{})
            affected.append(dict(storage_key=key,
                last_accepted_quote=entry.get("quote") if entry.get("storage_key")==key else None,
                last_accepted_trade=entry.get("trade") if entry.get("storage_key")==key else None))
        try:latch_coverage(self.runtime,reason,affected)
        except OSError:
            LOG.error("SHARED IMPORT | unable to persist coverage hold")
            if self.live_writer is not None:
                with self.live_writer.cv:
                    self.live_writer.error="coverage_hold_write_failed"
                    self.live_writer.stopping=True
                    self.live_writer.cv.notify_all()

    def on_error(self,req_id,code,msg,contract):
        LOG.warning("IBKR %s req=%s %s",code,req_id,msg)
        if self.multi is not None:
            if code in (1100,1101,1102,1300,10197):self.multi.connectivity(code)
            if self.multi.broker_error(req_id,code,msg,contract):return
        if code in (2107,2108):
            return  # Normal inactive farm notifications.
        if code in (1100,1101,1102,1300):
            if code in (1100,1101,1300):self.mark_capture_gap(code)
            self.last_connection_code=code
            self.connection_events+=1
            self.invalidate_freshness()
            if code==1300:
                self.port_blocked=True
                self.reconnect_required=True
                try:latch_port(self.runtime)
                except OSError:
                    LOG.error('SHARED IMPORT | unable to persist port-change hold')
                    if self.live_writer is not None:
                        with self.live_writer.cv:
                            self.live_writer.error='port_hold_write_failed'
                            self.live_writer.stopping=True
                            self.live_writer.cv.notify_all()
                self.state="PORT CHANGE"
                self.connection_error="IBKR port changed; operator verification required"
                self.pause_history()
            elif self.port_blocked:
                return
            elif code==1100:
                self.state="IBKR_ERROR"
                self.connection_error="IBKR connectivity lost"
                self.pause_history()
            elif code==1101:
                # A new socket clears ib_insync's local subscription registry.
                # Reconcile reissues only desired streams with existing spacing.
                self.reconnect_required=True
                self.state="RECONNECTING"
                self.connection_error="IBKR subscriptions lost; controlled resubscription"
                self.pause_history()
            elif not self.reconnect_required:
                # Data maintained: never cancel/reissue retained subscriptions.
                # Fresh quote AND trade are required before RECEIVING.
                self.state="CONNECTED"
                self.connection_error=""
            return
        if contract and getattr(contract,"symbol",None) in self.watchlist:
            if code in (101,162,200,354,420,10089,10167,10186,10189,10197):
                record=self.active.get(contract.symbol)
                if record and getattr(record[0],"conId",None)==getattr(contract,"conId",None):
                    self.mark_capture_gap(code,symbol=contract.symbol)
                self.errors[contract.symbol]="%s: %s"%(code,msg)
                self.failed[contract.symbol]=time.monotonic()
        elif code==10197:
            self.mark_capture_gap(code)
            self.state="IBKR_ERROR"
            self.connection_error="Competing market data session"
            self.invalidate_freshness()
            self.reconnect_required=True
            self.pause_history()


    def cancel(self,s):
        record = self.active.pop(s,None)
        if record and self.ib and self.ib.isConnected():
            contract,kinds = record
            for kind in kinds:
                try:
                    self.ib.cancelTickByTickData(contract,kind)
                except Exception:
                    LOG.exception("Cancellation failed: %s %s",s,kind)
        self.quotes.pop(s,None)
        self.last_trade.pop(s,None)
        if s in self.flows:
            self.flows[s].gaps += 1

    async def reconcile(self):
        if self.state!='CONNECTED' or self.reconnect_required or self.port_blocked:return
        from ib_insync import Stock
        desired = self.desired()
        for s in list(self.active):
            if s not in desired or s in self.failed or (self.futures.get(s) and self.future_resolved_day.get(s)!=day_et(time.time())):
                if self.gapfill:self.gapfill.cancel_symbol(s)
                self.cancel(s)
        for s in desired:
            now = time.monotonic()
            if s in self.failed:
                # Bounded retry, not a rapid loop on entitlement errors.
                if now-self.failed[s] < 60:
                    continue
                self.failed.pop(s,None)
            if now-self.requested.get(s,-10000)<16:
                continue
            if s not in self.active:
                is_future=self.futures.get(s,False)
                try:
                    if is_future:
                        if s not in ROOTS:raise ValueError("Unsupported futures root")
                        future=await resolve(self.ib,s)
                        contracts=[future] if future else []
                    else:
                        contracts=await asyncio.wait_for(self.ib.qualifyContractsAsync(Stock(s,"SMART","USD")),10)
                except Exception as exc:
                    self.errors[s]="Contract resolution: "+type(exc).__name__
                    self.failed[s]=now
                    continue
                if not contracts:
                    self.errors[s]="Contract qualification failed"
                    self.failed[s]=now
                    continue
                if self.state!='CONNECTED' or self.reconnect_required or self.port_blocked:return
                if s not in self.desired() or is_future!=self.futures.get(s,False):
                    continue
                if is_future:
                    key=self.future_fill.register(s,contracts[0])
                    if self.future_keys.get(s)!=key:self.flows.pop(s,None)
                    self.future_keys[s]=key
                    self.future_resolved_day[s]=day_et(time.time())
                    LOG.info("FUTURES | %s | contract=%s expiry=%s",s,contracts[0].localSymbol,contracts[0].lastTradeDateOrContractMonth)
                self.active[s]=(contracts[0],[])
                self.errors.pop(s,None)
            contract,kinds=self.active[s]
            if len(kinds)<2:
                kind=("BidAsk","Last")[len(kinds)]
                self.ib.reqTickByTickData(contract,kind,0,False)
                kinds.append(kind)
                self.requested[s]=time.monotonic()
                LOG.info("Subscribed %s %s",s,kind)

    async def run(self):
        # Candidate only. Production V1 still owns the runtime until approved cutover.
        self.db.commit()
        self.live_writer=LiveTickWriter(self.runtime/"ticks.sqlite",run_id=self.run_id)
        health_task=None
        try:
            if self.port_blocked:
                publish(self)
                raise WriterFault('Persistent port-change hold; operator verification required')
            # Main-loop historical writes may contend with the short live batch.
            # Bound lock waits; no cross-thread sharing of this connection.
            self.db.execute('PRAGMA busy_timeout=100')
            self.live_writer.start()
            health_task=asyncio.create_task(heartbeat(self))
            await self._run_import()
        except WriterFault:
            self.state="IMPORT ERROR"
            self.connection_error="Live persistence unconfirmed; reconcile before restart"
            raise
        finally:
            if health_task is not None:
                health_task.cancel()
                try:await health_task
                except asyncio.CancelledError:pass
            try:
                await asyncio.to_thread(self.live_writer.close)
            except WriterFault:
                self.state="IMPORT ERROR"
                self.connection_error="Live persistence unconfirmed; reconcile before restart"
                LOG.error("SHARED IMPORT | unclean writer stop; coverage unverified")
                raise
            finally:
                try:publish(self,stopped=True)
                except OSError:LOG.error('SHARED IMPORT | final health write failed')

    async def _run_import(self):
        if self.demo:
            import random
            rng=random.Random(42)
            prices={}
            self.state="DEMO"
            LOG.info("Collector DEMO")
            while True:
                self._writer_check()
                self.reload()
                for s in self.desired():
                    p=round(prices.get(s,252.)+rng.uniform(-.2,.2),2)
                    prices[s]=p
                    ts=int(time.time())
                    self.quote(s,ts,p-.01,p+.01,100,100)
                    self.trade(s,ts,round(p+rng.choice([-.01,.01]),2),rng.choice([20,100,600,1200]),"DEMO")
                self.db.commit()
                await asyncio.sleep(.5)
        from ib_insync import IB
        while True:
            self._writer_check()
            if self.port_blocked or maintenance_active():
                await asyncio.sleep(15)
                continue
            # Check the managed paper Gateway before every socket attempt.
            if not await ensure_gateway(self.runtime):
                self.state="ERROR"
                self.connection_error="Gateway port unavailable; automatic recovery pending"
                await asyncio.sleep(20)
                continue
            if self.port_blocked or (self.runtime/PORT_HOLD).exists() or maintenance_active():
                continue
            gap_task=None
            try:
                self.state="CONNECTING"
                self.reconnect_required=False
                LOG.info("Collector CONNECTING")
                self.ib=IB()
                self.ib.pendingTickersEvent += self.on_ticks
                self.ib.errorEvent += self.on_error
                await self.ib.connectAsync(os.getenv("OF_IB_HOST","127.0.0.1"),
                    int(os.getenv("OF_IB_PORT","4002")),clientId=int(os.getenv("OF_CLIENT_ID","182")),
                    timeout=10,readonly=True)
                if self.state=='CONNECTING':
                    await acknowledge_gateway(self.runtime)
                if self.state=='CONNECTING':
                    self.state='CONNECTED'
                    self.connection_error=''
                LOG.info("Collector socket connected")
                self.ib.reqMarketDataType(1)
                if self.multi is not None and self.state=="CONNECTED":self.multi.connected()
                if self.gapfill:
                    gap_task=asyncio.create_task(self.gapfill.run(self))
                    self.gap_task=gap_task
                while self.ib.isConnected():
                    self._writer_check()
                    if (self.runtime/PORT_HOLD).exists():self.port_blocked=True
                    if self.reconnect_required or self.port_blocked:break
                    self.reload()
                    if self.state=='CONNECTED' and not maintenance_active():
                        await self.reconcile()
                    if self.state=='CONNECTED' and any(self.last_trade.values()):self.reconnect_attempts=0
                    self.db.commit()
                    if self.multi is not None and self.state=="CONNECTED" and not maintenance_active():
                        self.multi.maintenance()
                    await asyncio.sleep(.5)
                self.mark_capture_gap("socket_interrupted")
                if not self.port_blocked:self.state="DISCONNECTED"
                LOG.info("Collector DISCONNECTED")
            except (asyncio.CancelledError, WriterFault):
                raise
            except Exception as exc:
                self.mark_capture_gap("collector_exception")
                self.state="ERROR"
                self.connection_error=f"{type(exc).__name__}: {exc}"[:400]
                LOG.exception("Collector failed; retry in 20 seconds")
            finally:
                if gap_task:
                    gap_task.cancel()
                    try:
                        await gap_task
                    except asyncio.CancelledError:
                        pass
                    except Exception:
                        LOG.exception("Gapfill worker stopped")
                self.gap_task=None
                for s in list(self.active):
                    self.cancel(s)
                if self.ib and self.ib.isConnected():
                    self.ib.disconnect()
                self.db.commit()
                if self.multi is not None:
                    self.multi.disconnected()
                    # Flush already accepted closed bars; never flush a developing bar.
                    try:
                        while self.multi.worker.pending:
                            self.multi.worker.flush()
                    finally:self.multi.persist_fault()
            self._writer_check()
            self.reconnect_attempts=min(5,self.reconnect_attempts+1)
            await asyncio.sleep(min(300,20*2**(self.reconnect_attempts-1)))

    def snapshot_v2(self,s,minutes):
        if self.multi is not None and self.multi.secondary(s) is not None:
            state=self.multi.chart_state(s,minutes)
            return dict(state,**self.watchlist_state())
        # Called synchronously by optional V2 hub on the existing collector owner.
        cache=getattr(self,"_v2_aggregate_cache",None)
        if cache is None:
            cache=self._v2_aggregate_cache=FlowSnapshotCache()
        if self.gapfill:self.gapfill.refresh_external(self)
        long_frame=minutes in (1440,10080)
        with cache.activate(self.flow(s)):
            state=self.snapshot(s,240 if long_frame else minutes)
        if not self.demo and (self.futures.get(s,False) or self.gapfill):
            levels=getattr(self,"_v2_session_levels",None)
            if levels is None:levels=self._v2_session_levels=SessionLevels(self.db)
            future=self.futures.get(s,False)
            key=self.storage_key(s)
            schedules=self.future_fill.schedules.get(key,(0,[]))[1] if future else None
            asof=None if self.enabled.get(s,False) else self.saved_asof(s,self.flow(s))
            state.update(levels.snapshot(s,key,future,self.flow(s),asof,schedules))
            if long_frame:state["bars"]=levels.long_bars(s,key,future,self.flow(s),minutes,asof)
        elif long_frame:state["bars"]=[]
        if long_frame:state.update(bubbles=[],vwap_points=[],period_provenance="Available 1m OHLCV; partial coverage; no period footprint",vwap_provenance="Unavailable for daily/weekly candles")
        return state

    def clear_v2_cache(self):
        cache=getattr(self,"_v2_aggregate_cache",None)
        if cache is not None:cache.clear()
        if self.gapfill:self.gapfill.reference.v2_rows.clear()
        levels=getattr(self,"_v2_session_levels",None)
        if levels is not None:levels.cache.clear()

    def v2_cache_metrics(self):
        cache=getattr(self,"_v2_aggregate_cache",None)
        result=cache.metrics() if cache is not None else {}
        if self.gapfill:
            ref=self.gapfill.reference
            result.update(reference_sql_hits=ref.v2_row_hits,reference_sql_reads=ref.v2_row_reads,reference_sql_rows=sum(map(len,ref.v2_rows.values())))
        return result

    def snapshot(self,s,minutes):
        if self.multi is not None and self.multi.secondary(s) is not None:
            return dict(self.multi.chart_state(s,minutes),**self.watchlist_state())
        if s not in self.watchlist:
            raise ValueError("Unknown watchlist ticker")
        now=time.monotonic()
        active=self.desired() if self.demo else list(self.active)
        quote=self.quotes.get(s)
        last=self.last_trade.get(s)
        age=None if last is None else round(now-last,1)
        fresh_quote=quote is not None and now-quote[3]<=15
        persistence=self.import_metrics()
        if persistence.get('status')=='FAIL' or self.state=='IMPORT ERROR':
            status='IMPORT ERROR'
        elif (self.runtime/COVERAGE_HOLD).exists():
            status='COVERAGE UNVERIFIED'
        elif persistence.get('oldest_ms',0)>2000:
            status='WAITING / STALE'
        elif not self.enabled.get(s,False):
            status="DISABLED"
        elif self.demo:
            status="DEMO" if s in active else "PAUSED"
        elif self.state!="CONNECTED":
            status=self.state
        elif s in self.errors:
            status="ERROR"
        elif s not in self.desired():
            status="PAUSED"
        elif len(self.active.get(s,(None,[]))[1])<2:
            status="SUBSCRIBING"
        elif age is not None and age<=30 and fresh_quote:
            status="RECEIVING"
        else:
            status="WAITING / STALE"
        flow=self.flow(s)
        is_future=self.futures.get(s,False)
        info=self.future_fill.info(s) if is_future else None
        asof=None if self.enabled.get(s,False) else self.saved_asof(s,flow)
        result=dict(symbol=s,watchlist=self.watchlist,enabled=self.enabled.copy(),futures=self.futures.copy(),contract=info[1] if info else None,big_trade_min=flow.big_size,volume_unit="contracts" if is_future else "shares",selected=self.selected,active=active,
                    desired=self.desired(),status=status,connection=self.state,demo=self.demo,
                    age=age,error=('Live persistence unconfirmed' if status=='IMPORT ERROR' else 'Interrupted capture; coverage review required' if status=='COVERAGE UNVERIFIED' else self.errors.get(s,"") or self.connection_error),watch_error=self.watch_error,
                    **(self.future_fill.snapshot(self.storage_key(s),flow,minutes,self.gapfill.tickfill if self.gapfill else None, floor_for(s,self.runtime) if self.gapfill else None) if is_future else self.gapfill.snapshot(s,flow,minutes,now=asof) if self.gapfill else flow.snapshot(minutes)))

        if self.multi is not None:
            result.update(self.watchlist_state())
            result["data_mode"]="ticks"
        if (self.runtime/"shared_import_capture_gap_notice.json").is_file():
            result["capture_gap_warning"]="Capture resumed; historical gap unverified"
        return annotate(result,flow,minutes)

    def close(self):
        try:
            if self.live_writer is not None:self.live_writer.close()
        finally:
            self.db.commit()
            self.db.close()
