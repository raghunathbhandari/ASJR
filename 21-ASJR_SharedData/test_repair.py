"""Read-only repair projection and callback/SQLite contention fixtures."""
import sqlite3
import hashlib
import json
from datetime import datetime,timezone
from types import SimpleNamespace
import tempfile
import threading
import time
import unittest
from pathlib import Path
from .collector import Collector
from .engine import Flow,day_et
from .repair_projection import replacement
from .live_writer import LiveTickWriter
from .december_ohlcv import manual_allowed
from .health import ENABLE,COVERAGE_HOLD,atomic_json
from .repair_scope import SCOPE,load_scope,next_repair
from .reviewed_repair import REVIEWED,archive_path,project_record,load_reviewed,restore_rows,annotate

class RepairTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        root=Path(tmp.name);watch=root/"watch.csv";watch.write_text("ticker\nCOHR\n")
        self.c=Collector(watch,root/"runtime",demo=False)
        self.addCleanup(self.c.db.close)
        self.t=1796736000//300*300
        self.day=day_et(self.t)
    def fixture(self,official):
        c=self.c;t=self.t;d=self.day
        c.raw("COHR","trade",t+1,time.time(),100,1,side="unknown")
        c.db.execute("INSERT INTO candle_backfill VALUES(?,?,?,?,?,?,?,?)",("COHR",d,t,100,100,100,100,official))
        for k in ("BID_ASK","TRADES"):
            c.db.execute("INSERT INTO gap_tick_jobs VALUES(?,?,?,?,?,?)",("COHR",d,t,k,t+300,1))
        c.db.execute("INSERT INTO gap_tick_minutes VALUES(?,?,?,?,?,?)",("COHR",d,t,10,500,"{}"))
        c.db.execute("INSERT INTO gap_tick_built VALUES(?,?,?,?,?)",("COHR",d,t,10,500))
        sql="INSERT INTO gap_ticks(symbol,day,start,kind,ts,price,size,bid,ask,bid_size,ask_size,exchange,conditions) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)"
        c.db.execute(sql,("COHR",d,t,"BID_ASK",t,None,None,99,100,1,1,"",""))
        for _ in range(2):c.db.execute(sql,("COHR",d,t,"TRADES",t+1,100,2,None,None,None,None,"",""))
        c.db.commit()
    def test_projection_replaces_not_adds(self):
        self.fixture(4)
        out=replacement(self.c.runtime,"COHR",self.day,self.t,10,500,now=self.t+120)
        self.assertEqual(out["status"],"REVIEW_REQUIRED")
        self.assertEqual(out["projection"]["trades"],2)
        self.assertEqual(out["projection"]["volumes"]["buy"],4)
        self.assertFalse(out["coverage_certified"])
        self.assertEqual(self.c.db.execute("SELECT count(*) FROM ticks").fetchone()[0],1)
    def test_mismatch_blocks(self):
        self.fixture(5)
        out=replacement(self.c.runtime,"COHR",self.day,self.t,10,500,now=self.t+120)
        self.assertEqual(out["status"],"BLOCKED")
    def test_price_mismatch_blocks(self):
        self.fixture(4)
        self.c.db.execute("UPDATE candle_backfill SET high=101")
        self.c.db.commit()
        out=replacement(self.c.runtime,"COHR",self.day,self.t,10,500,now=self.t+120)
        self.assertEqual(out["status"],"BLOCKED")
        self.assertIn("prices",out["reason"])
    def test_review_scope_schedules_partial_capture(self):
        t=int(datetime(2026,12,4,15,30,tzinfo=timezone.utc).timestamp())
        day=day_et(t);c=self.c
        self.assertEqual(load_scope(c.runtime,t+600),())
        atomic_json(c.runtime/COVERAGE_HOLD,{"format":1,"reason":1100})
        payload={"format":1,"reviewed":True,"hold_sha256":hashlib.sha256((c.runtime/COVERAGE_HOLD).read_bytes()).hexdigest(),
                 "ranges":[{"key":"COHR","day":day,"start":t,"stop":t+60}]}
        atomic_json(c.runtime/SCOPE,payload)
        scope=load_scope(c.runtime,t+600)
        flow=c.flow("COHR");flow.add(t+1,100,1,"buy")
        c.db.execute("INSERT INTO candle_backfill VALUES(?,?,?,?,?,?,?,?)",("COHR",day,t,100,100,100,100,4))
        c.db.commit()
        contract=SimpleNamespace(symbol="COHR",secType="STK",exchange="SMART")
        item=("COHR",contract,flow,False,"COHR")
        out=next_repair(c.gapfill.tickfill,[item],scope,t+600)
        self.assertEqual(out[-1],("COHR",day,t,"BID_ASK",t))
        self.assertEqual(flow.trades,1)
        self.assertEqual(c.db.execute("SELECT count(*) FROM gap_tick_jobs").fetchone()[0],2)
        self.assertTrue((c.runtime/COVERAGE_HOLD).exists())
        payload["ranges"].append(payload["ranges"][0])
        atomic_json(c.runtime/SCOPE,payload)
        with self.assertRaises(ValueError):load_scope(c.runtime,t+600)
        payload["ranges"].pop()
        atomic_json(c.runtime/SCOPE,payload)
        atomic_json(c.runtime/COVERAGE_HOLD,{"format":1,"reason":1300})
        with self.assertRaises(ValueError):load_scope(c.runtime,t+600)
    def test_reviewed_replacement_restore_exact_frames_and_changed_evidence(self):
        t=int(datetime(2026,12,4,15,30,tzinfo=timezone.utc).timestamp())
        self.t=t;self.day=day_et(t);self.fixture(4)
        root=self.c.runtime
        atomic_json(root/COVERAGE_HOLD,{"format":1,"reason":1100})
        hold=(root/COVERAGE_HOLD).read_bytes();hh=hashlib.sha256(hold).hexdigest()
        atomic_json(root/SCOPE,{"format":1,"reviewed":True,"hold_sha256":hh,
                    "ranges":[{"key":"COHR","day":self.day,"start":t,"stop":t+60}]})
        scope=(root/SCOPE).read_bytes();sh=hashlib.sha256(scope).hexdigest()
        proposal=project_record(root,"COHR",self.day,t,10,500,now=t+600)
        for kind,h,raw in (("hold",hh,hold),("scope",sh,scope)):
            path=archive_path(root,kind,h);path.write_bytes(raw);path.chmod(0o600)
        atomic_json(root/REVIEWED,{"format":1,"reviewed":True,"entries":[proposal["proposed_record"]]})
        records=load_reviewed(root,now=t+600)
        original=list(self.c.db.execute("SELECT run_id,ts,price,size,side FROM ticks ORDER BY ts,id"))
        flow=Flow(10,500);rows,repaired=restore_rows(iter(original),records,"COHR",t,t+60,flow)
        for _,ts,p,v,side in rows:flow.add(ts,p,v,side)
        flow.reviewed_repair_minutes=repaired
        expected=Flow(10,500)
        for _ in range(2):expected.add(t+1,100,2,"buy")
        for frame in (1,5,15,60,240):
            self.assertEqual(flow.full_snapshot(frame),expected.full_snapshot(frame))
            snapshot=annotate(flow.full_snapshot(frame),flow,frame)
            self.assertEqual(snapshot["reviewed_repair_minutes"],1)
            self.assertEqual(snapshot["bars"][0]["reviewed_repair_minutes"],1)
        self.assertEqual(len(original),1)
        self.assertTrue((root/COVERAGE_HOLD).exists())
        self.c.db.execute("UPDATE ticks SET size=2")
        self.c.db.commit()
        with self.assertRaises(ValueError):load_reviewed(root,now=t+600)
        self.assertEqual(self.c.db.execute("SELECT count(*) FROM ticks").fetchone()[0],1)
    def test_open_minute_rejected(self):
        with self.assertRaises(ValueError):replacement(self.c.runtime,'COHR',self.day,self.t,10,500,now=self.t+30)
    def test_manual_seed_hold(self):
        self.assertTrue(manual_allowed(self.c.runtime))
        (self.c.runtime/ENABLE).touch()
        self.assertFalse(manual_allowed(self.c.runtime))
    def test_callback_with_contending_history(self):
        c=self.c;c.demo=True
        w=LiveTickWriter(c.runtime/"ticks.sqlite",run_id=c.run_id)
        w.start();c.live_writer=w
        lock=threading.Event();release=threading.Event()
        def history():
            db=sqlite3.connect(w.path)
            try:
                db.execute("BEGIN IMMEDIATE")
                lock.set();release.wait(2)
                db.rollback()
            finally:db.close()
        worker=threading.Thread(target=history);worker.start()
        samples=[]
        try:
            self.assertTrue(lock.wait(2))
            for i in range(1500):
                begin=time.perf_counter()
                c.quote("COHR",self.t+i//20,99,100,1,1)
                c.trade("COHR",self.t+i//20,100,1)
                samples.append((time.perf_counter()-begin)*1000)
        finally:
            release.set();worker.join(3);w.close()
        self.assertEqual(w.metrics()["committed"],3000)
        self.assertEqual(c.flow("COHR").trades,1500)
        samples.sort()
        print("SHARED_CALLBACK_FIXTURE | quote+trade p95 ms="+str(round(samples[1424],4))+" | persistence p95 ms="+str(w.metrics()["persistence_p95_ms"]))

if __name__=="__main__":unittest.main()
