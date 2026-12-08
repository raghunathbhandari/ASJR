import sqlite3
import unittest
from datetime import datetime,timezone
from .engine import Flow
from .chart_analytics import series,equity_session,opening_range
from .futuresfeed import trade_day
from .referencefill import ReferenceFill

class ChartAnalyticsTests(unittest.TestCase):
    def test_actual_price_moments_and_session_crossing(self):
        t=int(datetime(2026,12,7,22,59,tzinfo=timezone.utc).timestamp())
        f=Flow(25,20,day_fn=trade_day)
        # A 4H bucket crossing CME session boundary: current Flow retains new day.
        f.add(t+60,100.13,1,"buy");f.add(t+61,100.33,1,"sell")
        self.assertAlmostEqual(series(f,{},240,trade_day)[-1]["vwap"],100.23)
        self.assertAlmostEqual(series(f,{},240,trade_day)[-1]["sigma"],.10)
        self.assertFalse(series(f,{},240,trade_day)[-1]["estimated"])
        d={"bar":{"footprint":[{"cents":9900,"buy":2,"sell":0,"unknown":0}]}}
        p=series(f,{t+120:d,t+60:d},1,trade_day)
        self.assertEqual(len(p),2)
        self.assertTrue(p[-1]["estimated"])
        self.assertAlmostEqual(p[-1]["vwap"],99.615)
    def test_smart_boundary(self):
        t=int(datetime(2026,12,8,2,0,tzinfo=timezone.utc).timestamp())
        self.assertEqual(equity_session(t-60),"2026-12-07")
        self.assertEqual(equity_session(t),"2026-12-08")
    def test_opening_range_requires_full_checkpoint_and_all_minutes(self):
        db=sqlite3.connect(":memory:");self.addCleanup(db.close);ReferenceFill(db)
        day="2026-12-08";t=int(datetime(2026,12,8,14,30,tzinfo=timezone.utc).timestamp())
        rows=[("COHR",day,t+i*60,100,101+i,99-i,100,10,100) for i in range(15)]
        db.executemany("INSERT INTO reference_bars VALUES(?,?,?,?,?,?,?,?,?)",rows)
        self.assertIsNone(opening_range(db,"COHR",day,t,t+3600,t+1000))
        db.execute("INSERT INTO reference_windows VALUES(?,?,?,?,?,?)",("COHR",day,"rth",t,t+900,15))
        self.assertIsNone(opening_range(db,"COHR",day,t,t+3600,t+899))
        self.assertEqual(opening_range(db,"COHR",day,t,t+3600,t+900),{"orh":115,"orl":85})
        db.execute("DELETE FROM reference_bars WHERE ts=?",(t+60,))
        self.assertIsNone(opening_range(db,"COHR",day,t,t+3600,t+900))

if __name__=="__main__":unittest.main()
