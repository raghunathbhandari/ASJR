"""Loopback-only dashboard; SSH tunnel or explicitly configured private HTTPS proxy."""
import argparse
import asyncio
from contextlib import asynccontextmanager, suppress
import logging
import os
import re
from pathlib import Path
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, RedirectResponse
from institutional_data import captured_tape
from urllib.parse import urlencode
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware
from collector import Collector, ROOT
from visual_trading import VisualTrading
import paper_account
import transaction_report
from activity_events import ActivityEvents,TABS
from diagnostics import runtime_checks,report as diagnostic_report
from maintenance import schedule as maintenance_schedule
from manual_candles import ManualCandles
from recovery import resolve as resolve_issues,runtime_resolve
import time

def mobile_host(runtime, demo):
    # Keep the private hostname in operator-owned runtime, not the Git tree.
    if demo:
        return None
    path=Path(runtime).parent/"mobile_https_host"
    try:
        host=path.read_text(encoding="ascii").strip().lower()
    except FileNotFoundError:
        return None
    if not re.fullmatch(r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.){2,}ts\.net",host) or len(host)>253:
        raise ValueError("mobile_https_host must contain one exact Tailscale DNS hostname")
    return host

def require_browser_json(request, https_host):
    host=request.headers.get("host","")
    # Explicit HTTPS origin for the configured proxy hostname. Never trust
    # arbitrary forwarded host/proto headers or widen to all *.ts.net hosts.
    if https_host and host in (https_host,https_host+":443"):
        expected="https://"+https_host
    elif host.split(":",1)[0] in ("localhost","127.0.0.1"):
        expected="http://"+host
    else:
        expected=None
    if not expected or request.headers.get("origin")!=expected:
        raise HTTPException(403,"Same-origin browser required")
    if not request.headers.get("content-type","").startswith("application/json"):
        raise HTTPException(415,"JSON required")

def make_app(watchlist, runtime, demo, *, collector_factory=None, shared_read_only=False, shared_paper=False):
    https_host=mobile_host(runtime,demo)
    events=ActivityEvents()
    chart_health=dict(status="NOT CHECKED",last_success=None,requests=0,errors=0,latency_ms=None)
    diagnostic_lock=asyncio.Lock()
    runtime_lock=asyncio.Lock()
    resolve_lock=asyncio.Lock()
    runtime_resolve_lock=asyncio.Lock()
    manual_candles=ManualCandles(runtime,disabled=demo or shared_read_only or shared_paper)
    @asynccontextmanager
    async def lifespan(app):
        # ib_insync 0.9.86 uses the event-loop policy to obtain its loop.
        asyncio.set_event_loop(asyncio.get_running_loop())
        logger=logging.getLogger("orderflow")
        logger.addHandler(events)
        events.add("server","SYSTEM","START","Private dashboard started")
        c=(collector_factory or Collector)(watchlist,runtime,demo)
        app.state.collector=c
        app.state.visual=VisualTrading(c,runtime,demo or shared_read_only)
        task=asyncio.create_task(c.run())
        app.state.collector_task=task
        async def maintenance_log():
            previous=None
            while True:
                m=maintenance_schedule()
                if m["active"]!=previous:
                    detail=m["detail"]+(" | New imports paused" if m["active"] else " | Normal recovery enabled")
                    events.add("ibkr","SYSTEM","MAINTENANCE",detail)
                    events.add("health","SYSTEM","MAINTENANCE",detail)
                    logger.info("MAINTENANCE | %s",detail)
                    previous=m["active"]
                await asyncio.sleep(15)
        maintenance_task=asyncio.create_task(maintenance_log())
        events.add("application","SYSTEM","READY","Web application initialized")
        try:
            yield
        finally:
            await manual_candles.stop()
            maintenance_task.cancel()
            with suppress(asyncio.CancelledError):
                await maintenance_task
            task.cancel()
            try:
                with suppress(asyncio.CancelledError):
                    await task
            finally:
                try:app.state.visual.close()
                finally:
                    try:c.close()
                    finally:logger.removeHandler(events)

    app=FastAPI(lifespan=lifespan,docs_url=None,redoc_url=None,openapi_url=None)
    app.add_middleware(TrustedHostMiddleware,allowed_hosts=["localhost","127.0.0.1"]+([https_host] if https_host else []),www_redirect=False)
    # Optional additive V2 preview. Existing V1 routes and owners stay unchanged.
    # Register the exact new page before the legacy static mount. No background
    # tasks or broker calls until a V2 viewer opens its read-only stream.
    preview_path=ROOT.parent/"ASJR_OrderFlow_v2"/"preview.py"
    if preview_path.is_file() and (Path(runtime)/"enable_mckv2_preview").is_file():
        try:
            from importlib.util import spec_from_file_location, module_from_spec
            preview_spec=spec_from_file_location("asjr_mckv2_preview",preview_path)
            preview=module_from_spec(preview_spec)
            preview_spec.loader.exec_module(preview)
            preview.register_preview(app,https_host,captured_tape,
                execution_enabled=lambda: not shared_read_only and (Path(runtime)/'enable_mckv2_paper_execution').is_file())
        except Exception:
            logging.getLogger("orderflow").exception("V2 preview registration failed; V1 remains available")
    app.mount("/static",StaticFiles(directory=ROOT/"web"),name="static")

    @app.get("/")
    async def home(request:Request):
        # Explicit old view query retains legacy charts; normal landing is Visual Full.
        if request.query_params.get("view"):
            return FileResponse(ROOT/"web"/"index.html",headers={"Cache-Control":"no-store"})
        params={k:request.query_params[k] for k in ("symbol","tf") if k in request.query_params}
        return RedirectResponse("/static/visual-full.html"+("?"+urlencode(params) if params else ""),status_code=307,headers={"Cache-Control":"no-store"})

    @app.get("/api/institutional/tape")
    async def institutional_tape(request:Request,symbol:str="MES"):
        try:
            return captured_tape(request.app.state.collector,symbol)
        except ValueError as exc:
            raise HTTPException(400,str(exc))

    @app.get("/api/v2/manual-candles")
    async def manual_candles_status():
        return manual_candles.status()

    @app.post("/api/v2/manual-candles")
    async def manual_candles_start(request:Request):
        require_browser_json(request,https_host)
        try:
            if await request.json()!={}:raise ValueError("No parameters accepted")
            if not (Path(runtime)/"enable_mckv2_preview").is_file():raise ValueError("V2 preview disabled")
            manual_candles.start(request.app.state.collector)
        except ValueError as exc:
            raise HTTPException(409,str(exc))
        return manual_candles.status()

    @app.get("/api/state")
    async def state(request:Request,symbol:str="",minutes:int=5,view:str="v1"):
        c=request.app.state.collector
        if minutes not in (1,5,15,60,240):
            raise HTTPException(400,"Invalid timeframe")
        started=time.monotonic()
        chart_health["requests"]+=1
        try:
            result=(getattr(c,"snapshot_v2",c.snapshot) if view=="v2" else c.snapshot)(symbol or c.selected,minutes)
        except ValueError as exc:
            raise HTTPException(400,str(exc))
        except Exception:
            chart_health["errors"]+=1
            if chart_health["status"]!="ERROR":
                events.add("application","SYSTEM","CHART API","Chart state request failed")
            chart_health["status"]="ERROR"
            raise
        if chart_health["status"]!="OK":
            events.add("application","SYSTEM","CHART API","Chart state responding")
        chart_health.update(status="OK",last_success=time.time(),latency_ms=round((time.monotonic()-started)*1000,1))
        return result

    @app.post("/api/select")
    async def select(request:Request):
        # No public access, no CORS. Explicit same-origin guard for state change.
        require_browser_json(request,https_host)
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
        require_browser_json(request,https_host)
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

    @app.get("/api/diagnostics/runtime")
    async def diagnostic_runtime(request:Request):
        if runtime_lock.locked():
            raise HTTPException(429,"Diagnostic already running")
        async with runtime_lock:
            checks=await runtime_checks(request.app.state.collector,request.app.state.visual,
                request.app.state.collector_task,events,chart_health,demo)
            if shared_read_only or shared_paper:
                from ASJR_SharedData.health import row as import_row
                check=import_row(Path(runtime))
                if check is not None:checks.append(check)
            probe=getattr(request.app.state,"v2_health_row",None)
            if probe is not None:
                try:checks.append(probe())
                except Exception:
                    checks.append(dict(name="V2 workspace",status="WARN",evidence="V2 monitor unavailable",action="Inspect V2 health"))
            return {"kind":"ASJR diagnostics","checks":checks}

    @app.post("/api/diagnostics")
    async def diagnostics(request:Request):
        require_browser_json(request,https_host)
        if demo:raise HTTPException(409,"Run production diagnostics from SSH")
        if diagnostic_lock.locked():raise HTTPException(429,"Diagnostic already running")
        async with diagnostic_lock:
            result=await asyncio.to_thread(diagnostic_report)
            first=result["first_failure"]
            events.add("health","SYSTEM","HEALTH CHECK",result["overall"]+(" | "+first["name"] if first else " | No definite failure"))
            return result

    @app.post("/api/recovery/runtime")
    async def recovery_runtime(request:Request):
        require_browser_json(request,https_host)
        if demo:raise HTTPException(409,"Not available in demo")
        if runtime_resolve_lock.locked():raise HTTPException(429,"Recovery running")
        async with runtime_resolve_lock:
            items=await runtime_resolve(request.app.state.collector,request.app.state.visual,
                request.app.state.collector_task,events,chart_health)
            return {"kind":"ASJR recovery","actions":items}

    @app.post("/api/recovery")
    async def recovery(request:Request):
        require_browser_json(request,https_host)
        if demo:raise HTTPException(409,"Not available in demo")
        data=await request.json()
        if not isinstance(data,dict) or data.get("confirmed") is not True:
            raise HTTPException(400,"Explicit recovery confirmation required")
        if resolve_lock.locked():raise HTTPException(429,"Recovery running")
        async with resolve_lock:
            return await asyncio.to_thread(resolve_issues,False)

    @app.get("/api/visual/activity")
    async def visual_activity(request:Request,tab:str="backfill",stream:str="",after:int=0):
        if tab not in TABS or after<0 or len(stream)>64:
            raise HTTPException(400,"Invalid activity cursor or tab")
        result=events.read(tab,stream,after)
        if tab=="health":
            c=request.app.state.collector
            visual=getattr(request.app.state,"visual",None)
            ib=getattr(visual,"ib",None)
            result["health"]=dict(connection=str(getattr(c,"state","UNKNOWN")),
                selected=str(getattr(c,"selected","")),active=list(getattr(c,"active",{})),
                desired=c.desired(),demo=bool(getattr(c,"demo",demo)),
                paper_connected=bool(ib and ib.isConnected() and getattr(visual,"account",None)),
                uptime_seconds=int(time.monotonic()-events.started))
        elif tab=="application":
            c=getattr(request.app.state,"collector",None)
            database="NOT CHECKED"
            db=getattr(c,"db",None)
            if db is not None:
                try:
                    db.execute("SELECT 1").fetchone()
                    database="RESPONDING"
                except Exception:
                    database="ERROR"
            result["application"]=dict(api="RESPONDING",database=database,
                uptime_seconds=int(time.monotonic()-events.started),chart=dict(chart_health))
        return result

    @app.get("/api/transaction-report")
    async def transaction_report_state(request:Request,start:str=None,end:str=None):
        try:return await transaction_report.query(request.app.state.visual,start,end)
        except ValueError as exc:raise HTTPException(400,str(exc))
        except Exception:
            logging.getLogger("orderflow.paper.audit").exception("PAPER REPORT | query failed")
            raise HTTPException(503,"Transaction report unavailable; inspect private log")

    @app.get("/api/paper-account")
    async def paper_account_state(request:Request):
        v=request.app.state.visual
        try:
            async with v.lock:return await paper_account.snapshot(v)
        except ValueError as exc:raise HTTPException(409,str(exc))
        except Exception:raise HTTPException(503,"Paper account snapshot unavailable")

    @app.post("/api/paper-account/action")
    async def paper_account_action(request:Request):
        require_browser_json(request,https_host)
        try:return await paper_account.command(request.app.state.visual,await request.json())
        except ValueError as exc:raise HTTPException(409,str(exc))
        except Exception:raise HTTPException(503,"Account request uncertain; inspect IBKR before retrying")

    @app.get("/api/visual/state")
    async def visual_state(request:Request,symbol:str="MES"):
        try:return await request.app.state.visual.get(symbol)
        except ValueError as exc:raise HTTPException(400,str(exc))

    @app.get("/api/visual/settings")
    async def visual_settings(request:Request):
        return request.app.state.visual.settings()

    @app.post("/api/visual/settings")
    async def save_visual_settings(request:Request):
        require_browser_json(request,https_host)
        try:return await request.app.state.visual.set_settings(await request.json())
        except ValueError as exc:raise HTTPException(400,str(exc))

    @app.post("/api/visual/order")
    async def visual_order(request:Request):
        require_browser_json(request,https_host)
        try:
            return await request.app.state.visual.command(await request.json())
        except ValueError as exc:
            raise HTTPException(409,str(exc))
        except Exception:
            logging.getLogger("orderflow.visual").exception("Manual request failed; inspect broker state")
            raise HTTPException(503,"Broker request uncertain; inspect IBKR before retrying")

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
    if args.demo:
        uvicorn.run(make_app(watchlist,runtime,True),host="127.0.0.1",port=args.port,workers=1,loop="asyncio")
    else:
        # Existing lifecycle entrypoint; no additional process or port.
        import sys
        sys.path.insert(0,str(ROOT.parent))
        from ASJR_SharedData.startup import owner_lease,select
        with owner_lease(runtime):
            shared=select(runtime)
            if shared:
                from ASJR_SharedData.collector import Collector as SharedCollector
                paper=(runtime/"enable_mckv2_paper_execution").is_file()
                app=make_app(watchlist,runtime,False,collector_factory=SharedCollector,shared_read_only=not paper,shared_paper=paper)
            else:app=make_app(watchlist,runtime,False)
            uvicorn.run(app,host="127.0.0.1",port=args.port,workers=1,loop="asyncio")
