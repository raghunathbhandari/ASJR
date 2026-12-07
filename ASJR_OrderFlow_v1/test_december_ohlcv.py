import sqlite3
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from december_ohlcv import DecemberCandles, windows, floor_for, MARKER
from referencefill import clock

class DecemberPolicyTest(unittest.TestCase):
    def test_dates_and_types(self):
        sessions=[(d,clock(d,9,30),clock(d,16)) for d in ("2026-11-30","2026-12-01","2026-12-04","2026-12-07")]
        self.assertEqual({j[2] for j in windows("COHR",sessions)},{"2026-12-01","2026-12-04"})
        self.assertEqual({j[1] for j in windows("COHR",sessions)},{"rth","pre","post","overnight"})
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
