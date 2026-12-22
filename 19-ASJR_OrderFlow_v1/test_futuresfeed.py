import unittest
from types import SimpleNamespace as NS
from datetime import datetime,timezone
from futuresfeed import pick_contract,trade_day,bounds,ranges
class FutureTest(unittest.TestCase):
    def test_contract(self):
        def c(exp,id):return NS(realExpirationDate=exp,contract=NS(secType="FUT",symbol="MES",currency="USD",exchange="CME",conId=id,lastTradeDateOrContractMonth=exp))
        self.assertEqual(pick_contract([c("20261218",1),c("20270319",2)],"MES","20261204").conId,1)
        self.assertEqual(pick_contract([c("20261218",1),c("20270319",2)],"MES","20261218").conId,2)
    def test_trading_day(self):
        t=int(datetime(2026,12,4,23,0,tzinfo=timezone.utc).timestamp())
        self.assertEqual(trade_day(t),"2026-12-05")
        a,b=bounds("2026-12-05")
        self.assertEqual(a,t)
        self.assertEqual(b-a,86400)

    def test_fixed_levels_and_completed_rth(self):
        import sqlite3
        from futuresfeed import FuturesFill,rth_bounds
        db=sqlite3.connect(":memory:")
        ff=FuturesFill(db)
        key="FUT:MES:1"
        prev,day="2026-12-03","2026-12-04"
        a,b=bounds(prev)
        ff.schedules[key]=(0,[(prev,a,b-3600)])
        db.execute("INSERT INTO future_windows VALUES(?,?,?)",(key,a,b-3600))
        db.execute("INSERT INTO future_bars VALUES(?,?,?,?,?,?,?)",(key,a,7300,7400,7315.5,7330,10))
        start,end=rth_bounds(day)
        db.executemany("INSERT INTO future_bars VALUES(?,?,?,?,?,?,?)",
            [(key,t,7300,7383.75 if t==start else 7310,7278.25 if t==end-60 else 7290,7300,10)
             for t in range(start,end,60)])
        r,_=ff.fixed_references(key,[prev,day],end)
        self.assertEqual(r,dict(pdh=7400,pdl=7315.5,rthh=7383.75,rthl=7278.25))
        db.execute("UPDATE future_bars SET low=7000 WHERE storage_key=?",(key,))
        ff.cache.clear()
        r2,_=ff.fixed_references(key,[prev,day],end+60)
        self.assertEqual(r,r2)
        ff2=FuturesFill(db)
        r3,_=ff2.fixed_references(key,[prev,day],end+120)
        self.assertEqual(r,r3)
        db.close()

    def test_incomplete_rth_is_not_latched(self):
        import sqlite3
        from futuresfeed import FuturesFill,rth_bounds
        db=sqlite3.connect(":memory:")
        ff=FuturesFill(db)
        day="2026-12-04";a,b=rth_bounds(day)
        db.execute("INSERT INTO future_bars VALUES(?,?,?,?,?,?,?)",("X",a,7300,7301,7299,7300,1))
        r,status=ff.fixed_references("X",[day],b)
        self.assertNotIn("rthl",r)
        self.assertIn("1/390",status)
        db.close()
