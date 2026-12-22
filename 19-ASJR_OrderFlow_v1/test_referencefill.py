import sqlite3
import unittest
from datetime import datetime,timezone
from types import SimpleNamespace as NS
from referencefill import ReferenceFill,parse_schedule,reference_levels,clock,overnight_bounds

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
        self.assertEqual(len(g.plan("X",now)[1]),6)
        def bar(ts,p,v):
            return NS(date=datetime.fromtimestamp(ts,timezone.utc),open=p,high=p+1,low=p-1,close=p,volume=v,average=p)
        g.store("X",prev,"rth",a,b,[bar(a,100,1000),bar(b-60,102,100)])
        g.store("X",prev,"post",b,clock(prev,20),[bar(b,104,10)])
        g.store("X",day,"pre",clock(day,4),clock(day,9,30),[bar(clock(day,4),99,10)])
        on0,on1=overnight_bounds(day)
        self.assertEqual(on0,clock("2026-11-29",18))
        self.assertEqual(on1,clock(day,3,50))
        pn0,pn1=overnight_bounds(prev)
        g.store("X",day,"overnight",on0,on1,[bar(on0,106,10)])
        g.store("X",prev,"overnight",pn0,pn1,[bar(pn0,97,10)])
        g.store("X",prev,"pre",clock(prev,4),a,[bar(clock(prev,4),98,10)])
        self.assertEqual(g.plan("X",now)[1],[])
        r=g.snapshot("X",10,now)["reference_levels"]
        self.assertEqual(r["pdh"],103)
        self.assertEqual(r["pdl"],99)
        self.assertEqual(r["ovh"],107)
        self.assertEqual(r["ovl"],98)
        self.assertEqual(r["poc_est"],100)
        self.assertNotIn("poc",r)
        db.close()

    def test_chart_history_aggregation_and_live_precedence(self):
        from referencefill import merge_chart_history
        db=sqlite3.connect(":memory:")
        g=ReferenceFill(db)
        prev,day="2026-12-03","2026-12-04"
        a,b=clock(prev,9,30),clock(prev,16)
        db.execute("INSERT INTO reference_sessions VALUES(?,?,?,?,?)",("X",day,prev,a,b))
        def bar(ts,p,v):
            return NS(date=datetime.fromtimestamp(ts,timezone.utc),
                      open=p,high=p+1,low=p-1,close=p,volume=v,average=p)
        g.store("X",prev,"rth",a,b,[bar(a,100,10),bar(a+60,101,20)])
        pre=clock(day,4)
        g.store("X",day,"pre",pre,clock(day,9,30),[bar(pre,103,30)])
        hist=g.chart_history("X",5,clock(day,11))
        self.assertEqual(len(hist),2)
        self.assertEqual(hist[0]["open"],100)
        self.assertEqual(hist[0]["close"],101)
        self.assertEqual(hist[0]["volume"],30)
        self.assertIsNone(hist[0]["delta"])
        live=dict(time=pre,open=104,high=105,low=103,close=104,volume=40,
                  delta=20,footprint=[],source="captured")
        snapshot=dict(bars=[live],profile=[dict(price=104,volume=40)],volumes={"buy":40})
        out=merge_chart_history(snapshot,hist)
        self.assertEqual(len(out["bars"]),2)
        self.assertEqual(out["bars"][1],live)
        self.assertEqual(out["reference_chart_bars"],1)
        self.assertEqual(out["profile"],snapshot["profile"])
        self.assertEqual(len(snapshot["bars"]),1)
        db.close()

    def test_missing_true_overnight_withholds_levels(self):
        db=sqlite3.connect(":memory:")
        g=ReferenceFill(db)
        prev,day="2026-12-03","2026-12-04"
        a,b=clock(prev,9,30),clock(prev,16)
        db.execute("INSERT INTO reference_sessions VALUES(?,?,?,?,?)",("X",day,prev,a,b))
        def bar(ts,p):
            return NS(date=datetime.fromtimestamp(ts,timezone.utc),open=p,
                high=p+1,low=p-1,close=p,volume=10,average=p)
        g.store("X",prev,"rth",a,b,[bar(a,100)])
        g.store("X",prev,"post",b,clock(prev,20),[bar(b,101)])
        g.store("X",day,"pre",clock(day,4),clock(day,9,30),[bar(clock(day,4),99)])
        self.assertNotIn("ovh",g.snapshot("X",10,clock(day,11))["reference_levels"])
        lo,hi=overnight_bounds(day)
        self.assertEqual(lo,clock(prev,20))
        g.store("X",day,"overnight",lo,hi,[bar(lo,110)])
        # Store can be used independently of the worker, so clear cached refs.
        g.cache.clear()
        self.assertEqual(g.snapshot("X",10,clock(day,11))["reference_levels"]["ovh"],111)
        bars=g.chart_history("X",15,clock(day,11))
        self.assertEqual([b["session"] for b in bars if b["time"]==lo],["D0 overnight"])
        db.close()

    def test_calendar_weekend_anchors_two_actual_sessions(self):
        db=sqlite3.connect(":memory:");self.addCleanup(db.close)
        g=ReferenceFill(db)
        schedule=NS(timeZone="America/New_York",sessions=[
            NS(refDate=d.replace("-",""),startDateTime=d.replace("-","")+"-09:30:00",endDateTime=d.replace("-","")+"-16:00:00")
            for d in ("2026-12-03","2026-12-04")])
        self.assertTrue(g.record_calendar("X","2026-12-05",schedule))
        now=clock("2026-12-05",12)
        self.assertEqual(g.anchor("X",now)[0],"2026-12-04")
        day,jobs=g.plan("X",now)
        self.assertEqual(day,"2026-12-04")
        self.assertIn(("rth","2026-12-04",clock("2026-12-04",9,30),clock("2026-12-04",16)),jobs)
        self.assertIn(("post","2026-12-04",clock("2026-12-04",16),clock("2026-12-04",20)),jobs)
        self.assertEqual(g.session("X","2026-12-04")[0],"2026-12-03")

    def test_weekday_before_rth_does_not_reuse_yesterday_references(self):
        db=sqlite3.connect(":memory:");self.addCleanup(db.close)
        g=ReferenceFill(db)
        target="2026-12-09"
        schedule=NS(timeZone="America/New_York",sessions=[
            NS(refDate=d.replace("-",""),startDateTime=d.replace("-","")+"-09:30:00",endDateTime=d.replace("-","")+"-16:00:00")
            for d in ("2026-12-07","2026-12-08")])
        db.execute("INSERT INTO reference_calendar_checks VALUES(?,?,?)",("X",target,"2026-12-08"))
        now=clock(target,1)
        self.assertEqual(g.anchor("X",now)[0],target)
        self.assertEqual(g.snapshot("X",10,now)["reference_levels"],{})
        self.assertTrue(g.record_calendar("X",target,schedule))
        self.assertEqual(g.session("X",target)[0],"2026-12-08")
        self.assertEqual(g.next_job("X",now)[1][0],"schedule")
        g.retry[("X","schedule",target)]=float("inf")
        self.assertEqual(g.next_job("X",now)[1][:2],("rth","2026-12-08"))
        a,b=clock("2026-12-08",9,30),clock("2026-12-08",16)
        bar=NS(date=datetime.fromtimestamp(a,timezone.utc),open=100,high=103,low=97,close=100,volume=10,average=100)
        g.store("X","2026-12-08","rth",a,b,[bar])
        g.cache.clear()
        r=g.snapshot("X",10,now)
        self.assertEqual(r["reference_target_day"],target)
        self.assertEqual(r["reference_day"],"2026-12-08")
        self.assertEqual(r["reference_levels"]["pdh"],103)
        self.assertNotIn("ovh",r["reference_levels"])
        self.assertIn("D0 calendar pending",r["reference_status"])
