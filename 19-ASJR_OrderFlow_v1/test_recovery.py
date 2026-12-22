import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from recovery import resolve,result

def data(checks):
    return {"checks":[dict(name=n,status=s,evidence=e) for n,s,e in checks],"overall":"WARN","time":"test"}

class RecoveryTest(unittest.TestCase):
    def test_unknown_port_not_killed(self):
        before=data([("Disk","PASS",""),("Other BOT/probe","PASS",""),("Gateway process","PASS",""),("Port 4002","FAIL","other process PID 4"),("Port 8765","FAIL","other process PID 5"),("BOT process","FAIL","")])
        with tempfile.TemporaryDirectory() as tmp,patch("recovery.RUNTIME",Path(tmp)),patch("recovery.report",return_value=before),patch("recovery.active",return_value=False),patch("recovery.port_rows",return_value={4002:[("127.0.0.1",[("other process",4)])],8765:[("127.0.0.1",[("other process",5)])]}),patch("recovery.firewall_check",return_value=result("R05","MANUAL","conflict")),patch("recovery.local_api",side_effect=OSError),patch("recovery.append_log"),patch("recovery.command") as cmd:
            r=resolve()
            cmd.assert_not_called()
            self.assertTrue(any(x["code"]=="R06" for x in r["actions"]))
    def test_maintenance_defers_start_and_runtime(self):
        before=data([("Disk","PASS",""),("Other BOT/probe","PASS",""),("Gateway process","FAIL",""),("Port 4002","FAIL","Not listening"),("Xvfb display","PASS","No display lock"),("BOT process","FAIL",""),("Port 8765","FAIL","Not listening")])
        with tempfile.TemporaryDirectory() as tmp,patch("recovery.RUNTIME",Path(tmp)),patch("recovery.report",return_value=before),patch("recovery.active",return_value=True),patch("recovery.port_rows",return_value={}),patch("recovery.firewall_check",return_value=result("R05","MANUAL","check")),patch("recovery.append_log"),patch("recovery.command") as cmd,patch("recovery.local_api") as api:
            r=resolve()
            cmd.assert_not_called();api.assert_not_called()
            self.assertTrue(any(x["code"]=="R10" for x in r["actions"]))
