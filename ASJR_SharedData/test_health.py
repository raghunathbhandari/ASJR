"""Offline health/hold and watchdog adapter fixtures."""
import asyncio
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from .collector import Collector
from .health import ENABLE,PORT_HOLD,UNCLEAN,HEALTH,NAME,atomic_json,latch_port,row,snapshot,startup_blocked
from .watchdog_adapter import install

class HealthTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.runtime=self.root/"runtime";self.runtime.mkdir()
        (self.runtime/ENABLE).touch()
    def write(self,status="PASS",evidence="Importer ready",ts=100):
        atomic_json(self.runtime/HEALTH,dict(format=1,ts=ts,status=status,evidence=evidence))
    def test_missing_and_stale(self):
        self.assertEqual(row(self.runtime,now=100)["status"],"FAIL")
        self.write();self.assertEqual(row(self.runtime,now=100)["status"],"PASS")
        self.assertEqual(row(self.runtime,now=146)["status"],"FAIL")
        self.assertEqual(row(self.runtime,held=True,now=146)["status"],"SKIP")
    def test_unclean_even_when_held(self):
        (self.runtime/UNCLEAN).touch()
        self.assertTrue(startup_blocked(self.runtime))
        self.assertEqual(row(self.runtime,held=True,now=100)["status"],"FAIL")
        self.write()
        self.assertEqual(row(self.runtime,now=100)["status"],"PASS")
        self.assertTrue(startup_blocked(self.runtime))
    def test_port_hold_survives_new_collector(self):
        watch=self.root/"watch.csv";watch.write_text("ticker\nCOHR\n")
        c=Collector(watch,self.runtime,demo=True)
        c.on_error(-1,1300,"fixture",None);c.close()
        self.assertTrue((self.runtime/PORT_HOLD).exists())
        second=Collector(watch,self.runtime,demo=True)
        try:self.assertTrue(second.port_blocked)
        finally:second.close()
        self.assertEqual(row(self.runtime,now=100)["status"],"FAIL")
    def test_coverage_hold_is_not_recovery(self):
        from .health import latch_coverage,COVERAGE_HOLD
        self.write()
        latch_coverage(self.runtime,1100)
        self.assertEqual(row(self.runtime,now=100)["status"],"FAIL")
        self.assertTrue(startup_blocked(self.runtime))
        self.assertTrue((self.runtime/COVERAGE_HOLD).exists())
    def test_invalid_evidence_redacted(self):
        self.write(evidence="private fixture")
        self.assertEqual(row(self.runtime,now=100)["evidence"],"Importer health evidence invalid")
    def test_stopped_not_recovery(self):
        self.write("SKIP","Importer stopped intentionally")
        self.assertEqual(row(self.runtime,now=100)["status"],"FAIL")
        self.assertEqual(row(self.runtime,held=True,now=100)["status"],"SKIP")
    def test_backlog_health(self):
        owner=NS(state="CONNECTED",runtime=self.runtime,port_blocked=False,gapfill=None,
                 import_metrics=lambda:dict(status="READY",pending=1,capacity=10000,oldest_ms=2100,secret="private"))
        result=snapshot(owner,now=100)
        self.assertEqual(result["status"],"FAIL")
        self.assertNotIn("secret",result["writer"])
    def test_existing_watchdog_adapter(self):
        from unittest.mock import Mock
        held=self.root/"held"
        w=NS(HOLD=held,report=lambda:dict(checks=[],overall="PASS",first_failure=None),
             safe_start_candidate=Mock(return_value="bot"),start_service=Mock(return_value=True),
             fault_map=lambda data,held=False,maintenance=False:{x["name"]:x["evidence"] for x in data["checks"] if x["status"]=="FAIL"})
        incident=NS(NAMES=set(),FIXED=set())
        start=w.start_service
        install(w,incident,self.runtime);install(w,incident,self.runtime)
        self.assertIn(NAME,incident.NAMES)
        self.assertEqual(w.report()["overall"],"FAIL")
        self.assertIn(NAME,w.fault_map(w.report()))
        latch_port(self.runtime)
        self.assertIsNone(w.safe_start_candidate(w.report()))
        self.assertFalse(w.start_service("bot"))
        start.assert_not_called()
    def test_disabled_adapter_no_change(self):
        (self.runtime/ENABLE).unlink()
        latch_port(self.runtime)
        self.assertIsNone(row(self.runtime))
        self.assertFalse(startup_blocked(self.runtime))

if __name__=="__main__":unittest.main()
