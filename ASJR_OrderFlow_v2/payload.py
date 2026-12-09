"""V1-compatible chart snapshot contract, without silent history truncation."""
import json
import re

MAX_PACKET_BYTES = 8 * 1024 * 1024
HISTORY_STEP=500
HISTORY_MAX=10000
FIELDS = (
    'symbol', 'contract', 'day', 'status', 'connection', 'age', 'demo',
    'data_mode', 'con_id', 'instrument_meta', 'trade_ready', 'multi_ticker', 'candle_health', 'watch_rows',
    'volume_unit', 'watchlist', 'enabled', 'futures', 'selected', 'active',
    'desired', 'big_trade_min', 'first_ts', 'last_ts', 'trades', 'volumes',
    'bars', 'profile', 'levels', 'bubbles', 'gaps', 'bin_cents',
    'reference_levels', 'reference_status', 'reference_day', 'reference_target_day',
    'reference_provisional', 'reference_chart_bars', 'swing_profile', 'session_levels', 'weekly_levels', 'period_provenance',
    'previous_session_profile', 'current_session_profile', 'backfilled_minutes',
    'missing_minutes', 'tick_backfilled_minutes', 'tick_pending_minutes',
    'tick_profile_days', 'tick_coverage_by_day', 'tick_candle_only_minutes',
    'reviewed_repair_minutes', 'repair_provenance', 'capture_gap_warning',
    'vwap_points', 'vwap_provenance', 'opening_range_minutes', 'opening_range_status',
)


def build_packet(state, tape, symbol, minutes, max_bytes=MAX_PACKET_BYTES,history_limit=None):
    if state.get('symbol') != symbol or tape.get('symbol') != symbol:
        raise ValueError('Ticker mismatch')
    if state.get('contract') != tape.get('contract'):
        raise ValueError('Contract mismatch')
    if minutes not in (1, 5, 15, 60, 240, 1440, 10080):
        raise ValueError('Invalid timeframe')
    if not isinstance(state.get('bars'), list):
        raise ValueError('Missing bars array')
    packet = {key: state[key] for key in FIELDS if key in state}
    # No raw upstream messages, account identifiers, or credentials in V2 diagnostics.
    code = re.search(r'\b(10189|10187|10197|10089|1100|1101|1102|1300|162|354)\b',
                     str(state.get('error') or ''))
    packet.update(timeframe=minutes, tape=tape,
                  source_error_code=code.group(1) if code else None,
                  source_error=bool(state.get('error')),
                  watch_error=bool(state.get('watch_error')))
    if history_limit is not None:
        if type(history_limit) is not int or not HISTORY_STEP<=history_limit<=HISTORY_MAX or history_limit%HISTORY_STEP:
            raise ValueError('Invalid history limit')
        total=len(state['bars'])
        count=min(history_limit,total)
        while True:
            packet['bars']=state['bars'][-count:] if count else []
            first=packet['bars'][0]['time'] if count else None
            for key in ('bubbles','vwap_points'):
                if key in state:
                    packet[key]=[row for row in state[key] if first is not None and row['time']>=first]
            packet.update(history_total=total,history_shown=count,history_requested=history_limit,
                          history_byte_limited=count<min(history_limit,total))
            encoded=json.dumps(packet,allow_nan=False,separators=(',',':')).encode()
            if len(encoded)<=max_bytes:break
            if count<=1:raise ValueError('Latest bar and shared state exceed byte budget')
            count=max(1,count//2)
    else:
        encoded = json.dumps(packet, allow_nan=False, separators=(',', ':')).encode()
        if len(encoded) > max_bytes:
            raise ValueError('V1-compatible snapshot exceeds byte budget')
    # Detach from collector-owned mutable state before publishing.
    return json.loads(encoded), len(encoded)


def source_health(status, has_snapshot, sampling_error):
    if sampling_error:
        return 'DEGRADED'
    if not has_snapshot:
        return 'IDLE'
    if status == 'RECEIVING':
        return 'READY'
    if status == 'DEMO':
        return 'DEMO'
    return 'DEGRADED'
