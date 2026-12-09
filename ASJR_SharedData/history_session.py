"""One leased, read-only historical client; conservative global pacing.

No broker objects on worker threads. No requests in constructor.
"""
import asyncio
import fcntl
import os
import time
import json
import math
import tempfile
from collections import deque
from pathlib import Path
from .december_ohlcv import HISTORY_LOCK
from .tickbackfill import history_error
from .health import PORT_HOLD,latch_port,atomic_json

HANDOFF="shared_history_handoff.json"
OWNER_COOLDOWN=60
HISTORY_COOLDOWN=600

def reserve_handoff(runtime,stopped_at):
    # Called only under the stopped-owner history lease. Never shorten a
    # prior pacing reservation. The scheduler enforces this independently.
    p=Path(runtime)/HANDOFF
    if os.path.lexists(p):raise ValueError("Existing historical handoff evidence; review")
    atomic_json(p,{"format":1,"stopped":stopped_at,"blocked_until":stopped_at+HISTORY_COOLDOWN})

def handoff_deadline(runtime,stopped_at=None,now=None):
    p=Path(runtime)/HANDOFF
    if not os.path.lexists(p):
        if stopped_at is not None:raise ValueError("Historical handoff evidence missing")
        return 0.
    if p.is_symlink() or not p.is_file() or p.stat().st_mode&0o077:
        raise ValueError("Private historical handoff evidence required")
    with p.open() as f:raw=f.read(4097)
    if len(raw)>4096:raise ValueError("Historical handoff evidence oversized")
    d=json.loads(raw)
    now=time.time() if now is None else now
    if not isinstance(d,dict) or d.get("format")!=1:
        raise ValueError("Invalid historical handoff")
    start,end=d.get("stopped"),d.get("blocked_until")
    if any(type(v) not in (int,float) or not math.isfinite(v) for v in (start,end)) or start>now or end!=start+HISTORY_COOLDOWN:
        raise ValueError("Invalid historical handoff clock")
    if stopped_at is not None and start!=stopped_at:
        raise ValueError("Historical handoff approval mismatch")
    return end

class HistoryDeferred(RuntimeError):
    pass

class HistorySession:
    def __init__(self,runtime,factory,allowed=lambda:True,clock=time.monotonic,spacing=25,idle=60):
        self.runtime=Path(runtime) if runtime is not None else None
        self.factory,self.allowed,self.clock=factory,allowed,clock
        self.spacing,self.idle=spacing,idle
        self.ib=self.lease=None
        self.busy=False
        self.next_due=0.
        self.last_use=None
        self.requests=deque()
        self.connections=self.calls=0
        self.error=None
        self.pacing_path=self.runtime/'shared_history_pacing.json' if self.runtime is not None else None
        self.owner_token=os.urandom(16).hex()
        self.epoch=0
        self.upstream_lost=False
        self.port_blocked=False

    def _save_pacing(self):
        # Durable conservative reservation BEFORE sending any request.
        if self.lease is None or self.pacing_path is None:raise HistoryDeferred('History lease required')
        now=time.time()
        data=dict(format=1,owner=self.owner_token,written=now,blocked_until=now+600)
        with tempfile.NamedTemporaryFile(mode='w',dir=self.runtime,prefix='.history-pace-',delete=False) as f:
            tmp=Path(f.name)
            try:
                json.dump(data,f);f.flush();os.fsync(f.fileno())
                os.replace(tmp,self.pacing_path)
                fd=os.open(self.runtime,os.O_RDONLY|os.O_DIRECTORY)
                try:os.fsync(fd)
                finally:os.close(fd)
            finally:tmp.unlink(missing_ok=True)

    def _load_pacing(self):
        deadline=handoff_deadline(self.runtime)
        self.next_due=max(self.next_due,self.clock()+max(0,deadline-time.time()))
        if not self.pacing_path.exists():return
        data=json.loads(self.pacing_path.read_text())
        if data.get('format')!=1 or type(data.get('written')) not in (int,float) or type(data.get('blocked_until')) not in (int,float):
            raise HistoryDeferred('Invalid historical pacing evidence; operator review required')
        if data.get('owner')==self.owner_token:return
        now=time.time()
        if now<data['written'] or data['blocked_until']-data['written']!=600:
            raise HistoryDeferred('Historical pacing clock or evidence invalid')
        self.next_due=max(self.next_due,self.clock()+max(0,data['blocked_until']-now))

    def delay(self,weight=2):
        now=self.clock()
        while self.requests and now-self.requests[0][0]>=600:self.requests.popleft()
        window=0.
        if sum(w for _,w in self.requests)+weight>60:
            window=max(0.,600-(now-self.requests[0][0]))
        return max(0.,self.next_due-now,window)

    def metrics(self):
        return dict(connected=bool(self.ib and self.ib.isConnected()),busy=self.busy,
                    connections=self.connections,requests=self.calls,next_retry_s=round(self.delay(),2),
                    last_error=self.error,lease_held=self.lease is not None)

    def on_error(self,req_id,code,msg,contract):
        if code in (1100,1101,1300,10197):
            self.epoch+=1
            self.upstream_lost=True
            self.error="connection"
            self.next_due=max(self.next_due,self.clock()+60)
            if code==1300:
                self.port_blocked=True
                latch_port(self.runtime)
        elif code==1102 and not self.port_blocked:
            # Keep the socket only if no loss was observed.
            if not self.upstream_lost:self.error=None

    def blocked(self):
        return self.port_blocked or (self.runtime is not None and (self.runtime/PORT_HOLD).exists())

    def close(self):
        # Do not release ownership before disconnect succeeds.
        if self.ib is not None:
            self.ib.disconnect()
            if self.ib.isConnected():raise RuntimeError("Historical disconnect not confirmed")
            self.ib=None
        if self.lease is not None:self.lease.close();self.lease=None

    def release_idle(self):
        if not self.busy and self.last_use is not None and self.clock()-self.last_use>=self.idle:
            self.close()

    async def ensure(self):
        if self.blocked() or not self.allowed() or self.delay()>0:return False
        if self.ib is not None and self.ib.isConnected() and not self.upstream_lost:return True
        self.close()
        if self.runtime is None:raise HistoryDeferred("Exclusive history runtime required")
        lease=(self.runtime/HISTORY_LOCK).open("a")
        try:fcntl.flock(lease,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:
            lease.close()
            return False
        self.lease=lease
        try:
            self._load_pacing()
            if self.delay()>0:
                self.close()
                return False
            self.ib=self.factory()
            self.ib.RaiseRequestErrors=True
            self.upstream_lost=False
            if hasattr(self.ib,'errorEvent'):self.ib.errorEvent += self.on_error
            await self.ib.connectAsync(os.getenv("OF_IB_HOST","127.0.0.1"),int(os.getenv("OF_IB_PORT","4002")),
                                       clientId=int(os.getenv("OF_BACKFILL_CLIENT_ID","184")),timeout=10,readonly=True)
            if not self.ib.isConnected() or self.upstream_lost or self.blocked():raise ConnectionError("Historical connection not established")
            self.connections+=1
            self.last_use=self.clock()
            self.error=None
            return True
        except BaseException:
            self.next_due=max(self.next_due,self.clock()+60)
            self.error="connection"
            self.close()
            raise

    async def _request(self,name,args,kwargs,weight=1,external=None):
        if self.busy or self.blocked() or self.upstream_lost or not self.allowed() or self.delay(weight)>0 or self.ib is None or not self.ib.isConnected():
            raise HistoryDeferred("Historical request deferred")
        self._save_pacing()
        self.busy=True
        now=self.clock()
        self.next_due=now+self.spacing
        self.requests.append((now,weight))
        self.calls+=1
        epoch=self.epoch
        try:
            result=await external() if external is not None else await getattr(self.ib,name)(*args,**kwargs)
            if epoch!=self.epoch or self.upstream_lost or self.blocked():
                self.close()
                raise ConnectionError('Historical response invalidated by connectivity event')
            self.error=None
            return result
        except asyncio.CancelledError:
            self.error="cancelled"
            self.close()
            raise
        except Exception as exc:
            _,reason=history_error(exc)
            self.error=reason
            if reason=="pacing":
                self.next_due=max(self.next_due,self.clock()+600)
                self._save_pacing()
            if reason in ("connection","timeout") or self.ib is None or not self.ib.isConnected():
                self.next_due=max(self.next_due,self.clock()+60)
                self.close()
            raise
        finally:
            self.busy=False
            self.last_use=self.clock()

    async def external_request(self,operation):
        """Live client's initial historical stream consumes the same lease/pacing budget."""
        return await self._request("external",(),{},1,external=operation)

    async def reqHistoricalTicksAsync(self,*args,**kwargs):
        kind=kwargs.get("whatToShow",args[4] if len(args)>4 else None)
        return await self._request("reqHistoricalTicksAsync",args,kwargs,2 if kind=="BID_ASK" else 1)
    async def reqHistoricalDataAsync(self,*args,**kwargs):
        return await self._request("reqHistoricalDataAsync",args,kwargs,2 if kwargs.get("whatToShow")=="BID_ASK" else 1)
    async def reqHistoricalScheduleAsync(self,*args,**kwargs):
        return await self._request("reqHistoricalScheduleAsync",args,kwargs)
    async def reqContractDetailsAsync(self,*args,**kwargs):
        return await self._request("reqContractDetailsAsync",args,kwargs)
    async def qualifyContractsAsync(self,*args,**kwargs):
        return await self._request("qualifyContractsAsync",args,kwargs)
