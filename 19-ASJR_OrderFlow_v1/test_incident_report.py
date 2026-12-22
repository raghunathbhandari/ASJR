import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import incident_report as r

class ReportTest(unittest.TestCase):
    def test_shared_hold_fences_manual_and_history_download(self):
        from december_ohlcv import shared_fenced as seed_fenced
        from history import shared_fenced as download_fenced
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for check in (seed_fenced,download_fenced):
                self.assertFalse(check(root))
            for name in ('enable_shared_import_v2','shared_import_pilot_approval.json',
                         'shared_import_port_hold','shared_live_writer_unclean',
                         'shared_import_coverage_hold.json'):
                marker=root/name
                marker.touch()
                for check in (seed_fenced,download_fenced):
                    self.assertTrue(check(root),name)
                marker.unlink()

    @patch("incident_report.gh")
    def test_public_refused(self,gh):
        gh.return_value={"private":False,"visibility":"public","full_name":"owner/reports","default_branch":"main"}
        self.assertIsNone(r.private_repo("owner/reports"))
        self.assertIsNone(r.private_repo("raghunathbhandari/ASJR"))
    @patch("incident_report.gh")
    def test_private_allowed(self,gh):
        gh.return_value={"private":True,"visibility":"private","full_name":"owner/reports","default_branch":"main"}
        self.assertEqual(r.private_repo("owner/reports"),"main")
    def test_safe_projection(self):
        self.assertEqual(r.evidence("Non-loopback bind; IBKR Java PID 123"),"Non-loopback bind; IBKR Java")
        self.assertEqual(r.evidence("password=abc"),"Detail retained locally")
        self.assertEqual(r.evidence("Interrupted capture; coverage review required"),"Interrupted capture; coverage review required")
        self.assertEqual(r.evidence("Interrupted capture; coverage review required: private detail"),"Detail retained locally")
        self.assertEqual(r.evidence("Recent codes: 2104,2172"),"Recent codes: 2104,2172")
    def test_stage_transitions(self):
        with tempfile.TemporaryDirectory() as tmp,patch.object(r,"LATEST",Path(tmp)/"latest.json"):
            data={"overall":"FAIL","checks":[{"name":"IBKR API","status":"FAIL","evidence":"Existing connection current-time request failed"},{"name":"password","status":"FAIL","evidence":"secret"}]}
            state={"last_check":"2026-12-05T21:40:00+00:00","faults":{"IBKR API":"failure"}}
            a=r.stage(data,state)
            self.assertEqual(len(a["checks"]),1)
            self.assertEqual(len(a["history"]),1)
            b=r.stage(data,state)
            self.assertEqual(len(b["history"]),1)
            data["overall"]="PASS";data["checks"][0]["status"]="PASS";state["faults"]={}
            c=r.stage(data,state)
            self.assertEqual(len(c["history"]),2)
            self.assertNotIn("secret",json.dumps(c))

    def test_five_minute_checkpoint(self):
        data={"history":[],"time_uk":"2026-12-06T10:00:01+00:00"}
        first=r.checkpoint_key(data)
        data["time_uk"]="2026-12-06T10:04:59+00:00"
        self.assertEqual(first,r.checkpoint_key(data))
        data["time_uk"]="2026-12-06T10:05:00+00:00"
        self.assertNotEqual(first,r.checkpoint_key(data))

    def test_activity_counts_and_redaction(self):
        stream="a"*32
        def fetch(params):
            return dict(stream=stream,cursor=3,events=[
                dict(ts=999,symbol="MES",event="TICKFILL",detail="BID_ASK response ticks=1073 elapsed_ms=345"),
                dict(ts=998,symbol="MES",event="TICKFILL",detail="TRADES response ticks=1000 elapsed_ms=400"),
                dict(ts=997,symbol="COHR",event="TICKFILL",detail="OVERNIGHT · BID_ASK request failed: code=162 reason=permission elapsed_ms=5 retry_s=1800"),
                dict(ts=500,symbol="MES",event="TICKFILL",detail="TRADES response ticks=9999 elapsed_ms=1"),
                dict(ts=996,symbol="MES",event="TICKFILL",detail="secret DU1234")])
        out=r.activity_summary(1000,fetch)
        self.assertEqual(out["symbols"]["MES"]["quote_ticks_received"],1073)
        self.assertEqual(out["symbols"]["MES"]["trade_ticks_received"],1000)
        self.assertEqual(out["symbols"]["COHR"]["error_codes"],[162])
        self.assertNotIn("DU1234",json.dumps(out))
        self.assertNotIn("9999",json.dumps(out))

    def test_mes_job_counts_read_only(self):
        import sqlite3
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"ticks.sqlite"
            with sqlite3.connect(p) as db:
                db.executescript("CREATE TABLE future_contracts(root,storage_key);CREATE TABLE gap_tick_jobs(symbol,day,kind,done);")
                db.execute("INSERT INTO future_contracts VALUES('MES','FUT:MES:123')")
                db.executemany("INSERT INTO gap_tick_jobs VALUES(?,?,?,?)",[
                    ("FUT:MES:123","2026-12-04","TRADES",1),("FUT:MES:123","2026-12-04","TRADES",0),
                    ("FUT:MES:999","2026-12-04","TRADES",0)])
            out=r.mes_job_progress(p)
            self.assertEqual(out["status"],"scheduled_jobs_only")
            self.assertEqual(out["days"]["2026-12-04"]["TRADES"],dict(scheduled_windows=2,completed_windows=1,pending_windows=1))
            self.assertEqual(r.mes_job_progress(p),out)
            self.assertEqual(r.mes_job_progress(Path(tmp)/"missing.sqlite"),{"status":"unavailable"})
            self.assertFalse((Path(tmp)/"missing.sqlite").exists())
