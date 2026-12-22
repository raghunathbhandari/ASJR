"""Coverage and burst replay checks against disposable SQLite fixtures."""
import random
import tempfile
import time
import unittest
from pathlib import Path
from .collector import Collector
from .coverage_review import plan
from .engine import Flow,day_et
from .live_writer import LiveTickWriter

class ReplayTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        root=Path(tmp.name);watch=root/"watch.csv";watch.write_text("ticker\nCOHR\n")
        self.c=Collector(watch,root/"runtime",demo=False)
        self.addCleanup(self.c.db.close)
        self.start=1796736000//300*300
        self.day=day_et(self.start)
    def test_partial_minute_not_complete(self):
        c=self.c;t=self.start
        c.raw("COHR","trade",t+1,time.time(),100,2,side="unknown")
        c.db.execute("INSERT INTO candle_backfill VALUES(?,?,?,?,?,?,?,?)",("COHR",self.day,t,100,100,100,100,10))
        c.db.commit()
        out=plan(c.runtime,"COHR",self.day,t,t+60,10,500)
        self.assertEqual(out["minutes"][0]["status"],"MISSING_EVIDENCE")
        self.assertEqual(out["minutes"][0]["captured_volume"],2)
        self.assertFalse(out["coverage_certified"])
    def test_ready_requires_both_streams_and_build(self):
        c=self.c;t=self.start;day=self.day
        c.raw("COHR","trade",t+1,time.time(),100,2,side="unknown")
        c.db.execute("INSERT INTO candle_backfill VALUES(?,?,?,?,?,?,?,?)",("COHR",day,t,100,100,100,100,10))
        for kind in ("BID_ASK","TRADES"):
            c.db.execute("INSERT INTO gap_tick_jobs VALUES(?,?,?,?,?,?)",("COHR",day,t,kind,t+300,1))
        c.db.execute("INSERT INTO gap_tick_minutes VALUES(?,?,?,?,?,?)",("COHR",day,t,10,500,"{}"))
        c.db.commit()
        self.assertEqual(plan(c.runtime,"COHR",day,t,t+60,10,500)["minutes"][0]["status"],"MISSING_EVIDENCE")
        c.db.execute("INSERT INTO gap_tick_built VALUES(?,?,?,?,?)",("COHR",day,t,10,500))
        c.db.commit()
        out=plan(c.runtime,"COHR",day,t,t+60,10,500)
        self.assertEqual(out["minutes"][0]["status"],"REVIEW_REPLACEMENT")
        self.assertFalse(out["coverage_certified"])
        self.assertEqual(c.db.execute("SELECT count(*) FROM ticks").fetchone()[0],1)
    def test_bounds(self):
        with self.assertRaises(ValueError):plan(self.c.runtime,"COHR",self.day,1,100,10,500)
    def test_burst_replay_exact_fifo_and_aggregate(self):
        c=self.c;w=LiveTickWriter(c.runtime/"ticks.sqlite",run_id=c.run_id)
        w.start()
        rng=random.Random(19)
        flow=Flow(10,500)
        rows=[]
        try:
            for i in range(8000):
                ts=self.start+i//20
                price=100+rng.randrange(10)/10
                size=rng.randrange(1,4)
                side=("buy","sell","unknown")[i%3]
                row=(c.run_id,"COHR","trade",ts,time.time(),price,size,None,None,None,None,side,"","")
                rows.append((ts,price,size,side));w.enqueue(row);flow.add(ts,price,size,side)
        finally:w.close()
        actual=c.db.execute("SELECT ts,price,size,side FROM ticks ORDER BY id").fetchall()
        self.assertEqual(actual,rows)
        restored=Flow(10,500)
        for row in actual:restored.add(*row)
        for minutes in (1,5,15,60,240):self.assertEqual(flow.full_snapshot(minutes),restored.full_snapshot(minutes))
        m=w.metrics()
        self.assertEqual((m["accepted"],m["committed"],m["rejected"],m["pending"]),(8000,8000,0,0))
        print("SHARED_REPLAY_FIXTURE | records=8000 | exact parity=5 frames | persistence p95 ms="+str(m["persistence_p95_ms"]))

if __name__=="__main__":unittest.main()
