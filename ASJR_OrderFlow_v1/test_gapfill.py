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


    def test_two_day_stock_profiles_and_overnight_route(self):
        import json
        from referencefill import clock,overnight_bounds
        from gapfill import overnight_day
        db=sqlite3.connect(":memory:");self.addCleanup(db.close)
        g=GapFill(db)
        prev,day="2026-12-03","2026-12-04"
        a,b=clock(prev,9,30),clock(prev,16)
        t=clock(day,9,30);on,_=overnight_bounds(day)
        db.execute("INSERT INTO reference_sessions VALUES(?,?,?,?,?)",("X",day,prev,a,b))
        db.executemany("INSERT INTO reference_bars VALUES(?,?,?,?,?,?,?,?,?)",[
            ("X",prev,a,100,101,99,100,50,100),
            ("X",day,on,102,103,101,102,60,102),
            ("X",day,t,103,104,102,103,70,103),
            ("X",day,t+60,104,105,103,104,80,104)])
        f=Flow();f.add(t+60,104,10,"buy")
        now=clock(day,12)
        inputs=g.stock_tick_inputs("X",f,now)
        self.assertEqual({(key,base.day) for key,base,_ in inputs},{("X",prev),("X",day),("OVERNIGHT:X",day)})
        for key,base,rows in inputs:
            self.assertNotIn(t+60,rows)
            for ts in rows:
                hist=Flow(day_fn=base.day_fn);hist.add(ts,rows[ts]["close"],20,"sell")
                snap=hist.snapshot(1)
                payload=dict(bar=snap["bars"][0],trades=1,volumes=snap["volumes"],bubbles=snap["bubbles"],profile=snap["profile"])
                db.execute("INSERT INTO gap_tick_minutes VALUES(?,?,?,?,?,?)",(key,base.day,ts,10,500,json.dumps(payload)))
        s=g.snapshot("X",f,1,now)
        self.assertEqual(s["tick_profile_days"],[prev,day])
        self.assertEqual(s["tick_backfilled_minutes"],3)
        self.assertEqual(s["tick_pending_minutes"],0)
        self.assertEqual(s["volumes"],dict(buy=10.,sell=60.,unknown=0.))
        self.assertEqual([b["volume"] for b in s["bars"]],[50,60,70,10])
        self.assertEqual([b["delta"] for b in s["bars"]],[-20,-20,-20,10])
        self.assertEqual(f.trades,1)

if __name__=="__main__":
    unittest.main()

class HigherTimeframeTest(unittest.TestCase):
    def test_aggregate_existing_minutes(self):
        from engine import Flow
        from gapfill import merge_snapshot
        f=Flow()
        t=1796390400  # UTC-aligned 4-hour bucket.
        f.add(t,100,10,"buy")
        f.add(t+60,102,20,"sell")
        f.add(t+3600,103,5,"buy")
        for minutes,expected in [(60,2),(240,1)]:
            out=merge_snapshot(f,{},minutes,full=True)
            self.assertEqual(len(out["bars"]),expected)
            self.assertEqual(sum(b["volume"] for b in out["bars"]),35)
            self.assertEqual(sum(b["delta"] for b in out["bars"]),-5)
            self.assertEqual(out["bars"][0]["open"],100)
            self.assertEqual(out["bars"][-1]["close"],103)
            self.assertEqual(sum(r["volume"] for r in out["profile"]),35)

class HistoryPriorityTest(unittest.TestCase):
    def test_mes_first_without_dropping_others(self):
        from gapfill import history_priority
        self.assertEqual([s for s,_ in history_priority({"COHR":1,"MNQ":2,"MES":3})],
                         ["MES","COHR","MNQ"])
        self.assertEqual(history_priority({"MNQ":2}),[("MNQ",2)])
