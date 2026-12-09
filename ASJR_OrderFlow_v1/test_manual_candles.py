"""Offline regression: no broker, no real runtime database."""
import asyncio
import importlib.util
from pathlib import Path
import sqlite3
import unittest
from unittest.mock import patch, AsyncMock
from datetime import datetime, timezone
from types import SimpleNamespace
from manual_candles import ManualCandles, safe_line, SCRIPT

spec=importlib.util.spec_from_file_location("manual_candle_script",SCRIPT)
repair=importlib.util.module_from_spec(spec)
spec.loader.exec_module(repair)

class ManualRepairTests(unittest.IsolatedAsyncioTestCase):
    async def test_missing_only_and_idempotent(self):
        db=sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.executescript("CREATE TABLE future_bars(storage_key TEXT,ts INTEGER,open REAL,high REAL,low REAL,close REAL,volume REAL,PRIMARY KEY(storage_key,ts));CREATE TABLE ticks(symbol TEXT,ts INTEGER,kind TEXT);")
        key="FUT:MES:123"
        db.execute("INSERT INTO future_bars VALUES(?,?,?,?,?,?,?)",(key,60,100,101,99,100,3))
        db.execute("INSERT INTO ticks VALUES(?,?,?)",(key,181,"trade"))
        bar=lambda t:SimpleNamespace(date=datetime.fromtimestamp(t,timezone.utc),open=100,high=102,low=99,close=101,volume=5,average=100)
        ib=SimpleNamespace(reqHistoricalDataAsync=AsyncMock(return_value=[bar(t) for t in (60,120,180,240)]))
        async def paced(call):return await call()
        with patch.object(repair,"guard"),patch.object(repair,"paced",paced):
            remaining=await repair.download(ib,db,"MES",None,key,"2026-12-09",60,240,"CME")
            self.assertEqual(remaining,0)
            self.assertEqual(db.execute("SELECT ts,close FROM future_bars ORDER BY ts").fetchall(),[(60,100.0),(120,101.0)])
            self.assertEqual(await repair.download(ib,db,"MES",None,key,"2026-12-09",60,240,"CME"),0)
            ib.reqHistoricalDataAsync.assert_awaited_once()
    async def test_duplicate_start_rejected_before_second_task(self):
        m=ManualCandles("/not-a-live-runtime")
        entered=asyncio.Event()
        release=asyncio.Event()
        async def job(collector):
            entered.set()
            await release.wait()
        collector=SimpleNamespace(ib=SimpleNamespace(isConnected=lambda:True))
        with patch.object(m,"available",return_value=True),patch("manual_candles.active",return_value=False),patch("manual_candles.GUARD.sample",return_value=""),patch.object(m,"run",side_effect=job) as run:
            m.start(collector)
            first=m.task
            try:
                with self.assertRaisesRegex(ValueError,"already running"):
                    m.start(collector)
                self.assertIs(m.task,first)
                await asyncio.wait_for(entered.wait(),1)
                with self.assertRaisesRegex(ValueError,"already running"):
                    m.start(collector)
                self.assertIs(m.task,first)
                run.assert_awaited_once_with(collector)
            finally:
                release.set()
                await first

    async def test_disabled(self):
        m=ManualCandles("/not-a-live-runtime",disabled=True)
        with self.assertRaisesRegex(ValueError,"unavailable"):
            m.start(None)
    async def test_sanitized_progress(self):
        self.assertIsNotNone(safe_line("2026-12-09 08:20:00 GMT RESULT MES 2026-12-09 CME valid_returned=2 new_rows=2"))
        self.assertIsNone(safe_line("raw account DU123456"))
        self.assertEqual(safe_line("2026-12-09 08:20:00 GMT FAILED MES 2026-12-09 CME RuntimeError account DU123456"),"FAILED MES 2026-12-09 CME RuntimeError")

if __name__=="__main__":unittest.main()
