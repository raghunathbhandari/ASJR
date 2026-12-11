"""Pure startup selection and ownership fixtures; never starts a broker."""
import tempfile
import unittest
import json
from pathlib import Path
from .startup import APPROVAL,RECOVERY_APPROVAL,REQUIRED,owner_lease,select,legacy_fenced
from .health import ENABLE,UNCLEAN,COVERAGE_HOLD
from .december_ohlcv import HISTORY_LOCK
from .reviewed_repair import REVIEWED

class StartupTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name);self.live=self.root/"live";self.live.mkdir()
    def approve(self):
        (self.live/ENABLE).touch()
        (self.root/"watchdog_hold").touch()
        (self.live/"ticks.sqlite").touch()
        (self.live/HISTORY_LOCK).touch()
        data=dict.fromkeys(REQUIRED,True)
        data.update(mode="READ_ONLY",commit="a"*40,last_history_stopped_epoch=100,approved_epoch=700)
        path=self.live/APPROVAL;path.write_text(json.dumps(data));path.chmod(0o600)
    def test_legacy_default(self):
        self.assertFalse(select(self.live))
        self.assertFalse(legacy_fenced(self.live))
    def test_owner_lock(self):
        with owner_lease(self.live):
            with self.assertRaises(RuntimeError):
                with owner_lease(self.live):pass
        with owner_lease(self.live):pass
    def test_marker_without_approval(self):
        (self.live/ENABLE).touch()
        with self.assertRaises(RuntimeError):select(self.live,commit="a"*40,now=700)
    def test_read_only_approval(self):
        self.approve()
        self.assertTrue(select(self.live,commit="a"*40,now=700))
        with self.assertRaises(RuntimeError):select(self.live,commit="b"*40,now=700)
        with self.assertRaises(RuntimeError):select(self.live,commit="a"*40,now=1601)
        (self.live/"enable_mckv2_paper_execution").touch()
        with self.assertRaises(RuntimeError):select(self.live,commit="a"*40,now=700)
    def test_paper_approval_requires_registry_and_marker(self):
        self.approve()
        p=self.live/APPROVAL
        data=json.loads(p.read_text());data["mode"]="PAPER";p.write_text(json.dumps(data))
        with self.assertRaises(RuntimeError):select(self.live,commit="a"*40,now=700)
        (self.live/"enable_mckv2_paper_execution").touch()
        with self.assertRaises(RuntimeError):select(self.live,commit="a"*40,now=700)
        (self.live/"multi_ticker_registry.json").touch()
        self.assertTrue(select(self.live,commit="a"*40,now=700))
    def test_routine_shared_paper_restart_60s_preserves_history_reservation(self):
        self.approve()
        path=self.live/APPROVAL
        d=json.loads(path.read_text())
        d.update(mode="PAPER",shared_restart=True,last_history_stopped_epoch=100,approved_epoch=150)
        path.write_text(json.dumps(d))
        (self.live/"enable_mckv2_paper_execution").touch()
        (self.live/"multi_ticker_registry.json").touch()
        from .history_session import HistoryDeferred,pacing_deadline
        with self.assertRaises(HistoryDeferred):select(self.live,commit="a"*40,now=160)
        ledger=self.live/"shared_history_pacing.json"
        ledger.write_text(json.dumps(dict(format=1,owner="fixture",written=90,blocked_until=690)))
        ledger.chmod(0o600)
        with self.assertRaisesRegex(RuntimeError,"Owner cooldown"):select(self.live,commit="a"*40,now=159.9)
        self.assertTrue(select(self.live,commit="a"*40,now=160))
        self.assertEqual(pacing_deadline(self.live,now=160,required=True),(690,"fixture"))
        d["shared_restart"]=False
        path.write_text(json.dumps(d))
        with self.assertRaisesRegex(RuntimeError,"Owner cooldown"):select(self.live,commit="a"*40,now=160)

    def test_recovery_approval_blocks_normal_startup(self):
        (self.live/RECOVERY_APPROVAL).touch()
        self.assertTrue(legacy_fenced(self.live))
        with self.assertRaises(RuntimeError):select(self.live)
    def test_reviewed_repair_blocks_unreviewed_legacy_fallback(self):
        (self.live/REVIEWED).touch()
        self.assertTrue(legacy_fenced(self.live))
        with self.assertRaises(RuntimeError):select(self.live)
    def test_coverage_hold_blocks_both_owners(self):
        (self.live/COVERAGE_HOLD).touch()
        self.assertTrue(legacy_fenced(self.live))
        with self.assertRaises(RuntimeError):select(self.live)
    def test_paper_restart_retains_known_capture_hold(self):
        self.approve()
        path=self.live/APPROVAL
        data=json.loads(path.read_text())
        data.update(mode="PAPER",shared_restart=True,last_history_stopped_epoch=100,approved_epoch=150)
        path.write_text(json.dumps(data))
        (self.live/"enable_mckv2_paper_execution").touch()
        (self.live/"multi_ticker_registry.json").touch()
        ledger=self.live/"shared_history_pacing.json"
        ledger.write_text(json.dumps(dict(format=1,owner="fixture",written=90,blocked_until=690)))
        ledger.chmod(0o600)
        from .health import latch_coverage,PORT_HOLD
        affected=[dict(storage_key="COHR",last_accepted_quote=50,last_accepted_trade=30)]
        latch_coverage(self.live,"socket_interrupted",affected,now=100)
        hold=self.live/COVERAGE_HOLD
        original=hold.read_bytes()
        self.assertTrue(select(self.live,commit="a"*40,now=160))
        self.assertEqual(hold.read_bytes(),original)
        (self.live/PORT_HOLD).touch()
        with self.assertRaises(RuntimeError):select(self.live,commit="a"*40,now=160)
        (self.live/PORT_HOLD).unlink()
        data["shared_restart"]=False;path.write_text(json.dumps(data))
        with self.assertRaises(RuntimeError):select(self.live,commit="a"*40,now=700)
        data["shared_restart"]=True;path.write_text(json.dumps(data))
        latch_coverage(self.live,"writer_fault",affected,now=110)
        with self.assertRaises(RuntimeError):select(self.live,commit="a"*40,now=160)

    def test_hold_cannot_bypass_by_removing_marker(self):
        self.approve();(self.live/ENABLE).unlink()
        with self.assertRaises(RuntimeError):select(self.live)
        (self.live/APPROVAL).unlink();(self.live/UNCLEAN).touch()
        with self.assertRaises(RuntimeError):select(self.live)

if __name__=="__main__":unittest.main()
