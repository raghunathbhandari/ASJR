"""Real ASGI route tests; fake collector and execution owner; no IBKR/network."""
import unittest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from preview import register_preview
from test_preview import FakeCollector, tape
from test_execution_guard import BASE, Owner

ORIGIN = {'origin': 'http://localhost:8765'}

class Collector(FakeCollector):
    demo = False
    selected = 'MES'
    watchlist = ['MES', 'MNQ']
    value = 101
    def snapshot(self, symbol, minutes):
        s = super().snapshot(symbol, minutes)
        s.update(age=1, demo=False, day='2026-12-08')
        s['bars'][-1]['close'] = self.value
        return s

class Tests(unittest.TestCase):
    def setUp(self):
        self.app=FastAPI()
        self.app.state.collector=Collector()
        self.app.state.visual=Owner()
        self.enabled=False
        register_preview(self.app,None,tape,lambda:self.enabled)
        self.client=TestClient(self.app,base_url='http://localhost:8765')
        self.client.__enter__()
        self.addCleanup(self.client.__exit__,None,None,None)

    def order(self, data=BASE, headers=ORIGIN):
        return self.client.post('/api/v2/paper/order',json=data,headers=headers)

    def test_disabled_by_default(self):
        self.assertEqual(self.client.get('/api/v2/paper/capability').json(),dict(enabled=False,mode='PAPER',mes_quantity=1))
        self.assertEqual(self.order().status_code,403)
        self.assertEqual(self.app.state.visual.calls,[])

    def test_origin_and_json(self):
        self.enabled=True
        self.assertEqual(self.order(headers={'origin':'https://evil.example'}).status_code,403)
        self.assertEqual(self.client.post('/api/v2/paper/order',content='{}',headers=ORIGIN).status_code,415)
        self.assertEqual(self.client.post('/api/v2/paper/order',content='{',headers={**ORIGIN,'content-type':'application/json'}).status_code,400)
        self.assertEqual(self.app.state.visual.calls,[])

    def test_quantity_and_confirmation(self):
        self.enabled=True
        self.assertEqual(self.order(dict(BASE,quantity=2)).status_code,409)
        self.assertEqual(self.order(dict(BASE,confirmed=False)).status_code,409)
        self.assertEqual(self.app.state.visual.calls,[])

    def test_paper_delegate_pending(self):
        self.enabled=True
        self.assertTrue(self.client.get('/api/v2/paper/capability').json()['enabled'])
        response=self.order()
        self.assertEqual(response.status_code,200,response.text)
        self.assertEqual(response.json()['outcome'],'pending')
        self.assertEqual(self.app.state.visual.calls,[BASE])

    def test_failure_never_retries(self):
        self.enabled=True
        owner=self.app.state.visual
        async def fail(data):
            owner.calls.append(data)
            raise TimeoutError('private error text')
        owner.command=fail
        r=self.order()
        self.assertEqual(r.status_code,503)
        self.assertNotIn('private error text',r.text)
        self.assertEqual(owner.calls,[BASE])

    def test_trading_mode_validation_boundary(self):
        status=self.client.get('/api/v2/trading-mode').json()
        self.assertFalse(status['live_enabled'])
        path='/api/v2/trading-mode/validate'
        self.assertEqual(self.client.post(path,json={'mode':'LIVE'},headers={'origin':'https://evil.example'}).status_code,403)
        self.assertEqual(self.client.post(path,json={'mode':'LIVE','activate':True},headers=ORIGIN).status_code,400)
        self.assertEqual(self.client.post(path,json={'mode':'other'},headers=ORIGIN).status_code,400)
        paper=self.client.post(path,json={'mode':'PAPER'},headers=ORIGIN).json()
        self.assertFalse(paper['valid'])
        live=self.client.post(path,json={'mode':'LIVE'},headers=ORIGIN).json()
        self.assertFalse(live['switch_ready'])
        self.assertFalse(live['live_enabled'])
        self.assertEqual(self.app.state.visual.calls,[])

    def test_stream_patch_wait_recover_reconnect(self):
        url='ws://localhost:8765/api/v2/stream?minutes=5'
        with self.client.websocket_connect(url,headers=ORIGIN) as ws:
            first=ws.receive_json()
            self.assertEqual(first['type'],'snapshot')
            self.app.state.collector.value=102
            second=ws.receive_json()
            self.assertEqual(second['type'],'patch')
            self.assertEqual(second['base_revision'],first['revision'])
            self.assertEqual(second['bars']['tail'][-1]['close'],102)
            self.app.state.collector.fail=True
            self.assertEqual(ws.receive_json()['type'],'waiting')
            self.app.state.collector.fail=False
            self.app.state.collector.value=103
            recovered=ws.receive_json()
            self.assertEqual(recovered['type'],'patch')
            self.assertEqual(recovered['bars']['tail'][-1]['close'],103)
        with self.client.websocket_connect(url,headers=ORIGIN) as ws:
            fresh=ws.receive_json()
            self.assertEqual(fresh['type'],'snapshot')
            self.assertEqual(fresh['data']['bars'][-1]['close'],103)
        self.assertEqual(self.client.get('/api/v2/health').json()['status'],'IDLE')
        self.assertEqual(self.app.state.visual.calls,[])

if __name__=='__main__':unittest.main()
