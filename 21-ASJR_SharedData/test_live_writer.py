"""Real SQLite WAL fixtures for candidate live persistence; no IBKR requests."""
import asyncio
import sqlite3
import tempfile
import time
import unittest
from pathlib import Path
from .live_writer import LiveTickWriter, WriterFault
from .collector import Collector

class LiveWriterTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root=Path(self.tmp.name)
        watch=root/"watch.csv";watch.write_text("ticker,enabled,futures\nCOHR,1,0\n")
        self.c=Collector(watch,root/"runtime",demo=True)
        self.addCleanup(self.c.db.close)
        self.path=self.c.runtime/"ticks.sqlite"

    def row(self,ts=100,price=100):
        return (self.c.run_id,"COHR","trade",ts,time.time(),price,1,None,None,None,None,"unknown","","")

    def writer(self,**kw):
        w=LiveTickWriter(self.path,**kw)
        w.start()
        self.addCleanup(self.stop,w)
        return w

    def stop(self,w):
        try:w.close()
        except WriterFault:pass

    def test_fifo_and_identical_prints(self):
        w=self.writer(batch_size=4)
        rows=[self.row(100,100),self.row(100,100),self.row(99,101),self.row(101,102)]
        for r in rows:w.enqueue(r)
        w.close()
        self.assertEqual(self.c.db.execute("SELECT ts,price FROM ticks ORDER BY id").fetchall(),[(r[3],r[5]) for r in rows])
        self.assertEqual(w.metrics()["committed"],4)
        self.assertFalse(w.marker.exists())

    def test_shutdown_drains_partial_batch(self):
        w=self.writer(batch_size=32,interval=.25)
        for i in range(7):w.enqueue(self.row(i))
        w.close()
        self.assertEqual(w.metrics()["pending"],0)
        self.assertEqual(self.c.db.execute("SELECT count(*) FROM ticks").fetchone()[0],7)

    def test_overflow_fails_and_retains_marker(self):
        w=self.writer(capacity=2,batch_size=2,interval=.25)
        self.c.db.execute("BEGIN IMMEDIATE")
        try:
            w.enqueue(self.row());w.enqueue(self.row())
            with self.assertRaises(WriterFault):w.enqueue(self.row())
            self.assertEqual(w.metrics()["rejected"],1)
            self.assertEqual(w.metrics()["pending"],2)
        finally:self.c.db.rollback()
        with self.assertRaises(WriterFault):w.close()
        self.assertTrue(w.marker.exists())
        self.assertEqual(w.metrics()["committed"],2)

    def test_failed_batch_atomic_rollback(self):
        self.c.db.execute("CREATE TRIGGER reject_price BEFORE INSERT ON ticks WHEN NEW.price=999 BEGIN SELECT RAISE(ABORT,'fixture'); END")
        self.c.db.commit()
        w=self.writer(batch_size=2,interval=.25)
        w.enqueue(self.row());w.enqueue(self.row(price=999))
        with self.assertRaises(WriterFault):w.close()
        self.assertEqual(self.c.db.execute("SELECT count(*) FROM ticks").fetchone()[0],0)
        self.assertEqual(w.metrics()["committed"],0)
        self.assertTrue(w.marker.exists())
        with self.assertRaises(WriterFault):LiveTickWriter(self.path).start()

    def test_history_transaction_remains_atomic(self):
        w=self.writer(batch_size=2)
        self.c.db.execute("CREATE TABLE fixture_history(n INT)")
        self.c.db.commit()
        self.c.db.execute("BEGIN IMMEDIATE")
        self.c.db.execute("INSERT INTO fixture_history VALUES(1)")
        w.enqueue(self.row());w.enqueue(self.row())
        self.c.db.rollback()
        w.close()
        self.assertEqual(self.c.db.execute("SELECT count(*) FROM fixture_history").fetchone()[0],0)
        self.assertEqual(self.c.db.execute("SELECT count(*) FROM ticks").fetchone()[0],2)

    def test_collector_flow_and_persistence(self):
        w=self.writer();self.c.live_writer=w
        self.c.quote("COHR",100,99,100,10,10)
        self.c.trade("COHR",100,100,1)
        self.c.trade("COHR",100,100,1)
        self.assertEqual(self.c.flow("COHR").trades,2)
        w.close()
        self.assertEqual(self.c.db.execute("SELECT kind,side FROM ticks ORDER BY id").fetchall(),[("quote",None),("trade","buy"),("trade","buy")])

    def test_unclean_marker_blocks_start(self):
        w=LiveTickWriter(self.path);w.marker.touch()
        with self.assertRaises(WriterFault):w.start()
        self.assertTrue(w.marker.exists())

    def test_demo_run_cancellation_drains(self):
        async def run():
            task=asyncio.create_task(self.c.run())
            await asyncio.sleep(.03)
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):await task
        asyncio.run(run())
        self.assertGreater(self.c.import_metrics()["committed"],0)
        self.assertEqual(self.c.import_metrics()["pending"],0)
        self.assertFalse(self.c.live_writer.marker.exists())

if __name__=="__main__":unittest.main()
