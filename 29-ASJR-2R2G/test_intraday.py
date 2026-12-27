import unittest
from datetime import datetime,timedelta,timezone
from backtest import Bar, Config
from backtest_intraday import simulate

class IntradayTest(unittest.TestCase):
    def bars(self):
        # Signals on first day, open trade is closed before next session.
        start=datetime(2026,10,1,13,30,tzinfo=timezone.utc)
        warm=[Bar((start+timedelta(minutes=5*i)).isoformat(),10,11,9,10,1,12,12,12) for i in range(50)]
        prices=[(10,10.2,8.8,9),(9,9.2,7.8,8),(8,9.2,7.9,9),(9,10.2,8.9,10),
                (10,13.2,9.8,13),(13.5,14,13,13.8)]
        new=[Bar((start+timedelta(minutes=5*(50+i))).isoformat(),*p,1,12,12,12) for i,p in enumerate(prices)]
        new+=[Bar((start+timedelta(minutes=5*56)).isoformat(),13.8,14,13,13.7,1,12,12,12)]
        return warm+new

    def test_eod_no_overnight(self):
        bars=self.bars()
        next_day=Bar("2026-10-02T13:30:00+00:00",12,14,10,11,1,12,12,12)
        trades,counts=simulate(bars+[next_day],Config(cost_per_side=0))
        self.assertEqual(counts["signals"],1)
        self.assertEqual(len(trades),1)
        t=trades[0]
        self.assertEqual(t["reason"],"EOD")
        self.assertEqual(t["entry_date"][:10],t["exit_date"][:10])
        self.assertEqual(t["exit"],13.7)
    def test_after_time(self):
        trades,counts=simulate(self.bars(),Config(),after_uk=23*60)
        self.assertEqual(trades,[])
        self.assertEqual(counts["signals"],0)
    def test_no_pattern_across_session(self):
        bars=self.bars()
        # Make the last two of the four pattern candles belong to another date.
        for b in bars[52:]:
            b.date=b.date.replace("2026-10-01","2026-10-02")
        self.assertEqual(simulate(bars,Config())[0],[])

if __name__=="__main__":
    unittest.main()
