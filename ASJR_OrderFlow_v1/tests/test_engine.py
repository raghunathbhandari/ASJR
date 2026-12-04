import sys
import unittest
from pathlib import Path
import tempfile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from engine import Flow,classify
from collector import read_watchlist

class EngineTest(unittest.TestCase):
    def test_sides(self):
        self.assertEqual(classify(101,100,101,0),"buy")
        self.assertEqual(classify(100,100,101,0),"sell")
        self.assertEqual(classify(100.5,100,101,0),"unknown")
        self.assertEqual(classify(101,100,101,3),"unknown")
        self.assertEqual(classify(101,101,101,0),"unknown")
    def test_conservation(self):
        f=Flow(big_size=500)
        t=1796385600
        for p,v,s in [(250,600,"buy"),(250.1,100,"sell"),(250.1,50,"unknown")]:
            f.add(t,p,v,s)
        d=f.snapshot()
        self.assertEqual(sum(r["volume"] for r in d["profile"]),750)
        self.assertEqual(sum(r["delta"] for r in d["profile"]),500)
        self.assertEqual(d["bars"][0]["volume"],750)
        self.assertEqual(len(d["bubbles"]),1)
        self.assertEqual(d["levels"]["poc"],250.)
        self.assertEqual(d["volumes"]["unknown"],50)
    def test_csv(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"w.csv"
            p.write_text("ticker\nCOHR\nCOIN\nCOHR\n")
            self.assertEqual(read_watchlist(p),["COHR","COIN"])
            p.write_text("ticker\nA\nB\nC\nD\nE\nF\n")
            with self.assertRaises(ValueError):read_watchlist(p)

if __name__=="__main__":unittest.main()
