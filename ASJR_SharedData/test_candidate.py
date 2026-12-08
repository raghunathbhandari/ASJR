"""Offline candidate identity and database tests, no broker access."""
import importlib
import tempfile
import unittest
from pathlib import Path
from .collector import Collector
from .engine import Flow
from .gapfill import GapFill
from .futuresfeed import FuturesFill
from . import resource_guard

class CandidateTests(unittest.TestCase):
    def test_internal_dependencies(self):
        self.assertEqual(Collector.__module__,"ASJR_SharedData.collector")
        self.assertEqual(Flow.__module__,"ASJR_SharedData.engine")
        self.assertEqual(GapFill.__module__,"ASJR_SharedData.gapfill")
        self.assertEqual(FuturesFill.__module__,"ASJR_SharedData.futuresfeed")
        self.assertEqual(resource_guard.GUARD.__class__.__module__,"ASJR_SharedData.resource_guard")

    def test_single_candidate_db(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);watch=root/"watch.csv";watch.write_text("ticker,enabled,futures\nCOHR,1,0\n")
            owner=Collector(watch,root/"runtime",demo=True)
            try:
                self.assertIsInstance(owner.flow("COHR"),Flow)
                self.assertIs(owner.flow("COHR"),owner.flow("COHR"))
                self.assertIs(owner.future_fill.db,owner.db)
                self.assertEqual(owner.db.execute("PRAGMA journal_mode").fetchone()[0],"wal")
                self.assertEqual(len(list((root/"runtime").glob("*.sqlite"))),1)
            finally:owner.close()

    def test_candidate_live_fixture_without_connecting(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);watch=root/"watch.csv";watch.write_text("ticker,enabled,futures\nCOHR,1,0\n")
            owner=Collector(watch,root/"runtime",demo=False)
            try:
                self.assertIsInstance(owner.gapfill,GapFill)
                self.assertIs(owner.gapfill.db,owner.db)
                self.assertIs(owner.gapfill.tickfill.db,owner.db)
                self.assertIs(owner.future_fill.db,owner.db)
                self.assertFalse(owner.active)
            finally:owner.close()

if __name__=="__main__":unittest.main()
