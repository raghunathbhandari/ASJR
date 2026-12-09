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
