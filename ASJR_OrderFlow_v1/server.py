"""Loopback-only read-only web application. Access through SSH tunnel."""
import argparse
import asyncio
from contextlib import asynccontextmanager, suppress
import logging
import os
from pathlib import Path
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware
from collector import Collector, ROOT

def make_app(watchlist, runtime, demo):
    @asynccontextmanager
    async def lifespan(app):
        # ib_insync 0.9.86 uses the event-loop policy to obtain its loop.
        asyncio.set_event_loop(asyncio.get_running_loop())
        c=Collector(watchlist,runtime,demo)
        app.state.collector=c
        task=asyncio.create_task(c.run())
        try:
            yield
        finally:
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task
            c.close()

    app=FastAPI(lifespan=lifespan,docs_url=None,redoc_url=None,openapi_url=None)
    app.add_middleware(TrustedHostMiddleware,allowed_hosts=["localhost","127.0.0.1"])
    app.mount("/static",StaticFiles(directory=ROOT/"web"),name="static")

    @app.get("/")
    async def home():
        return FileResponse(ROOT/"web"/"index.html",headers={"Cache-Control":"no-store"})

    @app.get("/api/state")
    async def state(request:Request,symbol:str="",minutes:int=5):
        c=request.app.state.collector
        if minutes not in (1,5,15):
            raise HTTPException(400,"Invalid timeframe")
        try:
            return c.snapshot(symbol or c.selected,minutes)
        except ValueError as exc:
            raise HTTPException(400,str(exc))

    @app.post("/api/select")
    async def select(request:Request):
        # No public access, no CORS. Explicit same-origin guard for state change.
        expected="http://"+request.headers.get("host","")
        if request.headers.get("origin")!=expected:
            raise HTTPException(403,"Same-origin browser required")
        if not request.headers.get("content-type","").startswith("application/json"):
            raise HTTPException(415,"JSON required")
        payload=await request.json()
        if not isinstance(payload,dict) or not isinstance(payload.get("symbol"),str):
            raise HTTPException(400,"Symbol required")
        c=request.app.state.collector
        try:
            c.select(payload["symbol"].strip().upper())
        except ValueError as exc:
            raise HTTPException(400,str(exc))
        return {"selected":c.selected,"desired":c.desired()}
    @app.get("/api/watchlist")
    async def get_watchlist(request:Request):
        return request.app.state.collector.watchlist_state()

    @app.post("/api/watchlist")
    async def add_watchlist_ticker(request:Request):
        expected="http://"+request.headers.get("host","")
        if request.headers.get("origin")!=expected:
            raise HTTPException(403,"Same-origin browser required")
        if not request.headers.get("content-type","").startswith("application/json"):
            raise HTTPException(415,"JSON required")
        try:
            payload=await request.json()
        except ValueError:
            raise HTTPException(400,"Invalid JSON")
        if not isinstance(payload,dict) or not isinstance(payload.get("symbol"),str):
            raise HTTPException(400,"Ticker required")
        c=request.app.state.collector
        try:
            if "enabled" in payload:
                if type(payload["enabled"]) is not bool:
                    raise ValueError("Enabled must be true or false")
                return c.set_enabled(payload["symbol"],payload["enabled"])
            c.add_ticker(payload["symbol"],payload.get("futures",False))
        except ValueError as exc:
            raise HTTPException(400,str(exc))
        except OSError:
            logging.getLogger("orderflow").exception("Watchlist write failed")
            raise HTTPException(500,"Could not save watchlist")
        return c.watchlist_state()

    return app

if __name__=="__main__":
    import uvicorn
    p=argparse.ArgumentParser()
    p.add_argument("--watchlist",default=None,help="Override private runtime watchlist CSV")
    p.add_argument("--runtime",default=os.getenv("OF_RUNTIME","/root/trading/ASJR_OrderFlow_runtime"))
    p.add_argument("--port",type=int,default=8765)
    p.add_argument("--demo",action="store_true",help="Synthetic data only, separate database")
    args=p.parse_args()
    logging.basicConfig(level=logging.INFO,format="%(asctime)s %(levelname)s %(name)s %(message)s")
    runtime=Path(args.runtime)/("demo" if args.demo else "live")
    runtime.mkdir(parents=True,exist_ok=True,mode=0o700)
    watchlist=Path(args.watchlist) if args.watchlist else runtime/"TodayWatchlist.csv"
    if args.watchlist is None and not watchlist.exists():
        # Seed once from the currently deployed CSV; future Git pulls do not reset it.
        try:
            with watchlist.open("x",encoding="utf-8") as f:
                f.write((ROOT/"TodayWatchlist.csv").read_text(encoding="utf-8-sig"))
        except FileExistsError:
            pass
    uvicorn.run(make_app(watchlist,runtime,args.demo),host="127.0.0.1",port=args.port,workers=1,loop="asyncio")
