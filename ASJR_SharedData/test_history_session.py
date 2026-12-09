"""Persistent historical session fixtures; no real IBKR calls."""
import asyncio
import tempfile
import unittest
from pathlib import Path
from .history_session import HistorySession,HistoryDeferred

class Fake:
    def __init__(self):self.connected=False;self.calls=[];self.fail=None
    def isConnected(self):return self.connected
    async def connectAsync(self,*a,**kw):self.connected=True
    def disconnect(self):self.connected=False
    async def reqHistoricalTicksAsync(self,*a,**kw):
        self.calls.append(a)
        if self.fail:raise self.fail
        return [1]
    async def reqHistoricalDataAsync(self,*a,**kw):return [2]

class SessionTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name);self.now=1000.;self.ok=True;self.clients=[]
        def factory():
            f=Fake();self.clients.append(f);return f
        self.s=HistorySession(self.root,factory,lambda:self.ok,lambda:self.now)
        self.addCleanup(self.s.close)

    async def test_reuse_and_global_pacing(self):
        self.assertTrue(await self.s.ensure())
        self.assertEqual(await self.s.reqHistoricalTicksAsync(1,2,3,4,"BID_ASK"),[1])
        with self.assertRaises(HistoryDeferred):await self.s.reqHistoricalDataAsync()
        self.now+=25
        self.assertTrue(await self.s.ensure())
        self.assertEqual(await self.s.reqHistoricalDataAsync(),[2])
        self.assertEqual(len(self.clients),1)
        self.assertEqual(sum(w for _,w in self.s.requests),3)

    async def test_exclusive_lease(self):
        await self.s.ensure()
        other=HistorySession(self.root,Fake,clock=lambda:self.now)
        self.addCleanup(other.close)
        self.assertFalse(await other.ensure())
        self.s.close()
        self.assertTrue(await other.ensure())

    async def test_idle_and_reconnect(self):
        await self.s.ensure()
        self.now+=61;self.s.release_idle()
        self.assertFalse(self.s.metrics()["connected"])
        self.assertTrue(await self.s.ensure())
        self.assertEqual(len(self.clients),2)

    async def test_guard_blocks_request(self):
        await self.s.ensure();self.ok=False
        with self.assertRaises(HistoryDeferred):await self.s.reqHistoricalDataAsync()
        self.assertFalse(await self.s.ensure())
        self.assertEqual(self.s.calls,0)

    async def test_pacing_error_cooldown(self):
        await self.s.ensure();self.clients[0].fail=RuntimeError("Historical data pacing violation")
        with self.assertRaises(RuntimeError):await self.s.reqHistoricalTicksAsync()
        self.assertGreaterEqual(self.s.delay(),600)
        self.s.close()
        self.assertFalse(await self.s.ensure())

    async def test_cancel_disconnect_and_release(self):
        await self.s.ensure()
        async def hang(*a,**kw):await asyncio.sleep(10)
        self.clients[0].reqHistoricalDataAsync=hang
        task=asyncio.create_task(self.s.reqHistoricalDataAsync())
        await asyncio.sleep(0);task.cancel()
        with self.assertRaises(asyncio.CancelledError):await task
        self.assertFalse(self.s.metrics()["connected"])
        self.assertFalse(self.s.metrics()["lease_held"])
        self.assertGreater(self.s.delay(),0)

    async def test_pacing_survives_new_session(self):
        await self.s.ensure()
        await self.s.reqHistoricalDataAsync()
        self.s.close()
        other=HistorySession(self.root,Fake,clock=lambda:self.now)
        self.addCleanup(other.close)
        self.assertFalse(await other.ensure())
        self.assertGreater(other.delay(),590)
        self.assertFalse(other.metrics()["lease_held"])

    async def test_restart_keeps_remaining_pacing_after_owner_handover(self):
        import json
        import time
        from .history_session import pacing_deadline
        now=time.time()
        path=self.root/"shared_history_pacing.json"
        path.write_text(json.dumps(dict(format=1,owner="previous-owner",written=now-60,blocked_until=now+540)))
        path.chmod(0o600)
        self.assertFalse(await self.s.ensure())
        self.assertGreater(self.s.delay(),530)
        self.assertEqual(len(self.clients),0)
        self.assertEqual(pacing_deadline(self.root,required=True)[1],"previous-owner")

    async def test_history_response_invalidated_on_loss(self):
        await self.s.ensure()
        async def lost(*a,**kw):
            self.s.on_error(-1,1100,"fixture",None)
            return [2]
        self.clients[0].reqHistoricalDataAsync=lost
        with self.assertRaises(ConnectionError):await self.s.reqHistoricalDataAsync()
        self.assertFalse(self.s.metrics()["connected"])
        self.assertGreaterEqual(self.s.delay(),60)

    async def test_history_port_hold(self):
        await self.s.ensure()
        self.s.on_error(-1,1300,"fixture",None)
        self.assertTrue(self.s.blocked())
        self.assertFalse(await self.s.ensure())
        self.assertTrue((self.root/"shared_import_port_hold").exists())
        with self.assertRaises(HistoryDeferred):await self.s.reqHistoricalDataAsync()

    async def test_weighted_window(self):
        self.s.requests.extend((self.now-10,2) for _ in range(30))
        self.assertEqual(self.s.delay(),590)
        self.now+=600
        self.assertEqual(self.s.delay(),0)

if __name__=="__main__":unittest.main()
