import sqlite3
import unittest
from datetime import datetime,timezone
from types import SimpleNamespace as NS
from referencefill import ReferenceFill,parse_schedule,reference_levels,clock

class ReferenceTest(unittest.TestCase):
    def test_previous_trading_session_and_reference_ranges(self):
        # Friday early close followed by a Monday. No weekend guess.
        schedule=NS(timeZone="America/New_York",sessions=[
            NS(refDate="20261127",startDateTime="20261127-09:30:00",endDateTime="20261127-13:00:00"),
            NS(refDate="20261130",startDateTime="20261130-09:30:00",endDateTime="20261130-16:00:00")])
        day="2026-11-30"
        prev,a,b=parse_schedule(schedule,day)
        self.assertEqual(prev,"2026-11-27")
        self.assertEqual(b-a,210*60)
        db=sqlite3.connect(":memory:")
        g=ReferenceFill(db)
        db.execute("INSERT INTO reference_sessions VALUES(?,?,?,?,?)",("X",day,prev,a,b))
        now=clock(day,11)
        self.assertEqual(len(g.plan("X",now)[1]),3)
        def bar(ts,p,v):
            return NS(date=datetime.fromtimestamp(ts,timezone.utc),open=p,high=p+1,low=p-1,close=p,volume=v,average=p)
        g.store("X",prev,"rth",a,b,[bar(a,100,1000),bar(b-60,102,100)])
        g.store("X",prev,"post",b,clock(prev,20),[bar(b,104,10)])
        g.store("X",day,"pre",clock(day,4),clock(day,9,30),[bar(clock(day,4),99,10)])
        self.assertEqual(g.plan("X",now)[1],[])
        r=g.snapshot("X",10,now)["reference_levels"]
        self.assertEqual(r["pdh"],103)
        self.assertEqual(r["pdl"],99)
        self.assertEqual(r["ovh"],105)
        self.assertEqual(r["ovl"],98)
        self.assertEqual(r["poc_est"],100)
        self.assertNotIn("poc",r)
        db.close()
