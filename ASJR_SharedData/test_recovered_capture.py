"""Offline recovered capture fixtures; no broker connection or live orders."""
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from .health import COVERAGE_HOLD, atomic_json
from .recovered_capture import recovered,archive,NOTICE

class CaptureTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        (self.root/"enable_mckv2_paper_execution").touch()
        atomic_json(self.root/"shared_live_writer_unclean",dict(run_id=7))
        self.hold=dict(format=1,events=[dict(detected=1000.5,reason="socket_interrupted",
            affected=[dict(storage_key=k,last_accepted_quote=1000,last_accepted_trade=998)
                      for k in ("COHR","FUT:MES:1")])])
        atomic_json(self.root/COVERAGE_HOLD,self.hold)
        with sqlite3.connect(self.root/"ticks.sqlite") as db:
            db.execute("CREATE TABLE ticks(run_id INTEGER,symbol TEXT,kind TEXT,ts INTEGER,received REAL)")
            db.executemany("INSERT INTO ticks VALUES(?,?,?,?,?)",[(7,k,kind,t,t+.1)
                for k in ("COHR","FUT:MES:1") for kind in ("trade","quote") for t in (1038,1290)])
    def test_archive_does_not_certify_or_edit_ticks(self):
        proof=recovered(self.root,now=1300)
        self.assertEqual(len(proof["recovery"]),4)
        self.assertEqual(proof["historical_coverage"],"unverified")
        name=archive(self.root,proof)
        self.assertFalse((self.root/COVERAGE_HOLD).exists())
        self.assertEqual(json.loads((self.root/name).read_text())["hold"],self.hold)
        self.assertEqual(json.loads((self.root/NOTICE).read_text())["historical_coverage"],"unverified")
        with sqlite3.connect(self.root/"ticks.sqlite") as db:
            self.assertEqual(db.execute("SELECT count(*) FROM ticks").fetchone()[0],8)
    def test_changed_or_hard_hold_remains(self):
        proof=recovered(self.root,now=1300)
        self.hold["events"][0]["reason"]="collector_exception"
        atomic_json(self.root/COVERAGE_HOLD,self.hold)
        with self.assertRaises(ValueError):archive(self.root,proof)
        with self.assertRaises(ValueError):recovered(self.root,now=1300)
        self.assertTrue((self.root/COVERAGE_HOLD).exists())
    def test_old_run_or_missing_trade_rejected(self):
        with sqlite3.connect(self.root/"ticks.sqlite") as db:
            db.execute("UPDATE ticks SET run_id=6 WHERE symbol='COHR' AND kind='trade'")
        with self.assertRaises(ValueError):recovered(self.root,now=1300)
        self.assertTrue((self.root/COVERAGE_HOLD).exists())
    def test_stale_or_nonpaper_rejected(self):
        with self.assertRaises(ValueError):recovered(self.root,now=1400)
        (self.root/"enable_mckv2_paper_execution").unlink()
        with self.assertRaises(ValueError):recovered(self.root,now=1300)
