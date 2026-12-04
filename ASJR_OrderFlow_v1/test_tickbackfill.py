import sqlite3
import unittest
from datetime import datetime,timezone
from types import SimpleNamespace as NS
from engine import Flow
from gapfill import merge_snapshot
from tickbackfill import TickBackfill,merge_tick_data

class TickRecoveryTest(unittest.TestCase):
    def test_recovery_and_live_precedence(self):
        t=int(datetime(2026,12,4,15,30,tzinfo=timezone.utc).timestamp())
        f=Flow()
        f.add(t,100,20,"buy")
        f.add(t+240,103,30,"sell")
        recovered={t+60:dict(open=101,high=102,low=100,close=101,volume=100)}
        db=sqlite3.connect(":memory:")
        w=TickBackfill(db)
        self.assertEqual(w.schedule("X",f,recovered,t+600),[t])
        def dt(ts):return datetime.fromtimestamp(ts,timezone.utc)
        q=lambda ts:NS(time=dt(ts),priceBid=100,priceAsk=101,sizeBid=10,sizeAsk=10)
        tr=lambda ts,p,v:NS(time=dt(ts),price=p,size=v,exchange="X",specialConditions="")
        self.assertTrue(w.save_page(("X",f.day,t,"BID_ASK",t),[q(t+59),q(t+60),q(t+300)]))
        self.assertTrue(w.save_page(("X",f.day,t,"TRADES",t),[tr(t+61,101,600),tr(t+61,101,600),tr(t+62,100,50),tr(t+63,100.5,20),tr(t+300,100,1)]))
        w.build("X",f,[t])
        s=merge_tick_data(merge_snapshot(f,recovered,1,t+600),f,recovered,w.ready("X",f),1)
        self.assertEqual(s["tick_backfilled_minutes"],1)
        self.assertEqual(s["historical_trades"],4)
        self.assertEqual(s["volumes"],dict(buy=1220.,sell=80.,unknown=20.))
        self.assertEqual(s["bars"][1]["volume"],100)
        self.assertEqual(s["bars"][1]["delta"],1150)
        self.assertEqual(len(s["bubbles"]),2)
        self.assertEqual(sum(r["volume"] for r in s["profile"]),1320)
        self.assertEqual(f.trades,2)
        f.add(t+60,101,10,"buy")
        s=merge_tick_data(merge_snapshot(f,recovered,1,t+600),f,recovered,w.ready("X",f),1)
        self.assertEqual(s["historical_trades"],0)
        self.assertEqual(s["tick_backfilled_minutes"],0)
        self.assertEqual(s["volumes"]["buy"],30)
        self.assertFalse(w.candidates(f,recovered,t+86400))
        db.close()
