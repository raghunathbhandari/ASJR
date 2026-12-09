"""Phase B1 candidate: bounded candle-only ingestion and serialized recovery.

No import-time side effects. The eventual shared collector owns the broker
connection, invokes reconcile/flush and passes the existing HistorySession to
recover_one. No second historical client or independent polling loop.
All methods run on the same event-loop owner; callbacks never write SQLite.
"""
from collections import OrderedDict
from dataclasses import dataclass
from datetime import datetime, timezone
import math
import time
from .ticker_registry import QualifiedStock, Registry
from .history_session import HistoryDeferred

MINUTE=60
MAX_PENDING=12000
MAX_BATCH=512
GAP_CHECK_SECONDS=300
RETRY_SECONDS=60
EMPTY_RETRY_SECONDS=900

@dataclass(frozen=True)
class Candle:
    ts: int
    open: float
    high: float
    low: float
    close: float
    volume: float

    @classmethod
    def from_bar(cls,bar):
        date=getattr(bar,"date",None)
        if not isinstance(date,datetime) or date.tzinfo is None or date.utcoffset() is None:
            raise ValueError("Timezone-aware bar date required")
        ts=date.timestamp()
        if not math.isfinite(ts) or ts<=0 or ts%60:
            raise ValueError("Invalid minute timestamp")
        try: o,h,l,c,v=map(float,(bar.open,bar.high,bar.low,bar.close,bar.volume))
        except (TypeError,ValueError,OverflowError,AttributeError) as exc:
            raise ValueError("Invalid OHLCV") from exc
        if not all(math.isfinite(x) for x in (o,h,l,c,v)) or not 0<l<=min(o,c)<=max(o,c)<=h or v<0:
            raise ValueError("Invalid OHLCV")
        return cls(int(ts),o,h,l,c,v)

    def values(self):
        return (self.ts,self.open,self.high,self.low,self.close,self.volume)

class CandleStore:
    """Separate conId-keyed table in the existing owner's SQLite database."""
    def __init__(self,db):
        self.db=db
        if db.in_transaction:
            raise RuntimeError("Initialize outside an existing transaction")
        with db:
            db.execute("""CREATE TABLE IF NOT EXISTS secondary_candles(
                con_id INTEGER NOT NULL, ts INTEGER NOT NULL,
                open REAL NOT NULL, high REAL NOT NULL, low REAL NOT NULL,
                close REAL NOT NULL, volume REAL NOT NULL,
                source TEXT NOT NULL CHECK(source IN ('seed','stream','history')),
                PRIMARY KEY(con_id,ts))""")

    def write(self,rows):
        if not rows:return
        if len(rows)>MAX_BATCH:raise ValueError("Bounded write batch required")
        if self.db.in_transaction:raise RuntimeError("Candle writer requires isolated transaction")
        with self.db:
            self.db.executemany("""INSERT INTO secondary_candles
              (con_id,ts,open,high,low,close,volume,source) VALUES(?,?,?,?,?,?,?,?)
              ON CONFLICT(con_id,ts) DO UPDATE SET open=excluded.open,high=excluded.high,
              low=excluded.low,close=excluded.close,volume=excluded.volume,source=excluded.source
              WHERE excluded.source='stream' AND secondary_candles.source!='stream'""",rows)

    def missing(self,con_id,start,stop):
        if start%60 or stop%60 or not 0<stop-start<=86400:
            raise ValueError("Bounded minute window required")
        found={r[0] for r in self.db.execute("SELECT ts FROM secondary_candles WHERE con_id=? AND ts>=? AND ts<?",(con_id,start,stop))}
        return [t for t in range(start,stop,60) if t not in found]

    def bars(self,con_id,start,stop):
        if not 0<stop-start<=32*86400:raise ValueError("Bounded history window required")
        return [dict(time=t,open=o,high=h,low=l,close=c,volume=v,source=s,footprint=[])
                for t,o,h,l,c,v,s in self.db.execute("""SELECT ts,open,high,low,close,volume,source
                  FROM secondary_candles WHERE con_id=? AND ts>=? AND ts<? ORDER BY ts""",(con_id,start,stop))]

@dataclass(frozen=True)
class RecoveryWindow:
    """Exchange-calendar adapter supplies previous/current actual session bounds.
    Missing/no-trade minutes are unverified, not fabricated zero-volume candles.
    """
    con_id: int
    day: str
    start: int
    stop: int
    def __post_init__(self):
        if type(self.con_id) is not int or self.con_id<=0:
            raise ValueError("Qualified identity required")
        if datetime.strptime(self.day,"%Y-%m-%d").date().isoformat()!=self.day:
            raise ValueError("Invalid trading date")
        if any(type(x) is not int or x<=0 or x%60 for x in (self.start,self.stop)) or not 0<self.stop-self.start<=86400:
            raise ValueError("Bounded minute window required")

class CandleWorker:
    def __init__(self,store,clock=time.time,mono=time.monotonic,capacity=MAX_PENDING):
        if type(capacity) is not int or not 1<=capacity<=MAX_PENDING:
            raise ValueError("Invalid candle queue capacity")
        self.store,self.clock,self.mono,self.capacity=store,clock,mono,capacity
        self.desired={}
        self.active={}
        self.developing={}
        self.updated={}
        self.pending=OrderedDict()
        self.windows=OrderedDict()
        self.retry={}
        self.errors={}
        self.next_stream=0.
        self.stream_retry={}
        self.epoch=0
        self.recovery_busy=False
        self.recovery_key=None
        self.stream_busy=False
        self.recovery_next=0.
        self.write_fault=False
        self.dropped=0
        self.invalid=0
        self.stored=0
        self.accept_updates=True

    def apply_registry(self,registry):
        if not isinstance(registry,Registry):raise ValueError("Validated registry required")
        desired={s.con_id:s for s in registry.desired_candles()}
        if desired==self.desired:return
        self.epoch+=1
        for key in set(self.desired)-set(desired):
            self.developing.pop(key,None);self.updated.pop(key,None);self.errors.pop(key,None);self.stream_retry.pop(key,None)
        self.desired=desired
        for w in list(self.windows):
            if w.con_id not in desired:
                self.windows.pop(w,None);self.retry.pop(w,None)
        # A new epoch invalidates responses for in-flight requests, not valid
        # subscriptions for unchanged instruments.

    def _enqueue(self,con_id,bar,source):
        key=(con_id,bar.ts)
        if key not in self.pending and len(self.pending)>=self.capacity:
            self.write_fault=True;self.dropped+=1
            self.errors[con_id]="QUEUE FULL; recovery required"
            return False
        old=self.pending.get(key)
        if old is None or (source=="stream" and old[-1]!="stream"):
            self.pending[key]=(con_id,*bar.values(),source)
        return True

    def flush(self,limit=MAX_BATCH):
        if type(limit) is not int or not 1<=limit<=MAX_BATCH:raise ValueError("Invalid flush limit")
        keys=list(self.pending)[:limit]
        if not keys:return 0
        # Retain every queued row if transaction fails. Caller handles busy/backoff.
        try:self.store.write([self.pending[k] for k in keys])
        except Exception:
            self.write_fault=True
            raise
        for k in keys:self.pending.pop(k)
        self.stored+=len(keys)
        return len(keys)

    def _valid(self,raw):
        try:
            bar=Candle.from_bar(raw)
            if bar.ts>int(self.clock())//60*60:raise ValueError("Future candle")
            return bar
        except (ValueError,TypeError,OverflowError):
            self.invalid+=1
            return None

    def _seed(self,key,bars):
        cutoff=int(self.clock())//60*60
        for raw in bars:
            b=self._valid(raw)
            if b is None:continue
            if b.ts<cutoff:self._enqueue(key,b,"seed")
            else:self.developing[key]=b
        # Initial history is not proof of live data freshness.

    def _update(self,key,bars,has_new):
        entry=self.active.get(key)
        if not self.accept_updates or entry is None or entry[0] is not bars or key not in self.desired:return
        if getattr(bars,"contract",None) is not None and bars.contract.conId!=key:
            self.errors[key]="CONTRACT MISMATCH";return
        if not bars:return
        b=self._valid(bars[-1])
        if b is None:return
        previous=self.developing.get(key)
        if previous and b.ts<previous.ts:
            self.errors[key]="OUT OF ORDER";return
        if has_new and len(bars)>1:
            closed=self._valid(bars[-2])
            if closed and closed.ts<b.ts and closed.ts+60<=self.clock():
                self._enqueue(key,closed,"stream")
        self.developing[key]=b
        self.updated[key]=self.clock()
        if self.errors.get(key) not in ("CONTRACT MISMATCH","QUEUE FULL; recovery required"):
            self.errors.pop(key,None)

    def _cancel(self,ib,key):
        entry=self.active.get(key)
        if entry is None:return
        bars,callback,meta=entry
        # Cancel first. Failed cancellation must retain ownership and block retry.
        if ib.isConnected():ib.cancelHistoricalData(bars)
        bars.updateEvent -= callback
        self.active.pop(key,None)
        self.developing.pop(key,None);self.updated.pop(key,None)

    def disconnected(self):
        """Call only after the old socket is confirmed disconnected."""
        self.epoch+=1
        for bars,callback,_ in self.active.values():
            bars.updateEvent -= callback
        self.active.clear();self.developing.clear();self.updated.clear()
        self.accept_updates=False
        self.next_stream=max(self.next_stream,self.mono()+RETRY_SECONDS)

    def bar_reset(self,ib,req_id):
        """10225: cancel only the affected subscription; paced recreation."""
        for key,(bars,_,_) in list(self.active.items()):
            if getattr(bars,"reqId",None)==req_id:
                self._cancel(ib,key)
                self.errors[key]="BAR RESET"
                self.stream_retry[key]=self.mono()+RETRY_SECONDS
                self.next_stream=max(self.next_stream,self.mono()+25)
                return True
        return False

    async def reconcile(self,ib,contract_for,permit,spacing=25):
        """At most one subscription start per call.

        permit() is the shared initial-request pacing/maintenance/resource gate
        supplied by the future integration. It must reserve capacity before
        returning True. No independent API client or sleep in callbacks.
        """
        if self.stream_busy or not ib.isConnected():return False
        for key,(_,_,meta) in list(self.active.items()):
            if self.desired.get(key)!=meta:self._cancel(ib,key)
        if self.write_fault or self.mono()<self.next_stream:return False
        for key,meta in self.desired.items():
            if key in self.active or self.mono()<self.stream_retry.get(key,0):continue
            if not permit():return False
            self.stream_busy=True;epoch=self.epoch
            self.next_stream=self.mono()+max(25,spacing)
            bars=None
            try:
                contract=contract_for(meta)
                if (contract.conId,contract.secType,contract.currency,contract.exchange)!=(key,"STK","USD","SMART"):
                    raise ValueError("Contract identity mismatch")
                bars=await ib.reqHistoricalDataAsync(contract,endDateTime="",durationStr="1 D",
                    barSizeSetting="1 min",whatToShow="TRADES",useRTH=False,
                    formatDate=2,keepUpToDate=True,timeout=25)
                if epoch!=self.epoch or not self.accept_updates or self.desired.get(key)!=meta or not ib.isConnected():
                    if ib.isConnected():ib.cancelHistoricalData(bars)
                    return False
                if getattr(bars,"contract",None) is not None and bars.contract.conId!=key:
                    raise ValueError("Contract identity mismatch")
                if not bars:
                    raise ValueError("Empty initial response; subscription not verified")
                def callback(items,has_new,k=key):self._update(k,items,has_new)
                self.active[key]=(bars,callback,meta)
                bars.updateEvent += callback
                self._seed(key,bars)
                self.errors.pop(key,None);self.stream_retry.pop(key,None)
                return True
            except Exception as exc:
                if key in self.active:self._cancel(ib,key)
                elif bars is not None and ib.isConnected():ib.cancelHistoricalData(bars)
                self.errors[key]=type(exc).__name__
                self.stream_retry[key]=self.mono()+RETRY_SECONDS
                return False
            finally:self.stream_busy=False
        return False

    def queue_windows(self,windows):
        """Deduplicated D-1/D0 windows, supplied by verified session planner.
        Manual backfill uses the same method and does not bypass pacing.
        """
        cutoff=int(self.clock())//60*60
        added=0
        for w in windows:
            if not isinstance(w,RecoveryWindow) or w.con_id not in self.desired or w.stop>cutoff:
                raise ValueError("Unknown, invalid or unfinished recovery window")
            # A growing D0 window replaces its earlier version, not another job.
            old=next((x for x in self.windows if (x.con_id,x.day,x.start)==(w.con_id,w.day,w.start)),None)
            if old:
                if old.stop>=w.stop:continue
                self.windows.pop(old);self.retry[w]=self.retry.pop(old,0)
            elif len(self.windows)>=80:
                raise ValueError("Recovery queue capacity reached")
            self.windows[w]=None;added+=1
        return added

    async def recover_one(self,session,contract_for):
        """Call from the existing historical scheduler, not a separate task."""
        if self.recovery_busy or self.mono()<self.recovery_next or self.write_fault:return False
        # Do not request while buffered rows could satisfy the same window.
        if self.pending:return False
        for w in list(self.windows):
            if w.con_id not in self.desired:
                self.windows.pop(w,None);self.retry.pop(w,None);continue
            missing=self.store.missing(w.con_id,w.start,w.stop)
            if not missing:
                self.windows.pop(w,None);self.retry.pop(w,None);continue
            if self.mono()<self.retry.get(w,0):continue
            if not session.allowed() or session.delay()>0:return False
            self.recovery_busy=True;epoch=self.epoch
            try:
                if not await session.ensure():return False
                if epoch!=self.epoch or w.con_id not in self.desired:return False
                contract=contract_for(self.desired[w.con_id])
                if (contract.conId,contract.secType,contract.currency,contract.exchange)!=(w.con_id,"STK","USD","SMART"):
                    raise ValueError("Contract identity mismatch")
                self.recovery_key=w.con_id
                bars=await session.reqHistoricalDataAsync(contract,
                    endDateTime=datetime.fromtimestamp(w.stop,timezone.utc),
                    durationStr="1 D",barSizeSetting="1 min",whatToShow="TRADES",
                    useRTH=False,formatDate=2,keepUpToDate=False,timeout=25)
                if epoch!=self.epoch or w.con_id not in self.desired:return False
                expected=set(missing)
                for raw in bars:
                    b=self._valid(raw)
                    if b and b.ts in expected:self._enqueue(w.con_id,b,"history")
                # Sparse/no-trade windows stay unverified; avoid endless hot retries.
                if w in self.windows:
                    self.retry[w]=self.mono()+EMPTY_RETRY_SECONDS
                    self.windows.move_to_end(w)
                return True
            except HistoryDeferred:
                return False
            except Exception as exc:
                self.errors[w.con_id]=type(exc).__name__
                if w in self.windows:
                    self.retry[w]=self.mono()+RETRY_SECONDS
                    self.windows.move_to_end(w)
                return False
            finally:
                self.recovery_key=None
                self.recovery_busy=False
                self.recovery_next=self.mono()+25
        return False

    def health(self):
        return dict(configured=len(self.desired),active=len(self.active),
                    pending_rows=len(self.pending),recovery_windows=len(self.windows),
                    dropped=self.dropped,invalid=self.invalid,stored=self.stored,
                    write_fault=self.write_fault,
                    instruments={str(k):dict(active=k in self.active,last_update=self.updated.get(k),
                                     error=self.errors.get(k),developing=self.developing.get(k) is not None)
                                 for k in self.desired})
