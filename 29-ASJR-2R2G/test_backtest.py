import unittest
import tempfile
from pathlib import Path
from backtest import Bar, Config, fill_exit, load_daily, backtest, summarize

class TestBacktest(unittest.TestCase):
    def test_aggregate(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)/"data.csv"
            rows = ["Datetime,Open,High,Low,Close,Volume"]
            from datetime import date,timedelta
            day=date(2020,1,1)
            for i in range(75):
                d=day+timedelta(days=i)
                if d.weekday()<5:
                    rows += [f"{d} 13:30:00+00:00,10,12,9,11,100",
                             f"{d} 16:00:00+00:00,11,13,10,12,200"]
            p.write_text("\n".join(rows)+"\n")
            bars,meta=load_daily(p)
            self.assertEqual((bars[0].o,bars[0].h,bars[0].l,bars[0].c,bars[0].v),(10,13,9,12,300))
            self.assertEqual(meta["source_rows"],2*meta["daily_bars"])
    def test_stop_first_and_gap(self):
        p={"side":1,"active_stop":9,"stop":9,"target":12}
        self.assertEqual(fill_exit(Bar("x",10,13,8,11,1),p),(9,"SL",True))
        self.assertEqual(fill_exit(Bar("x",8,10,7,9,1),p),(8,"SL",False))
        self.assertEqual(fill_exit(Bar("x",13,14,12,13,1),p),(12,"TP",False))
        p={"side":-1,"active_stop":11,"stop":12,"target":8}
        self.assertEqual(fill_exit(Bar("x",10,12,7,9,1),p),(11,"EMA trail",True))
    def test_pattern_confirmation_next_open_and_early_exit(self):
        # Hand-set EMA values to isolate the state machine and prove no same-close fills.
        bars=[Bar(f"warm{i}",10,11,9,10,1,12,12,12) for i in range(50)]
        bars += [
            Bar("1",10,10.2,8.8,9,1,12,12,12),
            Bar("2",9,9.2,7.8,8,1,12,12,12),
            Bar("3",8,9.2,7.9,9,1,12,12,12),
            Bar("4",9,10.2,8.9,10,1,12,12,12),
            Bar("5",10,13.2,9.8,13,1,12.5,12,12),
            Bar("6",13.5,14,13,13.8,1,13,12,12),
            Bar("7",13.8,14,12,12.5,1,11.9,12,12),
            Bar("8",12.2,12.5,11,11.5,1,11.8,12,12),
        ]
        t,counts,opened,_=backtest(bars,Config(trail=True,cost_per_side=0))
        self.assertEqual(counts["signals"],1)
        self.assertEqual((t[0]["signal_date"],t[0]["entry_date"],t[0]["entry"]),("5","6",13.5))
        self.assertEqual((t[0]["stop"],t[0]["exit"],t[0]["reason"]),(7.8,12,"EMA trail"))
        self.assertFalse(opened)
        self.assertEqual(summarize(t)["losses"],1)
    def test_expired_and_invalidated_setup(self):
        warm=[Bar(f"warm{i}",10,11,9,10,1,12,12,12) for i in range(50)]
        pattern=[Bar("1",10,10.2,8.8,9,1,12,12,12),Bar("2",9,9.2,7.8,8,1,12,12,12),
                 Bar("3",8,9.2,7.9,9,1,12,12,12),Bar("4",9,10.2,8.9,10,1,12,12,12)]
        final=Bar("x",10,13.2,9,13,1,12.5,12,12)
        idle=Bar("idle",10,11,9,10,1,12,12,12)
        self.assertEqual(backtest(warm+pattern+[idle]*6+[final],Config())[1]["signals"],0)
        broke=Bar("broke",10,11,7,10,1,12,12,12)
        self.assertEqual(backtest(warm+pattern+[broke,final],Config())[1]["signals"],0)

if __name__ == "__main__":
    unittest.main()
