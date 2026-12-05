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

    def test_two_session_recovery_preserves_live_and_ohlcv(self):
        db=sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        ff=FuturesFill(db);w=TickBackfill(db)
        key="FUT:MES:1"
        t=int(datetime(2026,12,3,1,0,tzinfo=timezone.utc).timestamp())
        u=t+86400
        db.executemany("INSERT INTO future_bars VALUES(?,?,?,?,?,?,?)",
            [(key,t,7410,7411,7410,7411,50),
             (key,u,7300,7301,7300,7301,60),
             (key,u+60,7290,7291,7290,7291,80)])
        f=Flow(25,20,day_fn=trade_day)
        f.add(u+60,7290,10,"buy")
        inputs=ff.tick_inputs_all(key,f)
        self.assertEqual([base.day for base,_ in inputs],["2026-12-04","2026-12-03"])
        self.assertEqual(set(inputs[0][1]),{u})
        self.assertEqual(set(inputs[1][1]),{t})
        # A completed historical window is persisted using its original trading day.
        import json
        for ts,price,qty,side in ((t,7410,25,"buy"),(u,7300,30,"sell"),(u+60,7290,99,"sell")):
            hist=Flow(25,20,day_fn=trade_day);hist.add(ts,price,qty,side)
            snap=hist.snapshot(1)
            payload=dict(bar=snap["bars"][0],trades=1,volumes=snap["volumes"],bubbles=snap["bubbles"],profile=snap["profile"])
            db.execute("INSERT INTO gap_tick_minutes VALUES(?,?,?,?,?,?)",(key,hist.day,ts,25,20,json.dumps(payload)))
        result=ff.snapshot(key,f,1,w)
        self.assertEqual(result["tick_profile_days"],["2026-12-03","2026-12-04"])
        self.assertEqual(result["tick_backfilled_minutes"],2)
        self.assertEqual(result["tick_pending_minutes"],0)
        self.assertEqual(result["volumes"],dict(buy=35.,sell=30.,unknown=0.))
        self.assertEqual(sum(r["volume"] for r in result["profile"]),65)
        self.assertEqual([b["volume"] for b in result["bars"]],[50,60,10])
        self.assertEqual([b["delta"] for b in result["bars"]],[25,-30,10])
        self.assertEqual(result["trades"],3)
        self.assertEqual(f.trades,1)
        again=ff.snapshot(key,f,1,w)
        self.assertEqual(again["profile"],result["profile"])
        self.assertEqual(len(w.cache),2)
        self.assertEqual(result["tick_coverage_by_day"][0]["pending_minutes"],0)

    def test_futures_job_prefers_recent_window(self):
        db=sqlite3.connect(":memory:");self.addCleanup(db.close)
        w=TickBackfill(db)
        t=int(datetime(2026,12,4,1,0,tzinfo=timezone.utc).timestamp())
        f=Flow(25,20,day="2026-12-04",day_fn=trade_day)
        rows={t:{"volume":1},t+300:{"volume":1}}
        self.assertEqual(w.next_job("FUT:MES:1",f,rows,futures=True,newest_first=True)[2:4],(t+300,"BID_ASK"))
        self.assertEqual(w.next_job("FUT:MES:1",f,rows,futures=True)[2:4],(t,"BID_ASK"))
