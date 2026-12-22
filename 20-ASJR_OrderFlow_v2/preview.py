"""MckV2 preview: bounded read-only stream over existing private ASGI service."""
import asyncio
import logging
import subprocess
import re
from importlib.util import spec_from_file_location, module_from_spec
import time
from pathlib import Path
from fastapi import WebSocket, Request, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.websockets import WebSocketDisconnect

LOG = logging.getLogger('orderflow.v2')
ROOT = Path(__file__).resolve().parent
TIMEFRAMES = (1, 5, 15, 60, 240, 1440, 10080)
RELEASE_VERSION = (ROOT/'RELEASE_VERSION').read_text(encoding='ascii').strip()
if not re.fullmatch(r'[0-9]+\.[0-9]+\.[0-9]+', RELEASE_VERSION):
    raise ValueError('Invalid V2 release version')

def build_identity():
    # Read once when the preview is registered, not per request.
    try:
        commit = subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,
            stderr=subprocess.DEVNULL,timeout=2,text=True).strip()
        if not re.fullmatch(r'[0-9a-f]{40}',commit):commit='unknown'
    except (OSError, subprocess.SubprocessError):
        commit='unknown'
    return {'version':RELEASE_VERSION,'commit':commit}

# V1 loads preview by file path; avoid global sys.path changes.
_payload_spec = spec_from_file_location('asjr_v2_payload', ROOT/'payload.py')
_payload = module_from_spec(_payload_spec)
_payload_spec.loader.exec_module(_payload)
build_packet, source_health = _payload.build_packet, _payload.source_health
_exec_spec = spec_from_file_location('asjr_v2_execution_guard', ROOT/'execution_guard.py')
_exec = module_from_spec(_exec_spec)
_exec_spec.loader.exec_module(_exec)
_health_spec = spec_from_file_location('asjr_v2_workspace_health', ROOT/'workspace_health.py')
_health = module_from_spec(_health_spec)
_health_spec.loader.exec_module(_health)
_delta_spec = spec_from_file_location('asjr_v2_stream_delta', ROOT/'stream_delta.py')
_delta = module_from_spec(_delta_spec)
_delta_spec.loader.exec_module(_delta)


def origin_allowed(headers, https_host):
    host = headers.get('host', '')
    origin = headers.get('origin', '')
    if https_host and host in (https_host, https_host + ':443'):
        return origin == 'https://' + https_host
    return host.split(':', 1)[0] in ('localhost', '127.0.0.1') and origin == 'http://' + host


class PreviewHub:
    """One throttled V1 snapshot per selected symbol, shared across viewers.

    No broker calls, independent subscriptions, or tasks when nobody is viewing.
    One latest snapshot and one bounded incremental patch; full resync when needed.
    """
    def __init__(self, tape, interval=2, minutes=5,history_limit=None):
        if minutes not in TIMEFRAMES:
            raise ValueError('Invalid timeframe')
        self.tape, self.interval, self.minutes = tape, interval, minutes
        self.history_limit=history_limit
        self.last_attempt = float('-inf')
        self.latest = None
        self.revision = 0
        self.failures = 0
        self.last_success = None
        self.clients = 0
        self.error = None
        self.elapsed_ms = None
        self.next_interval = interval
        self.payload_bytes = 0
        self.patch = None
        self.sent_bytes = 0
        self.full_messages = 0
        self.patch_messages = 0

    def sample(self, collector, now=None, shared_tape=None, fast=False):
        now = time.monotonic() if now is None else now
        if now - self.last_attempt < self.next_interval and (self.error or not self.latest or self.latest['data']['symbol'] == collector.selected):
            return self.latest
        self.last_attempt = now
        start = time.monotonic()
        try:
            symbol = collector.selected
            selectable=getattr(collector,'selectable',lambda s:s in collector.watchlist)
            if not selectable(symbol):
                raise ValueError('No selected ticker')
            state = getattr(collector, 'snapshot_v2', collector.snapshot)(symbol, self.minutes)
            tape = (shared_tape or self.tape)(collector, symbol, limit=40)
            packet, size = build_packet(state, tape, symbol, self.minutes,history_limit=self.history_limit)
            if self.error or self.latest is None or self.latest['data'] != packet:
                self.revision += 1
                current = dict(type='snapshot', revision=self.revision, data=packet)
                self.patch = _delta.delta(self.latest, current)
                self.latest = current
            self.payload_bytes = size
            self.last_success = time.time()
            if self.error:
                LOG.info('V2 preview | recovered')
            self.error = None
        except Exception as exc:
            self.failures += 1
            if not self.error:
                LOG.warning('V2 preview | snapshot failed | %s', type(exc).__name__)
            self.error = type(exc).__name__
        finally:
            self.elapsed_ms = round((time.monotonic()-start)*1000, 2)
            # Active workspace only: aim for 4 Hz when cheap, limit each frame
            # to roughly 10% of one core, slow down when stale or overloaded.
            floor=.25 if fast and not self.error and (self.latest or {}).get('data',{}).get('status')=='RECEIVING' else self.interval
            self.next_interval = min(15, max(floor, self.elapsed_ms / 100))
        return self.latest

    def health(self):
        source = (self.latest or {}).get('data', {}).get('status')
        return dict(status=source_health(source, self.latest is not None, self.error), clients=self.clients, samples=self.revision, failures=self.failures, last_success=self.last_success, elapsed_ms=self.elapsed_ms, retry_seconds=self.next_interval, source_status=source, payload_bytes=self.payload_bytes, sampling_error=self.error, sent_bytes=self.sent_bytes, full_messages=self.full_messages, patch_messages=self.patch_messages)


class AccountFeed:
    """One existing-owner read in flight; never delay the market stream."""
    def __init__(self):
        self.task=None
        self.latest=None
        self.last_attempt=float('-inf')
        self.epoch=0
        self.revision=0
        self.clients=0
        self.command_busy=0

    def invalidate(self):
        self.epoch+=1
        self.latest=None
        self.last_attempt=float('-inf')

    async def read(self,owner,symbol,epoch):
        started=time.monotonic()
        try:
            state=await owner.get(symbol)
            if not isinstance(state,dict):raise ValueError('Invalid account state')
            if state.get('connected') and state.get('symbol')!=symbol:raise ValueError('Account identity mismatch')
            # State is already the existing private V1 response, not raw IBKR data.
            state=_delta.encode(state)
            if len(state)>256*1024:raise ValueError('Account state too large')
            import json
            return epoch,symbol,json.loads(state),started
        except Exception:
            return epoch,symbol,None,started

    def sample(self,owner,symbol,enabled):
        now=time.monotonic()
        if self.task is not None and self.task.done():
            epoch,key,state,started=self.task.result()
            self.task=None
            if epoch==self.epoch and key==symbol:
                self.revision+=1
                self.latest=dict(symbol=key,state=state,revision=self.revision,at=started)
        if self.latest and self.latest['symbol']!=symbol:self.invalidate()
        if not getattr(owner,'enabled',False) or not getattr(owner,'supports_symbol',lambda s:s in ('MES','MNQ','COHR'))(symbol):
            return dict(type='account',symbol=symbol,epoch=self.epoch,revision=self.revision,capability=False,state=None)
        if not self.command_busy and self.task is None and now-self.last_attempt>=3:
            self.last_attempt=now
            self.task=asyncio.create_task(self.read(owner,symbol,self.epoch))
        latest=self.latest
        return dict(type='account',symbol=symbol,epoch=self.epoch,revision=self.revision,capability=enabled,
                    state=latest['state'] if latest and now-latest['at']<=10 and not self.command_busy else None,
                    age=round(now-latest['at'],3) if latest else None)

    def detach(self):
        if not self.clients:
            self.invalidate()
            # Allow an already-started read to finish; no second read or polling
            # without viewers. Collect result on next connection.
            if self.task is not None and self.task.done():
                self.task.result();self.task=None


def requested_frames(params):
    """Legacy single minutes or up to three distinct workspace timeframes."""
    raw = params.get('frames')
    if raw is not None and 'minutes' in params:
        raise ValueError('Ambiguous timeframe selection')
    values = raw.split(',') if raw is not None else [params.get('minutes', '5')]
    if not 1 <= len(values) <= 3 or any(v not in {str(m) for m in TIMEFRAMES} for v in values):
        raise ValueError('Invalid timeframe selection')
    result = tuple(map(int, values))
    if len(set(result)) != len(result):
        raise ValueError('Duplicate timeframe selection')
    return result


def register_preview(app, https_host, tape, execution_enabled=lambda: False):
    hubs = {(minutes,None): PreviewHub(tape, minutes=minutes) for minutes in TIMEFRAMES}
    connections = 0
    release = build_identity()
    account=AccountFeed()
    app.state.v2_health_row = lambda: _health.health_row([h.health() for h in hubs.values()], time.time())
    app.mount('/mckv2-assets', StaticFiles(directory=ROOT/'web'), name='mckv2-assets')

    @app.get('/static/mckv2.html')
    async def page():
        return FileResponse(ROOT/'web'/'index.html', headers={'Cache-Control':'no-store'})

    @app.get('/api/v2/version')
    async def version():
        from fastapi.responses import JSONResponse
        return JSONResponse(release,headers={'Cache-Control':'no-store'})

    @app.get('/api/v2/health')
    async def health():
        active = [h.health() for h in hubs.values() if h.clients]
        return dict(status='DEGRADED' if any(h['status']=='DEGRADED' for h in active) else 'READY' if any(h['status']=='READY' for h in active) else 'DEMO' if any(h['status']=='DEMO' for h in active) else 'IDLE',
                    release=release, clients=connections, timeframe_subscriptions=sum(h.clients for h in hubs.values()),
                    aggregation=getattr(app.state.collector,'v2_cache_metrics',lambda:{})(),
                    timeframes={str(m) if limit is None else f'{m}:{limit}':h.health() for (m,limit),h in hubs.items()})

    @app.get('/api/v2/tickers')
    async def multi_tickers():
        multi=getattr(app.state.collector,'multi',None)
        if multi is None:return {"available":False}
        return dict(available=True,**(multi.setup_state() | {"remove_available":paper_enabled()}))

    @app.post('/api/v2/tickers')
    async def multi_ticker_command(request: Request):
        if not origin_allowed(request.headers,https_host):raise HTTPException(403,'Same-origin browser required')
        if request.headers.get('content-type','').split(';',1)[0].strip().lower()!='application/json':raise HTTPException(415,'JSON required')
        multi=getattr(app.state.collector,'multi',None)
        if multi is None:raise HTTPException(409,'Multi-ticker candidate not active')
        try:
            data=await request.json()
            if isinstance(data,dict) and data.get("action")=="remove":
                if not paper_enabled():raise ValueError("PAPER broker verification required")
                await app.state.visual.remove_ticker(data)
                account.invalidate()
            else:multi.command(data)
            return dict(available=True,**(multi.setup_state() | {"remove_available":paper_enabled()}))
        except ValueError as exc:raise HTTPException(409,str(exc))
        except OSError:raise HTTPException(503,'Registry persistence uncertain; reload before retry')

    def paper_enabled():
        return bool(execution_enabled() and getattr(getattr(app.state,'visual',None), 'enabled', False)
                    and not getattr(app.state.collector, 'demo', True))

    @app.get('/api/v2/trading-mode')
    async def trading_mode():
        owner=getattr(app.state,'visual',None)
        enabled=paper_enabled()
        return dict(active_mode='PAPER' if getattr(owner,'enabled',False) else 'DISABLED',
                    paper_enabled=enabled,live_enabled=False,mes_quantity=1)

    @app.post('/api/v2/trading-mode/validate')
    async def validate_mode(request: Request):
        if not origin_allowed(request.headers,https_host):
            raise HTTPException(403,'Same-origin browser required')
        if request.headers.get('content-type','').split(';',1)[0].strip().lower()!='application/json':
            raise HTTPException(415,'JSON required')
        try:
            data=await request.json()
        except ValueError:
            raise HTTPException(400,'Invalid JSON')
        if not isinstance(data,dict) or set(data)!={'mode'} or data.get('mode') not in ('PAPER','LIVE'):
            raise HTTPException(400,'Choose PAPER or LIVE')
        mode=data['mode']
        status=await trading_mode()
        if mode=='PAPER' and not status['paper_enabled']:
            result=dict(valid=False,account_verified=False,switch_ready=False,
                        blockers=['PAPER execution disabled by server'])
        else:
            owner=app.state.visual
            validator=getattr(owner,'validate_trading_mode',None)
            if validator is None:
                result=dict(valid=False,account_verified=False,switch_ready=False,
                            blockers=['Trading-mode validation unavailable'])
            else:
                result=await validator(mode)
        return dict(status,requested_mode=mode,**result)

    @app.get('/api/v2/paper/capability')
    async def paper_capability():
        return {'enabled': paper_enabled(), 'mode': 'PAPER', 'mes_quantity': 1}

    @app.post('/api/v2/paper/order')
    async def paper_order(request: Request):
        if not origin_allowed(request.headers, https_host):
            raise HTTPException(403, 'Same-origin browser required')
        if request.headers.get('content-type', '').split(';', 1)[0].strip().lower() != 'application/json':
            raise HTTPException(415, 'JSON required')
        if not paper_enabled():
            raise HTTPException(403, 'V2 paper execution disabled')
        try:
            data = await request.json()
        except ValueError:
            raise HTTPException(400, 'Invalid JSON')
        try:
            account.command_busy+=1
            account.invalidate()
            try:
                result=await _exec.execute(app.state.visual, app.state.collector, data, paper_enabled())
            finally:
                account.command_busy-=1
                account.invalidate()
            return dict(result,account_epoch=account.epoch)
        except ValueError as exc:
            rid=data.get('request_id') if isinstance(data,dict) else None
            if getattr(app.state.visual,'preflight_not_sent',lambda _:False)(rid):
                from fastapi.responses import JSONResponse
                return JSONResponse({'detail':str(exc),'not_sent':True},status_code=409)
            raise HTTPException(409, str(exc))
        except Exception:
            LOG.exception('V2 manual paper request failed; inspect broker state')
            raise HTTPException(503, 'Broker request uncertain; inspect IBKR before retrying')

    @app.websocket('/api/v2/stream')
    async def stream(ws: WebSocket):
        nonlocal connections
        try:
            frames = requested_frames(ws.query_params)
            account_requested=ws.query_params.get('account','0')
            if account_requested not in ('0','1'):raise ValueError('Invalid account selection')
            history_raw=ws.query_params.get('history')
            if history_raw is not None and (not history_raw.isascii() or not history_raw.isdigit() or len(history_raw)>5):raise ValueError('Invalid history limit')
            history_limit=int(history_raw) if history_raw is not None else None
            if history_limit is not None and (history_limit not in range(_payload.HISTORY_STEP,_payload.HISTORY_MAX+1,_payload.HISTORY_STEP) or account_requested!='1'):raise ValueError('Invalid history window')
        except ValueError:
            await ws.close(code=1008)
            return
        if not origin_allowed(ws.headers, https_host) or connections >= 4:
            await ws.close(code=1008)
            return
        connections += 1
        if account_requested=='1':account.clients+=1
        keys=[(m,history_limit) for m in frames]
        active=[]
        for key in keys:
            if key not in hubs:hubs[key]=PreviewHub(tape,minutes=key[0],history_limit=key[1])
            active.append(hubs[key])
        for hub in active:
            hub.clients += 1
        last = {}
        sent_at={}
        last_account=float('-inf')
        fast=account_requested=='1'
        try:
            await ws.accept()
            while True:
                # One captured tape read per ticker per workspace sampling round.
                tapes = {}
                def shared(c, symbol, limit=40):
                    if symbol not in tapes:
                        tapes[symbol] = tape(c, symbol, limit=limit)
                    return tapes[symbol]
                for hub in active:
                    packet = hub.sample(app.state.collector, shared_tape=shared,fast=fast)
                    now=time.monotonic()
                    unchanged=hub.error or not packet or last.get(hub.minutes)==packet['revision']
                    if fast and unchanged and now-sent_at.get(hub.minutes,float('-inf'))<1:continue
                    if hub.error or not packet:
                        msg = dict(type='waiting', health=hub.health())
                    else:
                        msg = dict(_delta.select_message(packet, hub.patch, last.get(hub.minutes)), health=hub.health())
                        last[hub.minutes] = packet['revision']
                    msg['timeframe'] = hub.minutes
                    encoded = _delta.encode(msg)
                    await asyncio.wait_for(ws.send_text(encoded.decode()), timeout=3)
                    sent_at[hub.minutes]=time.monotonic()
                    hub.sent_bytes += len(encoded)
                    hub.full_messages += int(msg['type'] == 'snapshot')
                    hub.patch_messages += int(msg['type'] == 'patch')
                if account_requested=='1' and time.monotonic()-last_account>=1:
                    last_account=time.monotonic()
                    owner=getattr(app.state,'visual',None)
                    msg=account.sample(owner,app.state.collector.selected,paper_enabled())
                    await asyncio.wait_for(ws.send_text(_delta.encode(msg).decode()),timeout=3)
                try:
                    event = await asyncio.wait_for(ws.receive(), timeout=.25 if fast else 2)
                    if event['type'] == 'websocket.disconnect':
                        break
                    await ws.close(code=1008)
                    break
                except asyncio.TimeoutError:
                    pass
        except (WebSocketDisconnect, asyncio.TimeoutError, RuntimeError):
            pass
        finally:
            connections -= 1
            if account_requested=='1':
                account.clients-=1
                account.detach()
            for hub in active:
                hub.clients -= 1
                if not hub.clients:
                    hub.latest = hub.patch = None
                    hub.payload_bytes = 0
                    hub.last_attempt = float('-inf')
            for key in keys:
                if key[1] is not None and not hubs[key].clients:del hubs[key]
            if not connections:
                getattr(app.state.collector,'clear_v2_cache',lambda:None)()
