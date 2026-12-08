import unittest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect
from preview import PreviewHub, AccountFeed, origin_allowed, register_preview
import asyncio


class FakeCollector:
    selected='MES'
    watchlist=['MES']
    calls=0
    fail=False
    def snapshot(self,symbol,minutes):
        self.calls+=1
        self.last_minutes=minutes
        if self.fail: raise RuntimeError('test')
        return dict(symbol=symbol,watchlist=list(self.watchlist),contract=symbol+'Z6',status='RECEIVING',bars=[dict(time=1700000000+i*300,open=100,high=102,low=99,close=101,volume=4,delta=2,footprint=[]) for i in range(310)])


def tape(c,symbol,limit):
    return dict(symbol=symbol,contract=symbol+'Z6',quote=None,trades=[])


class Tests(unittest.TestCase):
    def test_origin(self):
        self.assertTrue(origin_allowed({'host':'localhost:8765','origin':'http://localhost:8765'},None))
        self.assertFalse(origin_allowed({'host':'localhost:8765','origin':'https://evil.example'},None))
        self.assertTrue(origin_allowed({'host':'private.example.ts.net','origin':'https://private.example.ts.net'},'private.example.ts.net'))
        self.assertFalse(origin_allowed({'host':'private.example.ts.net'},'private.example.ts.net'))
    def test_shared_and_bounded(self):
        c=FakeCollector();h=PreviewHub(tape)
        a=h.sample(c,0);b=h.sample(c,1)
        self.assertIs(a,b);self.assertEqual(c.calls,1)
        self.assertEqual(len(a['data']['bars']),310)
        self.assertEqual(sum('footprint' in bar for bar in a['data']['bars']),310)
        self.assertGreater(h.health()['payload_bytes'],0)
    def test_failure_recovery(self):
        c=FakeCollector();h=PreviewHub(tape);first=h.sample(c,0)
        c.fail=True;self.assertIs(h.sample(c,2),first);self.assertEqual(h.health()['status'],'DEGRADED')
        c.fail=False;self.assertEqual(h.sample(c,4)['revision'],2);self.assertEqual(h.health()['status'],'READY');self.assertEqual(h.latest['type'],'snapshot')
    def test_fast_refresh_adapts_and_unchanged_is_heartbeat(self):
        c=FakeCollector();h=PreviewHub(tape)
        first=h.sample(c,0,fast=True)
        self.assertGreaterEqual(h.next_interval,.25)
        self.assertIs(h.sample(c,20,fast=True),first)
        self.assertEqual(h.revision,1)
        self.assertEqual(c.calls,2)
        c.fail=True;h.sample(c,40,fast=True)
        self.assertGreaterEqual(h.next_interval,2)
    def test_upstream_error_not_ready(self):
        c=FakeCollector(); original=c.snapshot
        def stale(symbol, minutes):
            return dict(original(symbol,minutes),status='ERROR',error='IBKR 10189')
        c.snapshot=stale
        h=PreviewHub(tape);p=h.sample(c,0)
        self.assertEqual(p['data']['source_error_code'],'10189')
        self.assertEqual(h.health()['status'],'DEGRADED')
    def test_symbol_switch_bypasses_cache(self):
        c=FakeCollector();c.watchlist=['MES','MNQ'];h=PreviewHub(tape)
        h.sample(c,0);c.selected='MNQ'
        self.assertEqual(h.sample(c,.5)['data']['symbol'],'MNQ')
    def test_timeframes(self):
        c=FakeCollector()
        for m in (1, 5, 15, 60, 240):
            packet=PreviewHub(tape, minutes=m).sample(c,0)
            self.assertEqual(packet['data']['timeframe'],m)
            self.assertEqual(c.last_minutes,m)
            self.assertEqual(packet['data']['watchlist'],['MES'])
        with self.assertRaises(ValueError): PreviewHub(tape,minutes=2)
    def test_routes(self):
        app=FastAPI();app.state.collector=FakeCollector();register_preview(app,None,tape)
        with TestClient(app,base_url='http://localhost:8765') as c:
            self.assertEqual(c.get('/static/mckv2.html').status_code,200)
            release=c.get('/api/v2/version')
            self.assertEqual(release.status_code,200)
            self.assertEqual(release.headers['cache-control'],'no-store')
            self.assertEqual(release.json()['version'],__import__('pathlib').Path(__file__).with_name('RELEASE_VERSION').read_text().strip())
            self.assertIn('V'+release.json()['version'],c.get('/static/mckv2.html').text)
            self.assertEqual(c.get('/api/v2/health').json()['release'],release.json())
            self.assertEqual(c.get('/mckv2-assets/app.js').status_code,200)
            self.assertEqual(c.get('/api/v2/health').json()['status'],'IDLE')
            with self.assertRaises(WebSocketDisconnect):
                with c.websocket_connect('ws://localhost:8765/api/v2/stream',headers={'origin':'https://evil.example'}): pass
            with self.assertRaises(WebSocketDisconnect):
                with c.websocket_connect('ws://localhost:8765/api/v2/stream?minutes=2',headers={'origin':'http://localhost:8765'}): pass
            with c.websocket_connect('ws://localhost:8765/api/v2/stream?minutes=15',headers={'origin':'http://localhost:8765'}) as ws:
                packet=ws.receive_json()['data']
                self.assertEqual(packet['contract'],'MESZ6')
                self.assertEqual(packet['timeframe'],15)
                ws.send_text('submit')
                with self.assertRaises(WebSocketDisconnect):ws.receive_json()

class AccountTests(unittest.IsolatedAsyncioTestCase):
    async def test_single_read_and_invalidation(self):
        class Owner:
            enabled=True
            calls=0
            async def get(self,symbol):
                self.calls+=1
                await asyncio.sleep(0)
                return dict(connected=True,symbol=symbol,mode='PAPER')
        owner=Owner();feed=AccountFeed()
        self.assertIsNone(feed.sample(owner,'MES',True)['state'])
        feed.sample(owner,'MES',True)
        await feed.task
        self.assertEqual(feed.sample(owner,'MES',True)['state']['symbol'],'MES')
        self.assertEqual(owner.calls,1)
        feed.invalidate()
        feed.sample(owner,'MES',True)
        feed.invalidate()
        await feed.task
        self.assertIsNone(feed.sample(owner,'MNQ',True)['state'])
        await feed.task
        self.assertEqual(feed.sample(owner,'MNQ',True)['state']['symbol'],'MNQ')
    async def test_disabled_owner_does_not_connect(self):
        feed=AccountFeed()
        self.assertIsNone(feed.sample(None,'MES',True)['state'])
        self.assertIsNone(feed.task)

if __name__=='__main__':unittest.main()
