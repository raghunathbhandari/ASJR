import sqlite3
import unittest
from datetime import datetime,timezone
from chartarchive import ChartArchive
from referencefill import ReferenceFill,clock
from futuresfeed import FuturesFill,bounds
from engine import Flow

class ChartArchiveTest(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.r=ReferenceFill(self.db)
        self.f=FuturesFill(self.db)

    def test_stock_archive_aggregation_no_overlap_or_profile_changes(self):
        a=clock("2026-12-01",9,30)
        b=clock("2026-12-04",9,30)
        old=clock("2026-11-30",9,30)
        rows=[("COHR","2026-11-30",old,1,2,1,2,5,1),
              ("COHR","2026-12-01",a,10,12,9,11,15,10),
              ("COHR","2026-12-01",a+60,11,14,10,13,20,11),
              ("COHR","2026-12-04",b,20,22,19,21,50,20)]
        self.db.executemany("INSERT INTO reference_bars VALUES(?,?,?,?,?,?,?,?,?)",rows)
        live=dict(time=b,open=20,high=22,low=19,close=21,volume=50,delta=7,footprint=[{"cents":2000}],source="captured")
        s=dict(bars=[live],profile=[{"price":20}],reference_levels={"pdh":22},tick_pending_minutes=3,reference_status="test")
        ChartArchive(self.db).add(s,"COHR",15,"2026-12-01",stock=True)
        self.assertEqual([x["time"] for x in s["bars"]],[a,b])
        oldbar=s["bars"][0]
        self.assertEqual([oldbar[k] for k in ("open","high","low","close","volume")],[10,14,9,13,35])
        self.assertIsNone(oldbar["delta"])
        self.assertEqual(oldbar["footprint"],[])
        self.assertTrue(oldbar["archive_only"])
        self.assertIs(s["bars"][1],live)
        self.assertEqual(s["profile"],[{"price":20}])
        self.assertEqual(s["reference_levels"],{"pdh":22})
        self.assertEqual(s["tick_pending_minutes"],3)

    def test_future_snapshot_archive_keeps_swing_and_contract_scope(self):
        key="FUT:MES:1"
        a=bounds("2026-12-01")[0]
        b=bounds("2026-12-04")[0]
        c=bounds("2026-12-07")[0]
        self.db.executemany("INSERT INTO future_bars VALUES(?,?,?,?,?,?,?)",[
            (key,a,100,101,99,100,500),
            (key,b,200,201,199,200,10),
            (key,c,202,203,201,202,20),
            ("FUT:MES:2",a,900,901,899,900,10)])
        flow=Flow(25,20,day="2026-12-07")
        before=self.f.snapshot(key,flow,15)
        after=self.f.snapshot(key,flow,15,tick_start="2026-12-07")
        self.assertEqual([x["time"] for x in after["bars"]],[a,b,c])
        self.assertEqual(before["swing_profile"],after["swing_profile"])
        self.assertEqual(before["reference_levels"],after["reference_levels"])
        self.assertEqual(after["archive_chart_bars"],1)
        self.assertEqual(after["bars"][0]["volume"],500)
        self.assertEqual(after["bars"][0]["footprint"],[])
        self.assertIsNone(after["bars"][0]["delta"])
