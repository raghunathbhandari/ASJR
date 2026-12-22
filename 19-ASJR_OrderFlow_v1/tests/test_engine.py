import sys
import unittest
from pathlib import Path
import tempfile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from engine import Flow,classify
from collector import read_watchlist, Collector
import time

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
    def test_footprint_conservation_and_timeframes(self):
        f=Flow(bin_cents=10)
        t=1796385600
        for ts,p,v,s in [(t,250.01,100,"buy"),(t+60,250.09,70,"sell"),
                         (t+60,250.11,20,"unknown"),(t+300,250.11,15,"buy")]:
            f.add(ts,p,v,s)
        for tf in (1,5,15):
            d=f.snapshot(tf)
            self.assertEqual(d["bin_cents"],10)
            self.assertEqual(sum(sum(r["buy"]+r["sell"]+r["unknown"] for r in b["footprint"]) for b in d["bars"]),205)
            for b in d["bars"]:
                self.assertEqual(sum(r["buy"]-r["sell"] for r in b["footprint"]),b["delta"])
                self.assertEqual(sum(r["unknown"] for r in b["footprint"]),b["unknown"])
        f.add(t+86400,251,2,"buy")
        self.assertEqual(f.snapshot()["bars"][0]["footprint"],[dict(cents=25100,buy=2.,sell=0.,unknown=0.)])

    def test_restart_restore_and_no_current_run_double_count(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"watch.csv"
            p.write_text("ticker\nCOHR\n")
            now=int(time.time())
            c=Collector(p,Path(d)/"db")
            c.trade("COHR",now,250,100)
            c.close()
            c=Collector(p,Path(d)/"db")
            c.trade("COHR",now,250.1,50)
            s=c.snapshot("COHR",5)
            self.assertEqual(s["trades"],2)
            self.assertEqual(s["volumes"]["unknown"],150)
            self.assertEqual(s["gaps"],1)
            c.close()

    def test_csv(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"w.csv"
            p.write_text("ticker\nCOHR\nCOIN\nCOHR\n")
            self.assertEqual(read_watchlist(p),["COHR","COIN"])
            p.write_text("ticker\nA\nB\nC\nD\nE\nF\n")
            with self.assertRaises(ValueError):read_watchlist(p)

if __name__=="__main__":unittest.main()
