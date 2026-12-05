import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import incident_report as r

class ReportTest(unittest.TestCase):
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
