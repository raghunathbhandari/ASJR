import unittest
import sqlite3
from engine import Flow
from referencefill import ReferenceFill,clock
from swingprofile import full_swing_profile

class SwingTest(unittest.TestCase):
    def test_range_and_volume_conservation(self):
        p=full_swing_profile([(110,100,1000),(105,105,200)],count=10,tick=1)
        self.assertAlmostEqual(p["volume"],1200)
        self.assertEqual(p["poc"],105.5)
        self.assertEqual(p["step"],1)
        self.assertEqual(len(p["rows"]),10)
        self.assertTrue(p["val"]<=p["poc"]<=p["vah"])
        self.assertIsNone(full_swing_profile([]))
    def test_anchor_closed_bars_and_precedence(self):
        db=sqlite3.connect(":memory:")
        r=ReferenceFill(db)
        d,prev="2026-12-04","2026-12-03"
        a,b=clock(prev,9,30),clock(prev,16)
        db.execute("INSERT INTO reference_sessions VALUES(?,?,?,?,?)",("X",d,prev,a,b))
        rows=[("X",prev,a-60,300,300,300,300,99999,300),
              ("X",prev,a,270,270,270,270,100,270),
              ("X",d,clock(d,2),260,260,260,260,100,260)]
        db.executemany("INSERT INTO reference_bars VALUES(?,?,?,?,?,?,?,?,?)",rows)
        f=Flow()
        t=clock(d,9,30)
        f.add(t,250,1000,"buy")
        f.add(t+300,240,99999,"sell")
        recovered={t:dict(high=250,low=250,volume=99999)}
        p=r.swing_profile("X",f,recovered,5,t+301)
        self.assertAlmostEqual(p["volume"],1200)
        self.assertEqual(p["samples"],3)
        self.assertEqual(p["anchor"],a)
        self.assertEqual(p["cutoff"],t+300)
        self.assertTrue(250<=p["poc"]<251)
        db.close()
