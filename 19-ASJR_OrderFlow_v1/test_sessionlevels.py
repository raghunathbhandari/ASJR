import unittest
from sessionlevels import clock, nominal, trading_day, make_sets, stock_start
class LevelsTest(unittest.TestCase):
    def test_rollover(self):
        self.assertEqual(trading_day(clock("2026-12-08",18),True),"2026-12-09")
        self.assertEqual(trading_day(clock("2026-12-08",20),False),"2026-12-09")
        self.assertEqual(trading_day(clock("2026-12-06",18),False),"2026-12-07")
        self.assertEqual(trading_day(clock("2026-12-05",12),True),"2026-12-04")
    def test_daily_levels(self):
        prev,day="2026-12-08","2026-12-09"
        rows={clock(prev,9,30):(110,90,20),stock_start(day):(103,99,10),clock(day,9,30):(105,101,5)}
        calendar={d:(clock(d,9,30),clock(d,16)) for d in (prev,day)}
        r=make_sets(rows,[prev,day],day,clock(day,9,31),False,calendar)
        self.assertEqual(r[day]["levels"]["pdh"],110)
        self.assertEqual(r[day]["levels"]["ovh"],103)
        self.assertEqual(r[day]["levels"]["orh"],105)
        self.assertIn("orh",r[day]["provisional"])
        self.assertNotIn("pdh",r[prev]["levels"])
        self.assertTrue(r[prev]["historical"])
        self.assertIn("d0_poc_est",r[day]["levels"])
        early=make_sets(rows,[day],day,clock(day,8),False,calendar)[day]
        self.assertNotIn("orh",early["levels"])
        self.assertEqual(early["levels"]["ovh"],103)
    def test_no_missing_prior_substitution(self):
        rows={clock("2026-12-07",10):(110,90,20)}
        r=make_sets(rows,["2026-12-09"],"2026-12-09",clock("2026-12-09",8),True)
        self.assertNotIn("pdh",r["2026-12-09"]["levels"])

class WeeklyTest(unittest.TestCase):
    def test_weekly_scope_and_missing_prior(self):
        from sessionlevels import weekly_sets,week_key
        now=clock("2026-12-09",10)
        rows={clock("2026-12-04",10):(110,90,20),clock("2026-12-07",10):(105,95,5),clock("2026-12-09",9,30):(108,98,3),clock("2026-12-10",10):(999,1,10)}
        r=weekly_sets(rows,["2026-12-04","2026-12-07","2026-12-09"],"2026-12-09",now,False)
        self.assertEqual(week_key("2026-12-09"),"2026-12-07")
        self.assertEqual(r["2026-12-07"]["current"]["levels"]["high"],108)
        self.assertEqual(r["2026-12-07"]["previous"]["levels"]["low"],90)
        self.assertTrue(r["2026-12-07"]["current"]["provisional"])
        self.assertEqual(r["2026-11-30"]["previous"]["levels"],{})
    def test_period_aggregation(self):
        from sessionlevels import period_candles
        r={clock("2026-12-06",18):(100,105,99,104,2),clock("2026-12-07",10):(104,108,103,106,3),clock("2026-12-07",18):(106,110,105,109,4)}
        d=period_candles(r,"2026-12-08",True)
        self.assertEqual([b["period_key"] for b in d],["2026-12-07","2026-12-08"])
        self.assertEqual(d[0]["volume"],5)
        w=period_candles(r,"2026-12-08",True,True)
        self.assertEqual((w[0]["open"],w[0]["high"],w[0]["low"],w[0]["close"],w[0]["volume"]),(100,110,99,109,9))
        self.assertEqual(w[0]["footprint"],[])

    def test_invalid_ohlcv_and_closed_window(self):
        from sessionlevels import period_candles,valid_ohlcv
        t=clock("2026-12-07",10)
        rows=valid_ohlcv([(t,100,105,99,104,2),(t+60,None,105,99,104,2),(t+120,100,105,99,104,2)])
        self.assertEqual(len(rows),2)
        r=period_candles(rows,"2026-12-07",True,windows={"2026-12-07":[(t,t+60)]})
        self.assertEqual(r[0]["minute_count"],1)
