import unittest
from unittest.mock import patch
from diagnostics import port_check,format_report,nominal_closed,report
from datetime import datetime
from zoneinfo import ZoneInfo

class DiagnosticsTest(unittest.TestCase):
    def test_port_owner(self):
        self.assertEqual(port_check({},4002,"IBKR Java")["status"],"FAIL")
        self.assertEqual(port_check({4002:[("127.0.0.1",[("IBKR Java",42)])]},4002,"IBKR Java")["status"],"PASS")
        self.assertEqual(port_check({4002:[("127.0.0.1",[("other process",42)])]},4002,"IBKR Java")["status"],"FAIL")
        self.assertEqual(port_check({4002:[("127.0.0.1",[])]},4002,"IBKR Java")["status"],"UNKNOWN")
        self.assertEqual(port_check({4002:[("*",[("IBKR Java",42)])]},4002,"IBKR Java")["status"],"WARN")
    def test_weekend(self):
        t=datetime(2026,12,5,15,tzinfo=ZoneInfo("America/New_York")).timestamp()
        self.assertTrue(nominal_closed("MES",True,t))
        self.assertTrue(nominal_closed("COHR",False,t))
    @patch("diagnostics.fetch_runtime",return_value=[dict(name="Web API",status="FAIL",evidence="Offline",action="Inspect BOT")])
    @patch("diagnostics.host_checks",return_value=[])
    def test_report(self,*_):
        d=report()
        self.assertEqual(d["overall"],"FAIL")
        self.assertEqual(d["first_failure"]["name"],"Web API")
        self.assertIn("No repair or order sent",format_report(d))
