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
from engine import Flow, classify
from gapfill import GapFill

LOG = logging.getLogger("orderflow")
ROOT = Path(__file__).resolve().parent

def read_watchlist_settings(path):
    with Path(path).open(newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames not in (["ticker"], ["ticker","enabled"]):
            raise ValueError("CSV header must be ticker or ticker,enabled")
        entries = {}
        for row in reader:
            symbol = row["ticker"].strip().upper()
            if not re.fullmatch(r"[A-Z][A-Z0-9.]{0,9}", symbol):
                raise ValueError("Invalid US ticker: " + symbol)
            enabled = row.get("enabled","1").strip().lower()
            if enabled not in ("1","0","true","false"):
                raise ValueError("Invalid enabled flag for "+symbol)
            entries.setdefault(symbol,enabled in ("1","true"))
    if not 1 <= len(entries) <= 5:
        raise ValueError("Watchlist must contain 1–5 distinct tickers")
    return entries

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
        self.gapfill = None if demo or os.getenv("OF_GAPFILL","1")=="0" else GapFill(self.db)
        self.enabled = read_watchlist_settings(self.path)
        self.watchlist = list(self.enabled)
        self.selected = next((s for s in self.watchlist if self.enabled[s]),self.watchlist[0])
        self.limit = int(os.getenv("OF_ACTIVE_LIMIT","2"))
        if not 1 <= self.limit <= 2:
            raise ValueError("OF_ACTIVE_LIMIT must be 1 or 2 for V1")
        self.bin_cents = int(os.getenv("OF_BIN_CENTS","10"))
        self.big_size = float(os.getenv("OF_BIG_SHARES","500"))
        if self.bin_cents <= 0 or not math.isfinite(self.big_size) or self.big_size <= 0:
            raise ValueError("Invalid profile bin or Big Trade threshold")
        self.flows = {}
        self.quotes = {}
        self.last_trade = {}
        self.active = {}
        self.requested = {}
        self.failed = {}
        self.errors = {}
        self.state = "STARTING"
        self.connection_error = ""
        self.watch_error = ""
        self.ib = None

    def flow(self, s):
        if s not in self.flows:
            flow = Flow(self.bin_cents,self.big_size)
            if not self.demo:
                # Restore previous captured trades, not quotes or freshness.
                # raw() inserts before flow().add(); exclude this process's rows.
                et = ZoneInfo("America/New_York")
                today = datetime.now(et).date()
                if not self.enabled.get(s,False):
                    # Disabled symbols can be viewed after midnight/restart.
                    last=self.db.execute("SELECT max(ts) FROM ticks WHERE symbol=? AND kind='trade'",(s,)).fetchone()[0]
                    if last is not None:
                        today=datetime.fromtimestamp(last,et).date()
                start = int(datetime.combine(today, day_time.min, et).timestamp())
                stop = int(datetime.combine(today + timedelta(days=1), day_time.min, et).timestamp())
                runs = set()
                for run, ts, price, size, side in self.db.execute(
                    "SELECT run_id,ts,price,size,side FROM ticks WHERE symbol=? AND kind='trade' "
                    "AND ts>=? AND ts<? AND run_id<>? ORDER BY ts,id",
                    (s,start,stop,self.run_id)):
                    flow.add(ts,price,size,side if side in ("buy","sell","unknown") else "unknown")
                    runs.add(run)
                flow.gaps = len(runs)
                if flow.trades:
                    LOG.info("Restored captured %s trades=%d",s,flow.trades)
            self.flows[s] = flow
        return self.flows[s]

    def desired(self):
        ordered=[self.selected]+[s for s in self.watchlist if s!=self.selected]
        return [s for s in ordered if self.enabled.get(s,False)][:self.limit]

    def watchlist_state(self):
        return dict(watchlist=self.watchlist,enabled=self.enabled.copy(),selected=self.selected,
                    desired=self.desired(),active=list(self.active),limit=self.limit)

    def reload(self):
        try:
            settings=read_watchlist_settings(self.path)
            if settings!=self.enabled:
                self.apply_watchlist(settings)
            self.watch_error = ""
        except (OSError, ValueError, AttributeError) as exc:
            self.watch_error = str(exc)[:200] # retain previous valid list

    def select(self,s):
        if s not in self.watchlist:
            raise ValueError("Symbol not in Today's Watchlist")
        self.selected = s

    def apply_watchlist(self,settings):
        before=self.enabled
        self.enabled=dict(settings)
        self.watchlist=list(settings)
        if self.selected not in settings:
            self.selected=next((s for s in settings if settings[s]),self.watchlist[0])
        for s in before:
            if before[s] and not settings.get(s,False):
                if s in self.active:self.cancel(s)
                if self.gapfill:self.gapfill.cancel_symbol(s)
                LOG.info("WATCHLIST | %s | DISABLED",s)
        self.watch_error=""

    def save_watchlist(self,settings):
        tmp=None
        try:
            with tempfile.NamedTemporaryFile(mode="w",newline="",encoding="utf-8",
                    dir=self.path.parent,prefix=".watchlist-",delete=False) as f:
                tmp=Path(f.name)
                w=csv.writer(f,lineterminator="\n")
                w.writerow(["ticker","enabled"])
                w.writerows([[s,int(enabled)] for s,enabled in settings.items()])
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp,self.path)
            tmp=None
        finally:
            if tmp is not None:tmp.unlink(missing_ok=True)
        self.apply_watchlist(settings)

    def add_ticker(self,symbol):
        s=symbol.strip().upper()
        if not re.fullmatch(r"[A-Z][A-Z0-9.]{0,9}",s):
            raise ValueError("Enter one US ticker, e.g. COHR")
        settings=read_watchlist_settings(self.path)
        if s not in settings:
            if len(settings)>=5:
                raise ValueError("Watchlist is full (maximum 5 tickers)")
            settings[s]=True
            self.save_watchlist(settings)
        else:
            self.apply_watchlist(settings)
        self.selected=s
        return self.watchlist

    def set_enabled(self,symbol,enabled):
        s=symbol.strip().upper()
        settings=read_watchlist_settings(self.path)
        if s not in settings or type(enabled) is not bool:
            raise ValueError("Saved ticker and boolean enabled flag required")
        settings[s]=enabled
        self.save_watchlist(settings)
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
        self.db.execute("INSERT INTO ticks(run_id,symbol,kind,ts,received,price,size,bid,ask,bid_size,ask_size,side,exchange,conditions) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                        (self.run_id,s,kind,ts,received,price,size,bid,ask,bid_size,ask_size,side,exchange,conditions))

    def quote(self,s,ts,bid,ask,bs,az):
        if not all(math.isfinite(x) for x in (bid,ask,bs,az)):
            return
        now = time.time()
        self.quotes[s] = (ts,bid,ask,time.monotonic())
        self.raw(s,"quote",ts,now,bid=bid,ask=ask,bid_size=bs,ask_size=az)

    def trade(self,s,ts,price,size,exchange="",conditions=""):
        if not (math.isfinite(price) and math.isfinite(size) and price>0 and size>0):
            return
        q = self.quotes.get(s)
        side = "unknown"
        if q and 0 <= ts-q[0] <= 2:
            side = classify(price,q[1],q[2],time.monotonic()-q[3])
        self.raw(s,"trade",ts,time.time(),price,size,side=side,exchange=exchange,conditions=conditions)
        self.flow(s).add(ts,price,size,side)
        self.last_trade[s] = time.monotonic()

    def on_ticks(self,tickers):
        from ib_insync.objects import TickByTickAllLast, TickByTickBidAsk
        for t in tickers:
            s = t.contract.symbol
            if s not in self.active or not self.enabled.get(s,False):
                continue
            for tick in t.tickByTicks:
                ts = int(tick.time.timestamp())
                if isinstance(tick,TickByTickBidAsk):
                    self.quote(s,ts,float(tick.bidPrice),float(tick.askPrice),float(tick.bidSize),float(tick.askSize))
                elif isinstance(tick,TickByTickAllLast):
                    # Preserve the received print and its exchange/condition; no MBO inference.
                    self.trade(s,ts,float(tick.price),float(tick.size),tick.exchange,tick.specialConditions)

    def on_error(self,req_id,code,msg,contract):
        LOG.warning("IBKR %s req=%s %s",code,req_id,msg)
        if contract and getattr(contract,"symbol",None) in self.watchlist:
            if code in (101, 162, 200, 354, 420, 10089, 10167, 10186, 10189, 10197):
                self.errors[contract.symbol] = "%s: %s" % (code,msg)
                self.failed[contract.symbol] = time.monotonic()
        elif code in (1100, 1300, 10197):
            self.state = "IBKR_ERROR"
        elif code in (1101,1102):
            # Force a clean resubscription after connectivity restoration.
            if self.ib and self.ib.isConnected():
                self.ib.disconnect()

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
        from ib_insync import Stock
        desired = self.desired()
        for s in list(self.active):
            if s not in desired or s in self.failed:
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
                contracts = await asyncio.wait_for(self.ib.qualifyContractsAsync(Stock(s,"SMART","USD")),10)
                if not contracts:
                    self.errors[s]="Contract qualification failed"
                    self.failed[s]=now
                    continue
                if s not in self.desired():
                    continue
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
        if self.demo:
            import random
            rng=random.Random(42)
            prices={}
            self.state="DEMO"
            while True:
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
            gap_task=None
            try:
                self.state="CONNECTING"
                self.ib=IB()
                self.ib.pendingTickersEvent += self.on_ticks
                self.ib.errorEvent += self.on_error
                await self.ib.connectAsync(os.getenv("OF_IB_HOST","127.0.0.1"),
                    int(os.getenv("OF_IB_PORT","4002")),clientId=int(os.getenv("OF_CLIENT_ID","182")),
                    timeout=10,readonly=True)
                self.state="CONNECTED"
                self.connection_error=""
                self.ib.reqMarketDataType(1)
                if self.gapfill:
                    gap_task=asyncio.create_task(self.gapfill.run(self))
                while self.ib.isConnected():
                    self.reload()
                    await self.reconcile()
                    self.db.commit()
                    await asyncio.sleep(.5)
                self.state="DISCONNECTED"
            except asyncio.CancelledError:
                raise
            except Exception as exc:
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
                for s in list(self.active):
                    self.cancel(s)
                if self.ib and self.ib.isConnected():
                    self.ib.disconnect()
                self.db.commit()
            await asyncio.sleep(20)

    def snapshot(self,s,minutes):
        if s not in self.watchlist:
            raise ValueError("Unknown watchlist ticker")
        now=time.monotonic()
        active=self.desired() if self.demo else list(self.active)
        quote=self.quotes.get(s)
        last=self.last_trade.get(s)
        age=None if last is None else round(now-last,1)
        fresh_quote=quote is not None and now-quote[3]<=15
        if not self.enabled.get(s,False):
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
        asof=None if self.enabled.get(s,False) else self.saved_asof(s,flow)
        return dict(symbol=s,watchlist=self.watchlist,enabled=self.enabled.copy(),selected=self.selected,active=active,
                    desired=self.desired(),status=status,connection=self.state,demo=self.demo,
                    age=age,error=self.errors.get(s,"") or self.connection_error,watch_error=self.watch_error,
                    **(self.gapfill.snapshot(s,flow,minutes,now=asof) if self.gapfill else flow.snapshot(minutes)))

    def close(self):
        self.db.commit()
        self.db.close()
