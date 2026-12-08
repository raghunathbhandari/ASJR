"""MckV2 preview: bounded read-only stream over existing private ASGI service."""
import asyncio
import logging
import json
import time
from pathlib import Path
from fastapi import WebSocket
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.websockets import WebSocketDisconnect

LOG = logging.getLogger('orderflow.v2')
ROOT = Path(__file__).resolve().parent
TIMEFRAMES = (1, 5, 15, 60, 240)


def origin_allowed(headers, https_host):
    host = headers.get('host', '')
    origin = headers.get('origin', '')
    if https_host and host in (https_host, https_host + ':443'):
        return origin == 'https://' + https_host
    return host.split(':', 1)[0] in ('localhost', '127.0.0.1') and origin == 'http://' + host


class PreviewHub:
    """One throttled V1 snapshot per selected symbol, shared across viewers.

    No broker calls, independent subscriptions, or tasks when nobody is viewing.
    Full snapshots are temporary compatibility path, not incremental P1b.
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

    def sample(self, collector, now=None):
        now = time.monotonic() if now is None else now
        if now - self.last_attempt < self.next_interval:
            return self.latest
        self.last_attempt = now
        start = time.monotonic()
        try:
            symbol = collector.selected
            if symbol not in collector.watchlist:
                raise ValueError('No selected ticker')
            state = collector.snapshot(symbol, self.minutes)
            tape = self.tape(collector, symbol, limit=20)
            # Limit visible history and footprint, preserving actual profile data.
            bars = []
            raw = state.get('bars') or []
            for i, bar in enumerate(raw[-300:]):
                b = {k: bar.get(k) for k in ('time','open','high','low','close','volume','delta','unknown','source')}
                if i >= min(len(raw), 300) - 30:
                    b['footprint'] = bar.get('footprint') or []
                bars.append(b)
            keys = ('symbol','contract','day','status','connection','age','demo','volume_unit','reference_levels','levels','previous_session_profile','current_session_profile','reference_status','tick_pending_minutes')
            packet = {k: state.get(k) for k in keys}
            packet.update(bars=bars, tape=tape, timeframe=self.minutes,
                          watchlist=list(collector.watchlist),
                          enabled=state.get('enabled') or {})
            # Reject invalid/oversized data before replacing the last good snapshot.
            encoded = json.dumps(packet, allow_nan=False, separators=(',', ':')).encode()
            if len(encoded) > 2 * 1024 * 1024:
                raise ValueError('Snapshot exceeds preview payload limit')
            self.revision += 1
            self.latest = dict(type='snapshot', revision=self.revision, data=json.loads(encoded))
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
        return dict(status='DEGRADED' if self.error else 'READY' if self.last_success else 'IDLE', clients=self.clients, samples=self.revision, failures=self.failures, last_success=self.last_success, elapsed_ms=self.elapsed_ms, retry_seconds=self.next_interval, source_status=(self.latest or {}).get('data', {}).get('status'))


def register_preview(app, https_host, tape):
    hubs = {minutes: PreviewHub(tape, minutes=minutes) for minutes in TIMEFRAMES}
    app.mount('/mckv2-assets', StaticFiles(directory=ROOT/'web'), name='mckv2-assets')

    @app.get('/static/mckv2.html')
    async def page():
        return FileResponse(ROOT/'web'/'index.html', headers={'Cache-Control':'no-store'})

    @app.get('/api/v2/health')
    async def health():
        active = [h.health() for h in hubs.values() if h.clients]
        return dict(status='DEGRADED' if any(h['status']=='DEGRADED' for h in active) else 'READY' if any(h['status']=='READY' for h in active) else 'IDLE',
                    clients=sum(h.clients for h in hubs.values()),
                    timeframes={str(m): h.health() for m,h in hubs.items()})

    @app.websocket('/api/v2/stream')
    async def stream(ws: WebSocket):
        requested = ws.query_params.get('minutes', '5')
        if requested not in {str(m) for m in TIMEFRAMES} or not origin_allowed(ws.headers, https_host) or sum(h.clients for h in hubs.values()) >= 4:
            await ws.close(code=1008)
            return
        hub = hubs[int(requested)]
        hub.clients += 1
        last = None
        try:
            await ws.accept()
            while True:
                packet = hub.sample(app.state.collector)
                if hub.error or not packet:
                    msg = dict(type='waiting', health=hub.health())
                elif packet['revision'] != last:
                    msg = dict(packet, health=hub.health())
                    last = packet['revision']
                else:
                    msg = dict(type='heartbeat', health=hub.health())
                await asyncio.wait_for(ws.send_json(msg), timeout=3)
                try:
                    event = await asyncio.wait_for(ws.receive(), timeout=2)
                    if event['type'] == 'websocket.disconnect':
                        break
                    # No commands are accepted over this read-only stream.
                    await ws.close(code=1008)
                    break
                except asyncio.TimeoutError:
                    pass
        except (WebSocketDisconnect, asyncio.TimeoutError, RuntimeError):
            pass
        finally:
            hub.clients -= 1
