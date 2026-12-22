import unittest
from engine import Flow
from sessionprofiles import current_profile,previous_profile
class SessionProfilesTest(unittest.TestCase):
    def test_current_excludes_previous_and_double_count(self):
        f=Flow(25,500)
        f.bars={120:{},180:{}}
        f.footprint={120:{10000:dict(buy=9,sell=0,unknown=0)},180:{10025:dict(buy=2,sell=1,unknown=0)}}
        d=dict(profile=[dict(price=100.25,buy=4,sell=0,unknown=0)])
        p=current_profile("today",f,{120:d,180:d,240:d},lambda t:t>=180)
        self.assertEqual(sum(r["volume"] for r in p["rows"]),7)
        self.assertEqual(p["live_minutes"],1)
        self.assertEqual(p["recovered_minutes"],1)
    def test_previous_is_estimate_and_conserves_volume(self):
        p=previous_profile("2026-12-04",[dict(high=101,low=100,volume=100)],.25,"Previous CME session")
        self.assertAlmostEqual(sum(p["rows"]),100)
        self.assertEqual(p["method"],"minute OHLCV estimate")
        self.assertEqual(p["coverage"],"coverage unverified")
        self.assertIsNone(previous_profile(None,[],.25,"Previous CME session"))
