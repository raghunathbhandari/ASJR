"""MckV2 preview: bounded read-only stream over existing private ASGI service."""
import asyncio
import logging
from importlib.util import spec_from_file_location, module_from_spec
import time
from pathlib import Path
from fastapi import WebSocket, Request, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.websockets import WebSocketDisconnect

LOG = logging.getLogger('orderflow.v2')
ROOT = Path(__file__).resolve().parent
TIMEFRAMES = (1, 5, 15, 60, 240)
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
    def __init__(self, tape, interval=2, minutes=5):
        if minutes not in TIMEFRAMES:
            raise ValueError('Invalid timeframe')
        self.tape, self.interval, self.minutes = tape, interval, minutes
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

    def sample(self, collector, now=None, shared_tape=None):
        now = time.monotonic() if now is None else now
        if now - self.last_attempt < self.next_interval and (self.error or not self.latest or self.latest['data']['symbol'] == collector.selected):
            return self.latest
        self.last_attempt = now
        start = time.monotonic()
        try:
            symbol = collector.selected
            if symbol not in collector.watchlist:
                raise ValueError('No selected ticker')
            state = getattr(collector, 'snapshot_v2', collector.snapshot)(symbol, self.minutes)
            tape = (shared_tape or self.tape)(collector, symbol, limit=40)
            packet, size = build_packet(state, tape, symbol, self.minutes)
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
            # Reduce load if the existing full snapshot is slow. Never increase cadence.
            self.next_interval = min(15, max(self.interval, self.elapsed_ms / 100))
        return self.latest

    def health(self):
        source = (self.latest or {}).get('data', {}).get('status')
        return dict(status=source_health(source, self.latest is not None, self.error), clients=self.clients, samples=self.revision, failures=self.failures, last_success=self.last_success, elapsed_ms=self.elapsed_ms, retry_seconds=self.next_interval, source_status=source, payload_bytes=self.payload_bytes, sampling_error=self.error, sent_bytes=self.sent_bytes, full_messages=self.full_messages, patch_messages=self.patch_messages)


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
    hubs = {minutes: PreviewHub(tape, minutes=minutes) for minutes in TIMEFRAMES}
    connections = 0
    app.state.v2_health_row = lambda: _health.health_row([h.health() for h in hubs.values()], time.time())
    app.mount('/mckv2-assets', StaticFiles(directory=ROOT/'web'), name='mckv2-assets')

    @app.get('/static/mckv2.html')
    async def page():
        return FileResponse(ROOT/'web'/'index.html', headers={'Cache-Control':'no-store'})

    @app.get('/api/v2/health')
    async def health():
        active = [h.health() for h in hubs.values() if h.clients]
        return dict(status='DEGRADED' if any(h['status']=='DEGRADED' for h in active) else 'READY' if any(h['status']=='READY' for h in active) else 'DEMO' if any(h['status']=='DEMO' for h in active) else 'IDLE',
                    clients=connections, timeframe_subscriptions=sum(h.clients for h in hubs.values()),
                    aggregation=getattr(app.state.collector,'v2_cache_metrics',lambda:{})(),
                    timeframes={str(m): h.health() for m,h in hubs.items()})

    def paper_enabled():
        return bool(execution_enabled() and getattr(app.state.visual, 'enabled', False)
                    and not getattr(app.state.collector, 'demo', True))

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
            return await _exec.execute(app.state.visual, app.state.collector, data, paper_enabled())
        except ValueError as exc:
            raise HTTPException(409, str(exc))
        except Exception:
            LOG.exception('V2 manual paper request failed; inspect broker state')
            raise HTTPException(503, 'Broker request uncertain; inspect IBKR before retrying')

    @app.websocket('/api/v2/stream')
    async def stream(ws: WebSocket):
        nonlocal connections
        try:
            frames = requested_frames(ws.query_params)
        except ValueError:
            await ws.close(code=1008)
            return
        if not origin_allowed(ws.headers, https_host) or connections >= 4:
            await ws.close(code=1008)
            return
        connections += 1
        active = [hubs[m] for m in frames]
        for hub in active:
            hub.clients += 1
        last = {}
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
                    packet = hub.sample(app.state.collector, shared_tape=shared)
                    if hub.error or not packet:
                        msg = dict(type='waiting', health=hub.health())
                    else:
                        msg = dict(_delta.select_message(packet, hub.patch, last.get(hub.minutes)), health=hub.health())
                        last[hub.minutes] = packet['revision']
                    msg['timeframe'] = hub.minutes
                    encoded = _delta.encode(msg)
                    await asyncio.wait_for(ws.send_text(encoded.decode()), timeout=3)
                    hub.sent_bytes += len(encoded)
                    hub.full_messages += int(msg['type'] == 'snapshot')
                    hub.patch_messages += int(msg['type'] == 'patch')
                try:
                    event = await asyncio.wait_for(ws.receive(), timeout=2)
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
            for hub in active:
                hub.clients -= 1
                if not hub.clients:
                    hub.latest = hub.patch = None
                    hub.payload_bytes = 0
                    hub.last_attempt = float('-inf')
            if not connections:
                getattr(app.state.collector,'clear_v2_cache',lambda:None)()
