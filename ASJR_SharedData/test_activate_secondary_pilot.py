import unittest
from unittest.mock import patch
from . import activate_secondary_pilot as pilot
from .ticker_registry import QualifiedStock

class PilotTests(unittest.TestCase):
    def test_preserve_disabled_amd(self):
        # Synthetic identifier for offline test only.
        reg=pilot.migration_registry(QualifiedStock("AMD",123,"NASDAQ","0.01"))
        self.assertEqual(reg.desired_ticks(),("MES","COHR"))
        self.assertEqual(reg.desired_candles(),())
        self.assertEqual(reg.secondary[0].instrument.symbol,"AMD")
        self.assertFalse(reg.secondary[0].enabled)
    def test_wrong_instrument(self):
        with self.assertRaises(RuntimeError):
            pilot.migration_registry(QualifiedStock("NVDA",123,"NASDAQ","0.01"))
    def test_ci_scope(self):
        sha="a"*40
        with patch.object(pilot,"checked_commit",return_value="b"*40),patch.object(pilot,"run"),patch.object(pilot,"git",return_value="ASJR_OrderFlow_v2/README.md"):
            self.assertEqual(pilot.evidence(sha),"b"*40)
        with patch.object(pilot,"checked_commit",return_value="b"*40),patch.object(pilot,"run"),patch.object(pilot,"git",return_value="ASJR_SharedData/startup.py"):
            with self.assertRaises(RuntimeError):pilot.evidence(sha)
    def test_paper_nonflat_blocks(self):
        rows=[dict(name=n,status="PASS") for n in ("Disk","RAM","CPU load","Runtime","Gateway process","BOT process","Other BOT/probe","Port 8765","Web API","IBKR maintenance","Collector task","IBKR API","SQLite","Watchlist","Backfill","Paper execution","Order journal","Chart API")]
        with patch.object(pilot,"probe_chart"),patch.object(pilot,"api",side_effect=[{"available":False},{"checks":rows},{"valid":False,"account_verified":True,"positions":1,"working_orders":0,"unresolved":0}]):
            with self.assertRaisesRegex(RuntimeError,"Fresh broker flat"):pilot.online()

    def test_post_start_requires_verified_paper(self):
        # A reachable ticker endpoint alone is insufficient.
        self.assertFalse(pilot.paper_verified({"valid":True,"account_verified":False,"positions":0,"working_orders":0,"unresolved":0}))
        self.assertFalse(pilot.paper_verified({"valid":True,"account_verified":True,"positions":0,"working_orders":1,"unresolved":0}))
        self.assertFalse(pilot.paper_verified({"valid":True,"account_verified":True,"positions":False,"working_orders":0,"unresolved":0}))
        self.assertTrue(pilot.paper_verified({"valid":True,"account_verified":True,"positions":0,"working_orders":0,"unresolved":0}))

    def test_routine_release_allows_nonflat_verified_paper(self):
        from .restart_shared_paper import routine_paper_verified
        p=dict(valid=False,account_verified=True,positions=1,working_orders=2,unresolved=2)
        self.assertTrue(routine_paper_verified(p))
        self.assertFalse(pilot.paper_verified(p))
        for k,value in (("account_verified",False),("positions",True),("working_orders",-1),("unresolved",None)):
            with self.subTest(k=k):
                self.assertFalse(routine_paper_verified(dict(p,**{k:value})))
        self.assertFalse(routine_paper_verified(dict(account_verified=True)))

    def test_routine_release_preserves_journal_warning(self):
        from .restart_shared_paper import check_uat_release_health
        names=("Disk","RAM","CPU load","Runtime","Gateway process","BOT process","Other BOT/probe","Port 8765","Web API","IBKR maintenance","Collector task","IBKR API","SQLite","Watchlist","Backfill","Paper execution","Order journal","Chart API")
        rows={n:dict(name=n,status="PASS") for n in names}
        rows["Order journal"].update(status="WARN",evidence="2 unresolved request(s)")
        check_uat_release_health(rows)
        self.assertEqual(rows["Order journal"]["status"],"WARN")
        with self.assertRaisesRegex(RuntimeError,"Order journal"):
            pilot.check_health(rows)
        for status,evidence in (("WARN","Unexpected journal warning"),("UNKNOWN","Journal read unavailable"),("FAIL","Journal corrupt")):
            rows["Order journal"].update(status=status,evidence=evidence)
            with self.assertRaisesRegex(RuntimeError,"Order journal"):
                check_uat_release_health(rows)

    def test_paper_test_release_warns_for_data_only_and_preserves_diagnostics(self):
        from .restart_shared_paper import check_paper_release_core
        rows={n:dict(name=n,status="PASS") for n in ("Disk","Runtime","Other BOT/probe","SQLite","IBKR maintenance")}
        rows["IBKR API"]=dict(status="FAIL",evidence="offline")
        rows["Backfill"]=dict(status="UNKNOWN",evidence="gap")
        rows["Shared API Data Import"]=dict(status="FAIL",evidence="Interrupted capture; coverage review required")
        with patch("ASJR_SharedData.restart_shared_paper.capture_only_hold",return_value=True):
            check_paper_release_core(rows)
            self.assertEqual(rows["Shared API Data Import"]["status"],"FAIL")
        with patch("ASJR_SharedData.restart_shared_paper.capture_only_hold",return_value=False):
            with self.assertRaisesRegex(RuntimeError,"Shared API Data Import"):check_paper_release_core(rows)
        rows["Shared API Data Import"]["evidence"]="Live persistence fault"
        with self.assertRaisesRegex(RuntimeError,"Shared API Data Import"):check_paper_release_core(rows)
        rows.pop("Shared API Data Import")
        rows["SQLite"]["status"]="FAIL"
        with self.assertRaisesRegex(RuntimeError,"SQLite"):check_paper_release_core(rows)

    def test_routine_release_retains_prior_migration_evidence(self):
        from .restart_shared_paper import restart_approval
        from .startup import REQUIRED
        old=dict.fromkeys(REQUIRED,True)
        old.update(mode="PAPER",commit="a"*40)
        with self.assertRaisesRegex(RuntimeError,"cooldown"):
            restart_approval(old,"b"*40,100,"b"*40,159)
        d=restart_approval(old,"b"*40,100,"b"*40,160)
        self.assertTrue(d["shared_restart"])
        self.assertEqual(d["mode"],"PAPER")
        self.assertEqual(d["commit"],"b"*40)
        self.assertEqual(d["last_history_stopped_epoch"],100)
        self.assertTrue(all(d[k] is True for k in REQUIRED))
        self.assertEqual(old["commit"],"a"*40)

    def test_recovery_workspace_warning_requires_held_source(self):
        from .restart_shared_paper import capture_workspace_warning
        row=dict(status="WARN",evidence="V2 upstream feed unavailable")
        h=dict(timeframes={"5":dict(clients=1,status="DEGRADED",source_status="COVERAGE UNVERIFIED",sampling_error=None)})
        self.assertTrue(capture_workspace_warning(row,h))
        h["timeframes"]["5"]["sampling_error"]="fixture failure"
        self.assertFalse(capture_workspace_warning(row,h))
        h["timeframes"]["5"].update(sampling_error=None,source_status="DISCONNECTED")
        self.assertFalse(capture_workspace_warning(row,h))
        self.assertFalse(capture_workspace_warning(dict(status="FAIL"),h))

    def test_backfill_active_retry_not_failure(self):
        names=("Disk","RAM","CPU load","Runtime","Gateway process","BOT process","Other BOT/probe","Port 8765","Web API","IBKR maintenance","Collector task","IBKR API","SQLite","Watchlist","Backfill","Paper execution","Order journal","Chart API")
        rows={n:dict(name=n,status="PASS") for n in names}
        rows["Backfill"].update(status="WARN",evidence="Worker active; MES; 2 recent failure/retry events (bounded)")
        pilot.check_health(rows)
        for status,evidence in [("WARN","Resource guard active"),("FAIL","Historical worker not running"),("UNKNOWN","Worker not verified"),("SKIP","New imports paused")]:
            rows["Backfill"].update(status=status,evidence=evidence)
            with self.subTest(status=status):
                with self.assertRaisesRegex(RuntimeError,"Backfill"):
                    pilot.check_health(rows)

    def test_routine_uat_allows_only_stopped_backfill_without_masking_diagnostic(self):
        from .restart_shared_paper import check_uat_release_health
        names=("Disk","RAM","CPU load","Runtime","Gateway process","BOT process","Other BOT/probe","Port 8765","Web API","IBKR maintenance","Collector task","IBKR API","SQLite","Watchlist","Backfill","Paper execution","Order journal","Chart API")
        rows={n:dict(name=n,status="PASS") for n in names}
        rows["Backfill"].update(status="FAIL",evidence="Historical worker not running")
        check_uat_release_health(rows)
        self.assertEqual(rows["Backfill"]["status"],"FAIL")
        rows["Shared API Data Import"]=dict(name="Shared API Data Import",status="FAIL",evidence="Historical worker stopped")
        check_uat_release_health(rows)
        self.assertEqual(rows["Shared API Data Import"]["status"],"FAIL")
        for fault in ("Live persistence fault","Secondary candle persistence fault","Importer heartbeat missing or stale","Interrupted capture; coverage review required","Live persistence backlog exceeds threshold"):
            rows["Shared API Data Import"]["evidence"]=fault
            with self.subTest(fault=fault):
                with self.assertRaisesRegex(RuntimeError,"Shared API Data Import"):
                    check_uat_release_health(rows)
        rows["Shared API Data Import"]["evidence"]="Historical worker stopped"
        rows["Backfill"]["status"]="PASS"
        with self.assertRaisesRegex(RuntimeError,"Shared API Data Import"):
            check_uat_release_health(rows)
        rows["Backfill"]["status"]="FAIL"
        with self.assertRaisesRegex(RuntimeError,"Backfill"):
            pilot.check_health(rows)
        for name in ("IBKR API","SQLite","Order journal","Disk","Collector task"):
            with self.subTest(name=name):
                rows[name]["status"]="FAIL"
                with self.assertRaisesRegex(RuntimeError,name):
                    check_uat_release_health(rows)
                rows[name]["status"]="PASS"
        for status,evidence in [("WARN","Resource guard active"),("FAIL","Unexpected historical failure"),("UNKNOWN","Worker not verified"),("SKIP","New imports paused")]:
            rows["Backfill"].update(status=status,evidence=evidence)
            with self.subTest(status=status):
                with self.assertRaisesRegex(RuntimeError,"Backfill"):
                    check_uat_release_health(rows)

if __name__=="__main__":unittest.main()
