import unittest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect
from preview import PreviewHub, origin_allowed, register_preview


class FakeCollector:
    selected='MES'
    watchlist=['MES']
    calls=0
    fail=False
    def snapshot(self,symbol,minutes):
        self.calls+=1
        if self.fail: raise RuntimeError('test')
        return dict(symbol=symbol,contract='MESZ6',status='RECEIVING',bars=[dict(time=1700000000+i*300,open=100,high=102,low=99,close=101,volume=4,delta=2,footprint=[]) for i in range(310)])


def tape(c,symbol,limit):
    return dict(symbol=symbol,quote=None,trades=[])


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
        self.assertEqual(len(a['data']['bars']),300)
        self.assertEqual(sum('footprint' in bar for bar in a['data']['bars']),30)
    def test_failure_recovery(self):
        c=FakeCollector();h=PreviewHub(tape);first=h.sample(c,0)
        c.fail=True;self.assertIs(h.sample(c,2),first);self.assertEqual(h.health()['status'],'DEGRADED')
        c.fail=False;self.assertEqual(h.sample(c,4)['revision'],2);self.assertEqual(h.health()['status'],'READY')
    def test_routes(self):
        app=FastAPI();app.state.collector=FakeCollector();register_preview(app,None,tape)
        with TestClient(app,base_url='http://localhost:8765') as c:
            self.assertEqual(c.get('/static/mckv2.html').status_code,200)
            self.assertEqual(c.get('/mckv2-assets/app.js').status_code,200)
            self.assertEqual(c.get('/api/v2/health').json()['status'],'IDLE')
            with self.assertRaises(WebSocketDisconnect):
                with c.websocket_connect('ws://localhost:8765/api/v2/stream',headers={'origin':'https://evil.example'}): pass
            with c.websocket_connect('ws://localhost:8765/api/v2/stream',headers={'origin':'http://localhost:8765'}) as ws:
                self.assertEqual(ws.receive_json()['data']['contract'],'MESZ6')
                ws.send_text('submit')
                with self.assertRaises(WebSocketDisconnect):ws.receive_json()

if __name__=='__main__':unittest.main()
