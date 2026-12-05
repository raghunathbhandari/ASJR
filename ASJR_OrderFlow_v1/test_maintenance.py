import unittest
from datetime import datetime
from zoneinfo import ZoneInfo
from maintenance import schedule
ET=ZoneInfo("America/New_York")
class MaintenanceTest(unittest.TestCase):
    def test_daily(self):
        for hour,minute,expected in [(0,14,False),(0,15,True),(1,44,True),(1,45,False)]:
            self.assertEqual(schedule(datetime(2026,12,7,hour,minute,tzinfo=ET).timestamp())["active"],expected)
    def test_saturday(self):
        self.assertTrue(schedule(datetime(2026,12,5,1,59,tzinfo=ET).timestamp())["active"])
        self.assertFalse(schedule(datetime(2026,12,5,2,0,tzinfo=ET).timestamp())["active"])
    def test_dst_mismatch(self):
        self.assertIn("04:15 GMT",schedule(datetime(2026,3,10,0,15,tzinfo=ET).timestamp())["start"])
