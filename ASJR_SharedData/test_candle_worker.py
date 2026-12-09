"""Offline fixture tests for secondary candle worker."""
import asyncio
from datetime import datetime, timezone
import sqlite3
from types import SimpleNamespace as Obj
import unittest
from .ticker_registry import Registry, QualifiedStock
from .candle_worker import Candle, CandleStore, CandleWorker, RecoveryWindow

T=1800000000
def bar(t=T,close=100,volume=10):
    return Obj(date=datetime.fromtimestamp(t,timezone.utc),open=100,high=110,low=90,close=close,volume=volume)

class Event:
    def __init__(self):self.handlers=[]
    def __iadd__(self,fn):self.handlers.append(fn);return self
    def __isub__(self,fn):self.handlers.remove(fn);return self
    def emit(self,*args):
        for fn in self.handlers[:]:fn(*args)

class Bars(list):
    def __init__(self,values,contract):
        super().__init__(values);self.updateEvent=Event();self.contract=contract;self.reqId=100+contract.conId

def contract(meta):
    return Obj(conId=meta.con_id,secType="STK",currency="USD",exchange="SMART")

class IB:
    def __init__(self):self.calls=[];self.cancelled=[];self.connected=True
    def isConnected(self):return self.connected
    async def reqHistoricalDataAsync(self,c,**kw):
        self.calls.append(kw);return Bars([bar(T-60),bar(T)],c)
    def cancelHistoricalData(self,bars):self.cancelled.append(bars.reqId)

class History:
    def __init__(self):self.calls=[]
    def allowed(self):return True
    def delay(self):return 0
    async def ensure(self):return True
    async def reqHistoricalDataAsync(self,c,**kw):
        self.calls.append(kw);return [bar(T-120),bar(T-60),bar(T)]

class WorkerTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.db=sqlite3.connect(":memory:")
        self.store=CandleStore(self.db)
        self.now=T+5;self.monotonic=1000
        self.w=CandleWorker(self.store,lambda:self.now,lambda:self.monotonic)
        self.r=Registry.defaults().add_secondary(QualifiedStock("NVDA",101,"NASDAQ","0.01"))
        self.w.apply_registry(self.r)
        self.ib=IB()
    def tearDown(self):self.db.close()

    async def test_persistent_stream_and_closed_minute(self):
        self.assertTrue(await self.w.reconcile(self.ib,contract,lambda:True))
        self.assertEqual(len(self.ib.calls),1)
        self.assertTrue(self.ib.calls[0]["keepUpToDate"])
        self.assertEqual(self.ib.calls[0]["barSizeSetting"],"1 min")
        self.assertEqual(self.w.flush(),1)
        self.assertEqual(len(self.store.bars(101,T-120,T+60)),1)
        bars=self.w.active[101][0]
        bars[-1]=bar(T,101,15);bars.updateEvent.emit(bars,False)
        self.assertEqual(self.w.flush(),0)
        self.now=T+65;bars.append(bar(T+60));bars.updateEvent.emit(bars,True)
        self.assertEqual(self.w.flush(),1)
        self.assertEqual(self.store.bars(101,T-60,T+60)[-1]["volume"],15)
        self.assertFalse(await self.w.reconcile(self.ib,contract,lambda:True))
        self.assertEqual(len(self.ib.calls),1)

    async def test_disable_and_old_callback(self):
        await self.w.reconcile(self.ib,contract,lambda:True)
        bars,cb,_=self.w.active[101]
        self.w.apply_registry(self.r.set_secondary("NVDA",False))
        await self.w.reconcile(self.ib,contract,lambda:True)
        self.assertEqual(len(self.ib.cancelled),1)
        cb(bars,False)
        self.assertNotIn(101,self.w.updated)
        self.assertFalse(self.w.active)

    async def test_reset_and_reconnect_paced(self):
        await self.w.reconcile(self.ib,contract,lambda:True)
        self.assertTrue(self.w.bar_reset(self.ib,201))
        self.assertFalse(await self.w.reconcile(self.ib,contract,lambda:True))
        self.monotonic+=61
        self.assertTrue(await self.w.reconcile(self.ib,contract,lambda:True))
        self.ib.connected=False;self.w.disconnected()
        self.assertFalse(self.w.active)
        self.assertFalse(self.w.updated)

    async def test_recovery_missing_only_dedup(self):
        w=RecoveryWindow(101,"2027-01-15",T-120,T)
        self.assertEqual(self.w.queue_windows([w,w]),1)
        h=History()
        self.assertTrue(await self.w.recover_one(h,contract))
        self.assertFalse(h.calls[0]["keepUpToDate"])
        self.assertEqual(self.w.flush(),2)
        self.assertEqual(self.store.missing(101,T-120,T),[])
        self.assertFalse(await self.w.recover_one(h,contract))
        self.monotonic+=901
        self.assertFalse(await self.w.recover_one(h,contract))
        self.assertEqual(len(h.calls),1)
        self.assertEqual(len(self.w.windows),0)

    async def test_no_future_or_wrong_contract(self):
        with self.assertRaises(ValueError):self.w.queue_windows([RecoveryWindow(101,"2027-01-15",T,T+60)])
        self.assertFalse(await self.w.reconcile(self.ib,lambda m:Obj(conId=999,secType="STK",currency="USD",exchange="SMART"),lambda:True))
        self.assertEqual(self.ib.calls,[])
        self.assertEqual(self.w.invalid,0)

    async def test_bounded_queue_fail_closed(self):
        w=CandleWorker(self.store,lambda:self.now,lambda:self.monotonic,capacity=1)
        w.apply_registry(self.r)
        self.assertTrue(w._enqueue(101,Candle.from_bar(bar(T-60)),"seed"))
        self.assertFalse(w._enqueue(101,Candle.from_bar(bar(T-120)),"history"))
        self.assertTrue(w.write_fault)
        self.assertFalse(await w.reconcile(self.ib,contract,lambda:True))
        self.assertEqual(w.flush(),1)

    async def test_history_does_not_overwrite_live(self):
        self.store.write([(101,*Candle.from_bar(bar(T-60,101)).values(),"stream")])
        self.store.write([(101,*Candle.from_bar(bar(T-60,99)).values(),"history")])
        self.assertEqual(self.store.bars(101,T-60,T)[0]["close"],101)
        self.assertEqual(self.store.bars(101,T-60,T)[0]["footprint"],[])

    async def test_failed_ticker_does_not_block_next(self):
        self.w.apply_registry(self.r.add_secondary(QualifiedStock("AMD",102,"NASDAQ","0.01")))
        def resolver(meta):
            if meta.con_id==101:raise ValueError("fixture")
            return contract(meta)
        self.assertFalse(await self.w.reconcile(self.ib,resolver,lambda:True))
        self.monotonic+=26
        self.assertTrue(await self.w.reconcile(self.ib,resolver,lambda:True))
        self.assertIn(102,self.w.active)
        self.assertNotIn(101,self.w.active)
