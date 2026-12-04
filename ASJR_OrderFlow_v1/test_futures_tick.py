import sqlite3
import unittest
from datetime import datetime,timezone
from engine import Flow
from futuresfeed import FuturesFill,trade_day
from tickbackfill import TickBackfill,merge_tick_data

class FutureTickTest(unittest.TestCase):
    def test_candidates_and_merge_without_live(self):
        db=sqlite3.connect(":memory:")
        ff=FuturesFill(db)
        t=int(datetime(2026,12,4,1,0,tzinfo=timezone.utc).timestamp())
        key="FUT:MES:1"
        db.execute("INSERT INTO future_bars VALUES(?,?,?,?,?,?,?)",(key,t,7290,7291,7290,7291,50))
        f=Flow(25,20,day_fn=trade_day)
        base,rows=ff.tick_inputs(key,f)
        self.assertEqual(base.day,"2026-12-04")
        w=TickBackfill(db)
        self.assertEqual(w.schedule(key,base,rows,t+600,futures=True),[t])
        r=ff.snapshot(key,f,5,w)
        self.assertEqual(r["tick_pending_minutes"],1)
        self.assertEqual(r["bars"][0]["volume"],50)
        self.assertIsNone(r["bars"][0]["delta"])
        hist=Flow(25,20,day_fn=trade_day)
        hist.add(t,7290,25,"buy")
        snap=hist.snapshot(1)
        ready={t:dict(bar=snap["bars"][0],trades=1,volumes=snap["volumes"],bubbles=snap["bubbles"],profile=snap["profile"])}
        r=merge_tick_data(r,base,rows,ready,5,futures=True)
        self.assertEqual(r["tick_backfilled_minutes"],1)
        self.assertEqual(r["bars"][0]["volume"],50)
        self.assertEqual(r["bars"][0]["delta"],25)
        self.assertEqual(len(r["bubbles"]),1)
        db.close()
