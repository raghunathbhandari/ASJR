import tempfile
import unittest
from pathlib import Path
from collector import Collector,read_watchlist

class WatchlistTest(unittest.TestCase):
    def test_add_select_persist_and_validate(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"TodayWatchlist.csv"
            p.write_text("ticker\nCOHR\n")
            c=Collector(p,Path(d)/"live",demo=True)
            self.assertEqual(c.add_ticker(" coin "),["COHR","COIN"])
            self.assertEqual(c.selected,"COIN")
            self.assertEqual(c.desired()[0],"COIN")
            self.assertEqual(c.add_ticker("COIN"),["COHR","COIN"])
            self.assertEqual(read_watchlist(p),["COHR","COIN"])
            for s in ("AAPL","AMD","NVDA"):
                c.add_ticker(s)
            with self.assertRaises(ValueError):
                c.add_ticker("MSFT")
            with self.assertRaises(ValueError):
                c.add_ticker("COHR,AMD")
            self.assertEqual(len(read_watchlist(p)),5)
            c.close()
            c=Collector(p,Path(d)/"live",demo=True)
            self.assertIn("COIN",c.watchlist)
            c.close()
