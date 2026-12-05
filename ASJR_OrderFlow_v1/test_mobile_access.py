"""No broker connection: check actual ASGI host and origin gates."""
import asyncio
import json
import tempfile
import unittest
from pathlib import Path
from server import make_app

HOST="example-device.tail123456.ts.net"

class FakeCollector:
    selected="COHR"
    def select(self,symbol):self.selected=symbol
    def desired(self):return [self.selected]
    def watchlist_state(self):return {"watchlist":["COHR"],"selected":self.selected}
    def set_enabled(self,symbol,enabled):return {"symbol":symbol,"enabled":enabled}

async def request(app,host,path="/api/watchlist",origin=None,payload=None):
    headers=[(b"host",host.encode())]
    if origin is not None:headers.append((b"origin",origin.encode()))
    data=b""
    if payload is not None:
        data=json.dumps(payload).encode()
        headers.append((b"content-type",b"application/json"))
    scope={"type":"http","asgi":{"version":"3.0"},"http_version":"1.1","method":"POST" if payload is not None else "GET",
           "scheme":"http","path":path,"raw_path":path.encode(),"query_string":b"","root_path":"",
           "headers":headers,"client":("127.0.0.1",1234),"server":("127.0.0.1",8765)}
    messages=[]
    async def receive():return {"type":"http.request","body":data,"more_body":False}
    async def send(message):messages.append(message)
    await app(scope,receive,send)
    return next(m["status"] for m in messages if m["type"]=="http.response.start")

class MobileAccessTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.live=self.root/"live";self.live.mkdir()
        self.config=self.root/"mobile_https_host"

    def app(self,demo=False):
        app=make_app(self.live/"TodayWatchlist.csv",self.live,demo)
        app.state.collector=FakeCollector()
        return app

    def check(self,app,host,status,**kwargs):
        self.assertEqual(asyncio.run(request(app,host,**kwargs)),status)

    def test_default_loopback_only(self):
        self.check(self.app(),"localhost:8765",200)
        self.check(self.app(),HOST,400)

    def test_exact_configured_host_and_origin(self):
        self.config.write_text(HOST+"\n",encoding="ascii")
        app=self.app()
        self.check(app,HOST,200)
        self.check(app,"another.tail123456.ts.net",400)
        self.check(app,HOST+".example.com",400)
        for path,payload in [("/api/select",{"symbol":"COHR"}),("/api/watchlist",{"symbol":"COHR","enabled":True})]:
            self.check(app,HOST,200,path=path,origin="https://"+HOST,payload=payload)
            self.check(app,HOST+":443",200,path=path,origin="https://"+HOST,payload=payload)
            self.check(app,HOST,403,path=path,origin="http://"+HOST,payload=payload)
            self.check(app,HOST,403,path=path,origin="https://evil.example",payload=payload)
            self.check(app,HOST,403,path=path,payload=payload)
            self.check(app,"localhost:8765",200,path=path,origin="http://localhost:8765",payload=payload)
            self.check(app,"127.0.0.1:8765",200,path=path,origin="http://127.0.0.1:8765",payload=payload)

    def test_no_wildcard_or_demo_exposure(self):
        self.config.write_text("*.ts.net",encoding="ascii")
        with self.assertRaises(ValueError):self.app()
        self.config.write_text(HOST,encoding="ascii")
        self.check(self.app(demo=True),HOST,400)

    def test_activity_private_host(self):
        self.check(self.app(),"localhost:8765",200,path="/api/visual/activity")
        self.check(self.app(),HOST,400,path="/api/visual/activity")

    def test_application_health_route(self):
        app=self.app()
        self.check(app,"localhost:8765",200,path="/api/visual/activity")
        self.assertIn("application",__import__("activity_events").TABS)
