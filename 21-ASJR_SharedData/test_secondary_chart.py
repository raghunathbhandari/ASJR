import unittest
from .secondary_chart import aggregate, estimate_vwap,profile, SecondaryCharts
from .sessionlevels import clock

def b(t,c=100,v=10):
    return dict(time=t,open=100,high=max(101,c),low=99,close=c,volume=v)

class SecondaryChartTests(unittest.TestCase):
    def test_aggregation(self):
        a=clock("2026-12-07",9,30);rows=[b(a),b(a+60,102,20)]
        result=aggregate(rows,5)
        self.assertEqual(len(result),1)
        self.assertEqual(result[0]["volume"],30)
        self.assertEqual(result[0]["close"],102)
        self.assertEqual(result[0]["footprint"],[])
        self.assertIsNone(result[0]["delta"])
        self.assertEqual(len(aggregate(rows,1)),2)
    def test_daily_weekly(self):
        rows=[b(clock("2026-12-04",15)),b(clock("2026-12-07",9,30)),b(clock("2026-12-08",9,30))]
        self.assertEqual(len(aggregate(rows,1440)),3)
        self.assertEqual(len(aggregate(rows,10080)),2)
        self.assertEqual(aggregate(rows,10080)[-1]["period_day"],"2026-12-08")
    def test_no_overnight(self):
        self.assertEqual(aggregate([b(clock("2026-12-07",2))],1),[])
    def test_vwap_and_profile(self):
        t=clock("2026-12-07",9,30)
        rows=[b(t),b(t+60)]
        self.assertEqual(len(estimate_vwap(rows,5)),1)
        self.assertEqual(estimate_vwap(rows,1440),[])
        self.assertTrue(profile(rows,True)["rows"])
        self.assertNotIn("delta",profile(rows,True)["rows"][0])
