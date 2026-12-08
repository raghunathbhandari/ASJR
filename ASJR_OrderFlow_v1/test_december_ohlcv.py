import sqlite3
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from december_ohlcv import DecemberCandles, windows, floor_for, MARKER
from referencefill import clock

class DecemberPolicyTest(unittest.TestCase):
    def test_shared_hold_fences_manual_and_history_download(self):
        from december_ohlcv import shared_fenced as seed_fenced
        from history import shared_fenced as download_fenced
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for check in (seed_fenced,download_fenced):
                self.assertFalse(check(root))
            for name in ('enable_shared_import_v2','shared_import_pilot_approval.json',
                         'shared_import_port_hold','shared_live_writer_unclean',
                         'shared_import_coverage_hold.json'):
                marker=root/name
                marker.touch()
                for check in (seed_fenced,download_fenced):
                    self.assertTrue(check(root),name)
                marker.unlink()

    def test_dates_and_types(self):
        sessions=[(d,clock(d,9,30),clock(d,16)) for d in ("2026-11-30","2026-12-01","2026-12-04","2026-12-07")]
        self.assertEqual({j[2] for j in windows("COHR",sessions)},{"2026-12-01","2026-12-04"})
        self.assertEqual({j[1] for j in windows("COHR",sessions)},{"rth","pre","post"})
        self.assertEqual({j[1] for j in windows("MES",sessions)},{"future"})
        self.assertEqual(floor_for("MES",Path(".")),"2026-12-07")
        self.assertIsNone(floor_for("AAPL",Path(".")))

    def test_manual_trigger_and_disable(self):
        with tempfile.TemporaryDirectory() as tmp:
            db=sqlite3.connect(":memory:")
            self.addCleanup(db.close)
            d=DecemberCandles(db,tmp)
            c=SimpleNamespace(enabled={"COHR":True,"MES":False,"MNQ":True},
                              futures={"COHR":False,"MES":True,"MNQ":True})
            self.assertIsNone(d.next_job(c))
            (Path(tmp)/MARKER).touch()
            job=d.next_job(c)
            self.assertEqual(job[:2],("COHR","schedule"))
            with db:d.mark(job,4,"planned")
            self.assertEqual(d.next_job(c)[:2],("MNQ","schedule"))
            self.assertEqual(db.execute("SELECT count(*) FROM december_ohlcv_jobs").fetchone()[0],3)
            self.assertIsNone(d.next_job(c,blocked={"MNQ"}))

    def test_futures_tick_days_follow_broker_schedule(self):
        from futuresfeed import FuturesFill
        db=sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        f=FuturesFill(db)
        key="FUT:MES:123"
        self.assertEqual(f.eligible_tick_days(key,"2026-12-07"),set())
        f.schedules[key]=(1,[("2026-12-04",1,2),("2026-12-07",3,4)])
        self.assertEqual(f.eligible_tick_days(key,"2026-12-07"),{"2026-12-07"})

    def test_stock_tick_days_exclude_stale_flow_dates(self):
        from gapfill import GapFill
        with tempfile.TemporaryDirectory() as tmp:
            db=sqlite3.connect(":memory:")
            self.addCleanup(db.close)
            g=GapFill(db,tmp)
            db.execute("INSERT INTO reference_sessions VALUES(?,?,?,?,?)",
                       ("COHR","2026-12-08","2026-12-07",1,2))
            self.assertEqual(g.stock_tick_days("COHR",clock("2026-12-08",12)),
                             {"2026-12-07","2026-12-08"})

    def test_new_smart_start(self):
        from referencefill import smart_start
        self.assertEqual(smart_start("2026-12-04"),clock("2026-12-04",4))
        self.assertEqual(smart_start("2026-12-07"),clock("2026-12-06",21))
