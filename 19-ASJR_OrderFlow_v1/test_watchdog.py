import unittest
from unittest.mock import patch
from watchdog import fault_map,safe_start_candidate,alert_changes

def data(*rows):
    return {"checks":[dict(name=n,status=s,evidence=e) for n,s,e in rows]}

class WatchdogTest(unittest.TestCase):
    def test_maintenance_suppresses_broker_not_disk(self):
        d=data(("Gateway process","FAIL","No managed session detected"),("IBKR API","FAIL","No client"),("Disk","FAIL","99%"),("Port 4002","FAIL","other process PID 4"))
        f=fault_map(d,maintenance=True)
        self.assertNotIn("Gateway process",f)
        self.assertNotIn("IBKR API",f)
        self.assertIn("Disk",f);self.assertIn("Port 4002",f)
    def test_start_gateway_only_safe(self):
        d=data(("Disk","PASS",""),("Other BOT/probe","PASS",""),("Gateway process","FAIL","No managed session detected"),("Port 4002","FAIL","Not listening"),("Xvfb display","PASS","No display lock"))
        self.assertEqual(safe_start_candidate(d),"gateway")
        self.assertIsNone(safe_start_candidate(d,held=True))
        self.assertIsNone(safe_start_candidate(d,maintenance=True))
        d["checks"][3]["evidence"]="other process PID 1"
        self.assertIsNone(safe_start_candidate(d))
    @patch("watchdog.send_alert",return_value=True)
    def test_alert_once_and_clear(self,send):
        state={}
        alert_changes(state,{"Disk":"full"},100)
        alert_changes(state,{"Disk":"still full"},130)
        self.assertEqual(send.call_count,1)
        alert_changes(state,{},160)
        self.assertEqual(send.call_count,2)
    @patch("watchdog.send_alert",return_value=False)
    def test_delivery_retry(self,send):
        state={}
        alert_changes(state,{"Disk":"full"},100)
        alert_changes(state,{"Disk":"full"},130)
        self.assertEqual(send.call_count,1)
        alert_changes(state,{"Disk":"full"},161)
        self.assertEqual(send.call_count,2)
