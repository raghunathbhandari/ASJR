"""Actual ASGI integration with synthetic market data and no broker requests."""
import tempfile
import time
import unittest
from pathlib import Path
from fastapi.testclient import TestClient
from .integration import make_fixture_app,preflight
from .collector import Collector
from .december_ohlcv import HISTORY_LOCK,manual_allowed,shared_fenced
from .health import COVERAGE_HOLD

class IntegrationTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name);self.runtime=self.root/"demo";self.runtime.mkdir()
        self.watch=self.root/"watch.csv";self.watch.write_text("ticker\nCOHR\n")
    def test_one_owner_both_workspace_routes(self):
        (self.runtime/"enable_mckv2_preview").touch()
        app=make_fixture_app(self.watch,self.runtime)
        with TestClient(app,base_url="http://localhost") as client:
            owner=app.state.collector
            self.assertIsInstance(owner,Collector)
            self.assertIs(app.state.visual.collector,owner)
            self.assertFalse(app.state.visual.enabled)
            self.assertEqual(client.get("/api/state?symbol=COHR&minutes=5").status_code,200)
            self.assertEqual(client.get("/static/mckv2.html").status_code,200)
            with client.websocket_connect("ws://localhost/api/v2/stream?frames=5",headers={"origin":"http://localhost"}) as ws:
                for _ in range(6):
                    message=ws.receive_json()
                    if message.get("type")=="snapshot":break
                self.assertEqual(message.get("type"),"snapshot")
                self.assertEqual(message["data"]["symbol"],"COHR")
            self.assertIs(app.state.collector,owner)
            self.assertFalse(client.get("/api/v2/paper/capability").json()["enabled"])
        self.assertEqual(owner.import_metrics()["pending"],0)
        self.assertFalse((self.runtime/"shared_live_writer_unclean").exists())
    def test_reject_non_demo_runtime(self):
        with self.assertRaises(ValueError):make_fixture_app(self.watch,self.root)
    def test_coverage_hold_blocks_fixture_and_manual(self):
        self.assertTrue(manual_allowed(self.runtime))
        (self.runtime/COVERAGE_HOLD).touch()
        self.assertFalse(manual_allowed(self.runtime))
        with self.assertRaises(ValueError):
            make_fixture_app(self.watch,self.runtime)
        (self.runtime/COVERAGE_HOLD).unlink()
        (self.runtime/"shared_import_pilot_approval.json").touch()
        self.assertFalse(manual_allowed(self.runtime))

    def test_manual_downloader_guard_compatibility(self):
        self.assertFalse(shared_fenced(self.runtime))
        for name in ("enable_shared_import_v2","shared_import_recovery_approval.json","secondary_candle_persistence_hold.json"):
            marker=self.runtime/name
            marker.symlink_to(self.runtime/"missing")
            self.assertTrue(shared_fenced(self.runtime))
            self.assertFalse(manual_allowed(self.runtime))
            marker.unlink()

    def test_missing_evidence_blocks(self):
        result=preflight(self.runtime,{})
        self.assertEqual(result["status"],"BLOCKED")
        self.assertFalse(result["activation_supported"])
    def test_checklist_never_activates(self):
        (self.runtime/"ticks.sqlite").touch()
        (self.runtime/HISTORY_LOCK).touch()
        evidence=dict.fromkeys(("old_bot_stopped","history_stopped","execution_reconciled","watchdog_held","backup_verified","release_ci_passed","coverage_reviewed","no_maintenance","watchdog_wiring_ready","operator_approval"),True)
        evidence["last_history_stopped_epoch"]=100
        self.assertEqual(preflight(self.runtime,evidence,now=699)["status"],"BLOCKED")
        result=preflight(self.runtime,evidence,now=700)
        self.assertEqual(result["status"],"REVIEW_READY")
        self.assertFalse(result["activation_supported"])
        for name in ("shared_live_writer_unclean",COVERAGE_HOLD,"shared_import_pilot_approval.json","shared_import_recovery_approval.json"):
            marker=self.runtime/name
            marker.touch()
            result=preflight(self.runtime,evidence,now=700)
            self.assertEqual(result["status"],"BLOCKED")
            self.assertTrue(any(name in item for item in result["blockers"]))
            marker.unlink()

if __name__=="__main__":unittest.main()
