import sqlite3
import unittest
from datetime import datetime, timezone
from types import SimpleNamespace
from engine import Flow
from gapfill import GapFill, merge_snapshot, missing_minutes

class GapFillTest(unittest.TestCase):
    def test_store_merge_and_precedence(self):
        t=int(datetime(2026,12,4,14,30,tzinfo=timezone.utc).timestamp())
        f=Flow()
        f.add(t,100,20,"buy")
        f.add(t+180,103,30,"sell")
        db=sqlite3.connect(":memory:")
        g=GapFill(db)
        self.assertEqual(missing_minutes(f,{},t+240),{t+60,t+120})
        bars=[SimpleNamespace(date=datetime.fromtimestamp(t+i*60,timezone.utc),open=101,high=102,low=100,close=101.5,volume=100) for i in range(4)]
        self.assertEqual(g.store("TEST",f,bars,t+240),2)
        self.assertEqual(g.store("TEST",f,bars,t+240),0)
        out=merge_snapshot(f,g.rows("TEST",f.day),1,t+240)
        self.assertEqual(out["backfilled_minutes"],2)
        self.assertEqual(out["missing_minutes"],0)
        self.assertEqual(out["bars"][1]["source"],"historical")
        self.assertIsNone(out["bars"][1]["delta"])
        self.assertEqual(out["bars"][1]["footprint"],[])
        self.assertEqual(sum(r["volume"] for r in out["profile"]),50)
        five=merge_snapshot(f,g.rows("TEST",f.day),5,t+240)
        self.assertEqual(five["bars"][0]["volume"],250)
        self.assertEqual(five["bars"][0]["delta"],-10)
        self.assertEqual(five["bars"][0]["source"],"mixed")
        f.add(t+60,101,40,"buy")
        self.assertEqual(merge_snapshot(f,g.rows("TEST",f.day),1,t+240)["backfilled_minutes"],1)
        db.close()

    def test_new_ticker_from_regular_open(self):
        from tickbackfill import TickBackfill, merge_tick_data
        t=int(datetime(2026,12,4,14,30,tzinfo=timezone.utc).timestamp())
        f=Flow()
        f.add(t+180,100,20,"buy")
        db=sqlite3.connect(":memory:")
        g=GapFill(db)
        self.assertEqual(missing_minutes(f,{},t+240),{t,t+60,t+120})
        bars=[SimpleNamespace(date=datetime.fromtimestamp(t+i*60,timezone.utc),
              open=99,high=101,low=98,close=100,volume=50) for i in range(3)]
        self.assertEqual(g.store("NEW",f,bars,t+240),3)
        out=merge_snapshot(f,g.rows("NEW",f.day),1,t+240)
        self.assertEqual(out["bars"][0]["time"],t)
        self.assertEqual(out["backfilled_minutes"],3)
        self.assertEqual(out["missing_minutes"],0)
        self.assertEqual(TickBackfill(db).candidates(f,g.rows("NEW",f.day),t+600),{t,t+60,t+120})
        self.assertFalse(missing_minutes(f,{},t+86400))
        db.close()

if __name__=="__main__":
    unittest.main()
