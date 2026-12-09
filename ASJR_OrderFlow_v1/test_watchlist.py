import tempfile
import unittest
from pathlib import Path
from collector import Collector,read_watchlist

class WatchlistTest(unittest.TestCase):
    def test_add_preserves_selection_persists_and_validates(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"TodayWatchlist.csv"
            p.write_text("ticker\nCOHR\n")
            c=Collector(p,Path(d)/"live",demo=True)
            self.assertEqual(c.add_ticker(" coin "),["COHR","COIN"])
            self.assertEqual(c.selected,"COHR")
            self.assertEqual(c.desired()[0],"COHR")
            c.select("COIN")
            self.assertEqual(c.selected,"COIN")
            self.assertEqual(c.desired()[0],"COIN")
            self.assertEqual(c.add_ticker("COIN"),["COHR","COIN"])
            self.assertEqual(read_watchlist(p),["COHR","COIN"])
            for s in ("AAPL","AMD","NVDA"):
                c.add_ticker(s)
                self.assertEqual(c.selected,"COIN")
            with self.assertRaises(ValueError):
                c.add_ticker("MSFT")
            with self.assertRaises(ValueError):
                c.add_ticker("COHR,AMD")
            self.assertEqual(len(read_watchlist(p)),5)
            c.close()
            c=Collector(p,Path(d)/"live",demo=True)
            self.assertIn("COIN",c.watchlist)
            c.close()

    def test_disable_persists_and_does_not_subscribe(self):
        import time
        from collector import read_watchlist_settings
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"TodayWatchlist.csv"
            p.write_text("ticker\nCOHR\nCOIN\n")
            c=Collector(p,Path(d)/"live",demo=True)
            c.trade("COHR",int(time.time()),100,600)
            c.set_enabled("COHR",False)
            self.assertEqual(c.desired(),["COIN"])
            c.select("COHR")
            self.assertEqual(c.desired(),["COIN"])
            self.assertEqual(c.snapshot("COHR",5)["status"],"DISABLED")
            self.assertEqual(c.snapshot("COHR",5)["trades"],1)
            c.set_enabled("COIN",False)
            self.assertEqual(c.desired(),[])
            c.close()
            c=Collector(p,Path(d)/"live",demo=True)
            self.assertEqual(c.desired(),[])
            self.assertEqual(read_watchlist_settings(p),{"COHR":False,"COIN":False})
            c.set_enabled("COHR",True)
            self.assertEqual(c.desired(),["COHR"])
            c.close()

    def test_future_flag_existing_symbol(self):
        from collector import read_watchlist_settings
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"TodayWatchlist.csv"
            p.write_text("ticker\nCOHR\nMES\n")
            c=Collector(p,Path(d)/"live",demo=True)
            c.add_ticker("MES",True)
            self.assertTrue(c.futures["MES"])
            self.assertEqual(c.flow("MES").bin_cents,25)
            c.set_enabled("MES",False)
            self.assertEqual(read_watchlist_settings(p,True)[1],{"COHR":False,"MES":True})
            c.close()
