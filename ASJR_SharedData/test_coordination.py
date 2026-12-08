"""Offline B2 tests: live pressure, cache source, atomic cursors and recovery."""
import sqlite3
import tempfile
import time
import unittest
from datetime import datetime,timezone
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch
from .collector import Collector
from .engine import Flow,FlowSnapshotCache
from .gapfill import GapFill
from .live_writer import LiveTickWriter, WriterFault
from .recovery_report import report
from .tickbackfill import TickBackfill

class CoordinationTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        root=Path(tmp.name);watch=root/"watch.csv";watch.write_text("ticker\nCOHR\n")
        self.c=Collector(watch,root/"runtime",demo=False)
        self.addCleanup(self.c.db.close)
        self.w=LiveTickWriter(self.c.runtime/"ticks.sqlite",run_id=self.c.run_id)
        self.c.live_writer=self.w
    def start(self):
        self.w.start()
        self.addCleanup(self.stop)
    def stop(self):
        try:self.w.close()
        except WriterFault:pass
    def wait(self,predicate):
        deadline=time.monotonic()+3
        while not predicate() and time.monotonic()<deadline:time.sleep(.01)
        self.assertTrue(predicate())
    def row(self,ts=100):
        return (self.c.run_id,"COHR","trade",ts,time.time(),100,1,None,None,None,None,"unknown","","")
    def test_live_commits_do_not_invalidate_history(self):
        self.start();g=self.c.gapfill;g.refresh_external(self.c)
        previous=g.cache_invalidations
        g.cache[("COHR","fixture")]={"saved":True}
        self.w.enqueue(self.row())
        self.wait(lambda:self.w.metrics()["committed"]==1)
        g.refresh_external(self.c)
        self.assertEqual(g.cache_invalidations,previous)
        self.assertIn(("COHR","fixture"),g.cache)
    def test_external_commit_invalidates_same_length(self):
        self.c.db.execute("INSERT INTO candle_backfill VALUES('COHR','fixture',60,100,100,100,100,1)")
        self.c.db.commit();self.start()
        g=self.c.gapfill;g.refresh_external(self.c);version=self.w.metrics()["external_version"]
        self.assertEqual(g.rows("COHR","fixture")[60]["volume"],1)
        with sqlite3.connect(self.w.path) as db:
            db.execute("UPDATE candle_backfill SET volume=2 WHERE ts=60")
        self.wait(lambda:self.w.metrics()["external_version"]!=version)
        g.refresh_external(self.c)
        self.assertEqual(g.rows("COHR","fixture")[60]["volume"],2)
    def test_v2_reference_sql_cache_exact_and_invalidated(self):
        g=self.c.gapfill;ref=g.reference
        day="2026-12-04";t=1796398200
        self.c.db.execute("INSERT INTO reference_bars VALUES(?,?,?,?,?,?,?,?,?)",("COHR",day,t,100,101,99,100,2,100))
        self.c.db.commit();self.start();g.refresh_external(self.c)
        cache=FlowSnapshotCache()
        with cache.activate(Flow()):
            first=ref.read("COHR",day,t,t+60)
            self.assertEqual(first,ref.read("COHR",day,t,t+60))
            self.assertEqual(ref.v2_row_hits,1)
            self.c.db.execute("UPDATE reference_bars SET volume=3")
            self.c.db.commit()
            self.assertEqual(ref.read("COHR",day,t,t+60)[0]["volume"],3)
            version=self.w.metrics()["external_version"]
            with sqlite3.connect(self.w.path) as db:db.execute("UPDATE reference_bars SET volume=4")
            self.wait(lambda:self.w.metrics()["external_version"]!=version)
            g.refresh_external(self.c)
            self.assertEqual(ref.read("COHR",day,t,t+60)[0]["volume"],4)
        self.assertEqual(ref.read("COHR",day,t,t+60)[0]["volume"],4)
    def test_pressure_and_stale_observation(self):
        g=self.c.gapfill
        self.assertTrue(g.live_pressure(self.c))
        self.start();self.assertFalse(g.live_pressure(self.c))
        g.refresh_external(self.c)
        count=g.cache_invalidations
        with patch.object(self.w,"metrics",return_value=dict(status="READY",pending=2500,capacity=10000,oldest_ms=0,external_version=1,external_observation_age_ms=999)):
            self.assertTrue(g.live_pressure(self.c))
            g.refresh_external(self.c)
        self.assertGreater(g.cache_invalidations,count)
    def test_no_repeat_schedule_writes_and_stale_page(self):
        db=self.c.db;w=TickBackfill(db);f=Flow()
        t=int(datetime(2026,12,4,15,30,tzinfo=timezone.utc).timestamp());f.add(t,100,1,"buy");f.add(t+240,101,1,"buy")
        recovered={t+60:{"volume":10}}
        starts=w.schedule("COHR",f,recovered,t+600)
        self.assertEqual(starts,[t]);changes=db.total_changes
        w.schedule("COHR",f,recovered,t+600)
        self.assertEqual(db.total_changes,changes)
        self.assertFalse(db.in_transaction)
        with patch.object(w,"schedule",side_effect=AssertionError("duplicate schedule")):
            job=w.next_job("COHR",f,recovered,scheduled_starts=starts)
        self.assertEqual(job,("COHR",f.day,t,"BID_ASK",t))
        q=lambda ts:NS(time=datetime.fromtimestamp(ts,timezone.utc),priceBid=99,priceAsk=100,sizeBid=1,sizeAsk=1)
        self.assertTrue(w.save_page(job,[q(t+1),q(t+300)]))
        self.assertFalse(w.save_page(job,[q(t+1),q(t+300)]))
        self.assertEqual(db.execute("SELECT count(*) FROM gap_ticks").fetchone()[0],1)
        self.assertEqual(w.processing_metrics()["tick_save_samples"],2)
        self.assertGreaterEqual(w.processing_metrics()["tick_save_p95_ms"],0)
    def test_unclean_evidence_read_only(self):
        self.start();self.w.enqueue(self.row(125));self.wait(lambda:self.w.metrics()["committed"]==1)
        r=report(self.c.runtime)
        self.assertEqual(r["status"],"BLOCKED")
        self.assertEqual(r["committed_streams"][0]["review_from_minute"],120)
        self.assertTrue(self.w.marker.exists())
        self.assertEqual(self.c.db.execute("SELECT count(*) FROM ticks").fetchone()[0],1)
    def test_persistence_percentile(self):
        self.start();self.w.enqueue(self.row());self.w.close()
        self.assertIsNotNone(self.w.metrics()["persistence_p95_ms"])
        self.assertGreaterEqual(self.w.metrics()["persistence_p95_ms"],0)
    def test_busy_code(self):
        exc=sqlite3.OperationalError("fixture");exc.sqlite_errorcode=sqlite3.SQLITE_BUSY
        self.assertTrue(GapFill.is_busy(exc))
        exc.sqlite_errorcode=sqlite3.SQLITE_ERROR
        self.assertFalse(GapFill.is_busy(exc))

if __name__=="__main__":unittest.main()
