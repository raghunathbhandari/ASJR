"""Offline integration tests, no IBKR socket."""
import sqlite3
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from datetime import datetime, timezone
from .multi_ticker_import import MultiTickerImport,session_plan
from .ticker_registry import Registry, RegistryStore, QualifiedStock
from .referencefill import clock
from .history_session import HistorySession,HistoryDeferred
from .test_history_session import Fake
from .collector import Collector

class MultiTests(unittest.IsolatedAsyncioTestCase):
    def test_calendar_holiday_and_cutoff(self):
        now=clock("2026-12-09",10)
        sessions=[("2026-12-07",clock("2026-12-07",4),clock("2026-12-07",20)),
                  ("2026-12-09",clock("2026-12-09",4),clock("2026-12-09",20))]
        plan=session_plan(101,sessions,now)
        self.assertEqual(plan["previous"],"2026-12-07")
        self.assertTrue(plan["open"])
        self.assertEqual(plan["windows"][-1].stop,now)
        holiday=session_plan(101,sessions[:1],now)
        self.assertFalse(holiday["current_known"])
        self.assertFalse(holiday["open"])

    async def test_external_initial_request_uses_same_budget(self):
        with tempfile.TemporaryDirectory() as tmp:
            t=[1000.]
            s=HistorySession(tmp,Fake,clock=lambda:t[0])
            try:
                self.assertTrue(await s.ensure())
                async def start():return "started"
                self.assertEqual(await s.external_request(start),"started")
                self.assertEqual(s.calls,1)
                with self.assertRaises(HistoryDeferred):await s.reqHistoricalDataAsync()
                t[0]+=25
                self.assertEqual(await s.reqHistoricalDataAsync(),[2])
            finally:s.close()

    def test_registry_opt_in_and_chart_selection_independent(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);runtime=root/"runtime";runtime.mkdir()
            watch=root/"watch.csv";watch.write_text("ticker,enabled,futures\\nMES,1,1\\nCOHR,1,0\\nMNQ,0,1\\n".replace("\\n","\n"))
            r=Registry.defaults().add_secondary(QualifiedStock("NVDA",101,"NASDAQ","0.01"))
            store=RegistryStore(runtime);store.initialize(r)
            owner=Collector(watch,runtime)
            try:
                self.assertEqual(owner.desired(),["MES","COHR"])
                owner.select("MNQ")
                self.assertEqual(owner.desired(),["MES","COHR"])
                self.assertEqual(list(owner.multi.worker.desired),[101])
                with self.assertRaises(ValueError):owner.set_enabled("COHR",False)
                store.update(0,lambda x:x.set_primary("COHR",False).set_primary("MNQ",True))
                owner.multi.reload()
                self.assertEqual(owner.desired(),["MES","MNQ"])
                self.assertEqual(list(owner.multi.worker.desired),[101])
            finally:owner.close()

    def test_connectivity_clears_freshness(self):
        with tempfile.TemporaryDirectory() as tmp:
            db=sqlite3.connect(":memory:")
            try:
                o=SimpleNamespace(runtime=Path(tmp),db=db,reconnect_required=False,port_blocked=False,ib=None)
                m=MultiTickerImport(o,Registry.defaults())
                m.worker.updated[101]=123
                m.connectivity(1100)
                self.assertFalse(m.worker.updated)
                self.assertFalse(m.worker.accept_updates)
                m.connectivity(1102)
                self.assertTrue(m.worker.accept_updates)
                self.assertFalse(m.worker.updated)
            finally:db.close()

    def test_fault_evidence_survives_restart(self):
        from .multi_ticker_import import CANDLE_HOLD
        with tempfile.TemporaryDirectory() as tmp:
            db=sqlite3.connect(":memory:")
            try:
                o=SimpleNamespace(runtime=Path(tmp),db=db)
                m=MultiTickerImport(o,Registry.defaults())
                m.worker.write_fault=True
                m.persist_fault()
                self.assertTrue((o.runtime/CANDLE_HOLD).is_file())
                with self.assertRaises(RuntimeError):MultiTickerImport(o,Registry.defaults())
            finally:db.close()

    async def test_history_connection_failure_does_not_restart_ticks(self):
        with tempfile.TemporaryDirectory() as tmp:
            db=sqlite3.connect(":memory:")
            try:
                o=SimpleNamespace(runtime=Path(tmp),db=db,reconnect_required=False)
                r=Registry.defaults().add_secondary(QualifiedStock("NVDA",101,"NASDAQ","0.01"))
                m=MultiTickerImport(o,r)
                async def fail():raise ConnectionError("fixture")
                s=SimpleNamespace(allowed=lambda:True,delay=lambda:0,ensure=fail)
                self.assertTrue(await m.step(s))
                self.assertFalse(o.reconnect_required)
            finally:db.close()

    async def test_uncertain_start_cancellation_requires_reconnect(self):
        import asyncio
        with tempfile.TemporaryDirectory() as tmp:
            db=sqlite3.connect(":memory:")
            try:
                o=SimpleNamespace(runtime=Path(tmp),db=db,reconnect_required=False)
                r=Registry.defaults().add_secondary(QualifiedStock("NVDA",101,"NASDAQ","0.01"))
                m=MultiTickerImport(o,r)
                async def yes():return True
                async def cancelled(operation):raise asyncio.CancelledError()
                s=SimpleNamespace(allowed=lambda:True,delay=lambda:0,ensure=yes,external_request=cancelled)
                with self.assertRaises(asyncio.CancelledError):await m.step(s)
                self.assertTrue(o.reconnect_required)
            finally:db.close()

    def test_setup_commands_capacity_and_removal_guard(self):
        with tempfile.TemporaryDirectory() as tmp:
            db=sqlite3.connect(":memory:")
            try:
                o=SimpleNamespace(runtime=Path(tmp),db=db,limit=2,selected="MES",apply_watchlist=lambda *args:None)
                r=Registry.defaults()
                RegistryStore(o.runtime).initialize(r)
                m=MultiTickerImport(o,r)
                for s in ("NVDA","AMD","AAPL","SPY","QQQ"):
                    m.command(dict(action="add",revision=0,symbol=s))
                m.command(dict(action="add",revision=0,symbol="NVDA"))
                self.assertEqual(len(m.add_jobs),5)
                with self.assertRaises(ValueError):m.command(dict(action="add",revision=0,symbol="TSLA"))
                with self.assertRaises(ValueError):m.command(dict(action="remove",revision=0,symbol="NVDA"))
                with self.assertRaises(ValueError):m.command(dict(action="primary",revision=0,symbol="MNQ",enabled=True))
                m.command(dict(action="primary",revision=0,symbol="COHR",enabled=False))
                self.assertEqual(m.registry.desired_ticks(),("MES",))
                with self.assertRaises(ValueError):m.command(dict(action="primary",revision=0,symbol="MNQ",enabled=True))
            finally:db.close()

    def test_backfill_status_distinguishes_worker_and_queue(self):
        with tempfile.TemporaryDirectory() as tmp:
            db=sqlite3.connect(":memory:")
            try:
                now=clock("2026-12-09",10)
                o=SimpleNamespace(runtime=Path(tmp),db=db,state="CONNECTED",gap_task=None)
                r=Registry.defaults().add_secondary(QualifiedStock("NVDA",101,"NASDAQ","0.01"))
                m=MultiTickerImport(o,r,clock_fn=lambda:now)
                self.assertEqual(m.backfill_status(101)["status"],"WORKER STOPPED")
                o.gap_task=SimpleNamespace(done=lambda:False)
                self.assertEqual(m.backfill_status(101)["status"],"WAITING FOR CALENDAR")
                m.calendar[101]=("2026-12-09",[("2026-12-09",now-120,now+60)],m.mono())
                m._plan(101)
                self.assertEqual(m.backfill_status(101),dict(status="QUEUED",windows=1))
                m.worker.recovery_key=101
                self.assertEqual(m.backfill_status(101)["status"],"RUNNING")
                m.worker.recovery_key=None
                for w in m.worker.windows:m.worker.retry[w]=m.mono()+60
                self.assertEqual(m.backfill_status(101)["status"],"RETRY WAIT")
                m.worker.windows.clear()
                self.assertEqual(m.backfill_status(101)["status"],"NO QUEUED GAPS")
                m.worker.write_fault=True
                self.assertEqual(m.backfill_status(101)["status"],"BLOCKED")
            finally:db.close()

    def test_watchlist_freshness_requires_current_active_stream(self):
        with tempfile.TemporaryDirectory() as tmp:
            db=sqlite3.connect(":memory:")
            try:
                now=clock("2026-12-09",10)
                o=SimpleNamespace(runtime=Path(tmp),db=db,state="CONNECTED")
                r=Registry.defaults().add_secondary(QualifiedStock("NVDA",101,"NASDAQ","0.01"))
                m=MultiTickerImport(o,r)
                m.plans[101]={"open":True}
                m.worker.updated[101]=now
                m.worker.developing[101]=SimpleNamespace(ts=now)
                self.assertEqual(m.secondary_status(101,now),"SUBSCRIBING")
                m.worker.active[101]=(None,None,r.secondary[0].instrument)
                self.assertEqual(m.secondary_status(101,now),"LIVE")
                m.worker.developing[101]=SimpleNamespace(ts=now-180)
                self.assertEqual(m.secondary_status(101,now),"WAITING / STALE")
                m.worker.developing[101]=SimpleNamespace(ts=now)
                m.paused=True
                self.assertEqual(m.secondary_status(101,now),"WAITING / STALE")
                m.paused=False;m.registry_error=True
                self.assertEqual(m.secondary_status(101,now),"ERROR / UNVERIFIED")
            finally:db.close()

    def test_primary_change_reference_exact_prior_close(self):
        with tempfile.TemporaryDirectory() as tmp:
            db=sqlite3.connect(":memory:")
            try:
                now=clock("2026-12-09",10)
                end=clock("2026-12-08",13)
                key="FUT:MES:123"
                o=SimpleNamespace(runtime=Path(tmp),db=db,
                    future_fill=SimpleNamespace(schedules={key:(0,[
                        ("2026-12-08",clock("2026-12-07",18),end),
                        ("2026-12-09",clock("2026-12-08",18),clock("2026-12-09",17))])}))
                m=MultiTickerImport(o,Registry.defaults())
                db.executescript("CREATE TABLE future_bars(storage_key TEXT,ts INTEGER,close REAL); CREATE TABLE reference_sessions(symbol TEXT,target_day TEXT,rth_end INTEGER); CREATE TABLE reference_bars(symbol TEXT,ts INTEGER,close REAL);")
                db.execute("INSERT INTO reference_sessions VALUES(?,?,?)",("COHR","2026-12-09",end))
                db.execute("INSERT INTO reference_bars VALUES(?,?,?)",("COHR",end-120,100))
                self.assertIsNone(m._primary_close("COHR","COHR",now))
                db.execute("INSERT INTO reference_bars VALUES(?,?,?)",("COHR",end-60,101))
                self.assertEqual(m._primary_close("COHR","COHR",now)[:2],(101,end))
                db.execute("INSERT INTO future_bars VALUES(?,?,?)",(key,end-60,6050))
                self.assertEqual(m._primary_close("MES",key,now)[:2],(6050,end))
                self.assertIsNone(m._primary_close("MES","FUT:MES:unresolved",now))
            finally:db.close()
