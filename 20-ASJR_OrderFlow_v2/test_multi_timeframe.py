import unittest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect
from preview import requested_frames, register_preview
from test_preview import FakeCollector, tape

ORIGIN={'origin':'http://localhost:8765'}

class Tests(unittest.TestCase):
    def test_frames(self):
        self.assertEqual(requested_frames({}), (5,))
        self.assertEqual(requested_frames({'minutes':'15'}),(15,))
        self.assertEqual(requested_frames({'frames':'5,15,60'}),(5,15,60))
        self.assertEqual(requested_frames({'frames':'5,1440,10080'}),(5,1440,10080))
        for p in ({'frames':'5,5'},{'frames':'5,15,60,240'},{'frames':'2'},
                  {'frames':''},{'frames':'5','minutes':'5'}):
            with self.subTest(p=p), self.assertRaises(ValueError):
                requested_frames(p)

    def test_one_socket_three_frames_and_shared_tape(self):
        app=FastAPI();collector=FakeCollector();collector.calls=0
        app.state.collector=collector
        calls=[]
        def counted(c,symbol,limit):
            calls.append(symbol)
            return tape(c,symbol,limit)
        register_preview(app,None,counted)
        with TestClient(app,base_url='http://localhost:8765') as c:
            with c.websocket_connect('ws://localhost:8765/api/v2/stream?frames=5,15,60',headers=ORIGIN) as ws:
                msgs=[ws.receive_json() for _ in range(3)]
                self.assertEqual([m['timeframe'] for m in msgs],[5,15,60])
                self.assertEqual([m['data']['timeframe'] for m in msgs],[5,15,60])
                self.assertTrue(all(m['type']=='snapshot' for m in msgs))
                self.assertEqual(collector.calls,3)
                self.assertEqual(calls,['MES'])
                self.assertEqual(c.get('/api/v2/health').json()['clients'],1)
                self.assertEqual(c.get('/api/v2/health').json()['timeframe_subscriptions'],3)
                ws.send_text('submit')
                with self.assertRaises(WebSocketDisconnect):ws.receive_json()
            self.assertEqual(c.get('/api/v2/health').json()['clients'],0)

    def test_windowed_workspace_preserves_market_only_compatibility(self):
        app=FastAPI();app.state.collector=FakeCollector();register_preview(app,None,tape)
        with TestClient(app,base_url='http://localhost:8765') as c:
            with c.websocket_connect('ws://localhost:8765/api/v2/stream?frames=5&account=1&history=500',headers=ORIGIN) as ws:
                first,account=ws.receive_json(),ws.receive_json()
                self.assertEqual(first["data"]["history_shown"],310)
                self.assertEqual(account["type"],"account")
            with self.assertRaises(WebSocketDisconnect):
                with c.websocket_connect('ws://localhost:8765/api/v2/stream?frames=5&account=1&history=501',headers=ORIGIN):pass
            with c.websocket_connect('ws://localhost:8765/api/v2/stream?minutes=5',headers=ORIGIN) as ws:
                self.assertNotIn("history_shown",ws.receive_json()["data"])
    def test_support_frame_failure_isolated(self):
        app=FastAPI();collector=FakeCollector();original=collector.snapshot
        def snapshot(symbol,minutes):
            if minutes==15:raise RuntimeError('fixture')
            return original(symbol,minutes)
        collector.snapshot=snapshot;app.state.collector=collector
        register_preview(app,None,tape)
        with TestClient(app,base_url='http://localhost:8765') as c:
            with c.websocket_connect('ws://localhost:8765/api/v2/stream?frames=5,15',headers=ORIGIN) as ws:
                first,second=ws.receive_json(),ws.receive_json()
                self.assertEqual((first['timeframe'],first['type']),(5,'snapshot'))
                self.assertEqual((second['timeframe'],second['type']),(15,'waiting'))
            with self.assertRaises(WebSocketDisconnect):
                with c.websocket_connect('ws://localhost:8765/api/v2/stream?frames=5,5',headers=ORIGIN):pass

if __name__=='__main__':unittest.main()
