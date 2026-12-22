"""Offline stopped recovery gate and exact historical acquisition fixtures."""
import hashlib
import tempfile
import unittest
from datetime import datetime,timezone
from pathlib import Path
from types import SimpleNamespace as NS
from .collector import Collector
from .engine import day_et
from .health import ENABLE,UNCLEAN,atomic_json
from .december_ohlcv import HISTORY_LOCK
from .startup import RECOVERY_APPROVAL
from .repair_scope import SCOPE,load_scope
from .recovery_mode import REQUIRED,approval_for,recover

class FakeSession:
    def __init__(self,t):self.t=t;self.calls=0;self.ok=True
    def allowed(self):return self.ok
    def delay(self):return 0
    async def ensure(self):return True
    async def qualifyContractsAsync(self,c):self.calls+=1;return [c]
    async def reqHistoricalDataAsync(self,*a,**k):
        self.calls+=1
        return [NS(date=datetime.fromtimestamp(self.t,timezone.utc),open=100,high=100,low=100,close=100,volume=4)]
    async def reqHistoricalTicksAsync(self,*a):
        self.calls+=1
        kind=a[4]
        def date(t):return datetime.fromtimestamp(t,timezone.utc)
        if kind=="BID_ASK":
            return [NS(time=date(t),priceBid=99,priceAsk=100,sizeBid=1,sizeAsk=1) for t in (self.t,self.t+300)]
        return [NS(time=date(t),price=100,size=2,exchange="",specialConditions="") for t in (self.t+1,self.t+1,self.t+300)]

class RecoveryModeTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name);watch=self.root/"watch.csv";watch.write_text("ticker\nCOHR\n")
        self.runtime=self.root/"live";self.c=Collector(watch,self.runtime,demo=False)
        self.addCleanup(self.c.db.close)
        self.t=int(datetime(2026,12,4,15,30,tzinfo=timezone.utc).timestamp())
        self.day=day_et(self.t);self.now=self.t+1200
        (self.runtime/ENABLE).touch();(self.root/"watchdog_hold").touch();(self.runtime/HISTORY_LOCK).touch()
        atomic_json(self.runtime/UNCLEAN,{"format":1,"run_id":1,"started":self.t})
        digest=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
        atomic_json(self.runtime/SCOPE,{"format":1,"reviewed":True,"hold_source":"unclean","hold_sha256":digest(self.runtime/UNCLEAN),
                    "ranges":[{"key":"COHR","day":self.day,"start":self.t,"stop":self.t+60}]})
        self.data=dict.fromkeys(REQUIRED,True)
        self.data.update(format=1,mode="HISTORY_RECOVERY_ONLY",commit="a"*40,approved_epoch=self.now,
            last_history_stopped_epoch=self.now-600,hold_sha256=digest(self.runtime/UNCLEAN),scope_sha256=digest(self.runtime/SCOPE),
            max_requests=5,instruments={"COHR":{"conId":123,"bin_cents":10,"big_size":500}})
        atomic_json(self.runtime/RECOVERY_APPROVAL,self.data)
    def approval(self):return approval_for(self.runtime,now=self.now,commit="a"*40)
    def factory(self,key,con):return NS(symbol=key,conId=con,secType="STK",exchange="SMART",currency="USD")
    async def test_exact_approved_stopped_recovery(self):
        with self.assertRaises(ValueError):load_scope(self.runtime,self.now)
        approval=self.approval()
        self.c.raw("COHR","trade",self.t+1,self.t+2,100,1,side="unknown");self.c.db.commit()
        out=await recover(self.c.db,FakeSession(self.t),approval,self.factory,now=self.now)
        self.assertEqual(out["status"],"REVIEW_REQUIRED")
        self.assertEqual(out["requests"],4)
        self.assertEqual(out["review_minutes"],1)
        self.assertFalse(out["coverage_certified"])
        self.assertTrue((self.runtime/UNCLEAN).exists())
        self.assertEqual(self.c.db.execute("SELECT count(*) FROM ticks").fetchone()[0],1)
        self.assertEqual(self.c.db.execute("SELECT count(*) FROM gap_ticks WHERE kind='TRADES'").fetchone()[0],2)
    async def test_budget_and_exact_contract(self):
        approval=self.approval();approval["budget"]=1
        out=await recover(self.c.db,FakeSession(self.t),approval,self.factory,now=self.now)
        self.assertEqual(out["status"],"DEFERRED")
        self.assertEqual(out["requests"],1)
        out=await recover(self.c.db,FakeSession(self.t),self.approval(),lambda k,c:self.factory(k,c+1),now=self.now)
        self.assertEqual(out["status"],"BLOCKED")
        self.assertEqual(out["requests"],1)
    async def test_missing_evidence_and_changed_scope(self):
        self.data["execution_reconciled"]=False
        atomic_json(self.runtime/RECOVERY_APPROVAL,self.data)
        with self.assertRaises(ValueError):self.approval()
        self.data["execution_reconciled"]=True
        atomic_json(self.runtime/RECOVERY_APPROVAL,self.data)
        atomic_json(self.runtime/UNCLEAN,{"format":1,"run_id":2,"started":self.t})
        with self.assertRaises(ValueError):self.approval()

if __name__=="__main__":unittest.main()
