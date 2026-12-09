"""V2 manual paper command boundary; delegates all broker work to V1."""
import math
import re

SYMBOLS = {'MES', 'MNQ', 'COHR'}
ACTIONS = {'open', 'modify', 'cancel', 'close', 'clear_pending'}


def validate_command(data, supports_symbol=lambda s:s in SYMBOLS):
    if not isinstance(data, dict):
        raise ValueError('JSON object required')
    action, symbol = data.get('action'), data.get('symbol')
    if not isinstance(symbol,str) or action not in ACTIONS or not supports_symbol(symbol):
        raise ValueError('Unsupported action or instrument')
    if data.get('confirmed') is not True:
        raise ValueError('Explicit manual confirmation required')
    if not isinstance(data.get('request_id'), str) or not re.fullmatch(
            r'[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}', data['request_id']):
        raise ValueError('Unique request ID required')
    if action != 'clear_pending' and (type(data.get('conId')) is not int or data['conId'] <= 0):
        raise ValueError('Confirmed contract required')
    if action == 'open':
        quantity = data.get('quantity')
        if type(quantity) is not int or not 1 <= quantity <= 100 or (symbol == 'MES' and quantity != 1):
            raise ValueError('MES quantity must be exactly 1; other instruments require 1–100')
        if data.get('side') not in ('BUY', 'SELL') or data.get('kind') not in ('LIMIT', 'MARKET'):
            raise ValueError('Invalid direction or order type')
        entry, tp, sl = (data.get(k) for k in ('entry', 'tp', 'sl'))
        if not all(type(p) in (int, float) and math.isfinite(p) and 0 < p < 1e7 for p in (entry, tp, sl)):
            raise ValueError('Invalid bracket prices')
        if not (sl < entry < tp if data['side'] == 'BUY' else tp < entry < sl):
            raise ValueError('Invalid bracket order')
    return data


async def execute(owner, collector, data, enabled):
    if not enabled or not getattr(owner, 'enabled', False) or getattr(collector, 'demo', True):
        raise ValueError('V2 paper execution disabled')
    data = validate_command(data,getattr(owner,"supports_symbol",lambda s:s in SYMBOLS))
    symbol, action = data['symbol'], data['action']
    if symbol != collector.selected:
        raise ValueError('Selected ticker changed; confirm again')
    if action == 'open':
        market = collector.snapshot(symbol, 5)
        if market.get('status') != 'RECEIVING' or market.get('demo') or market.get('error'):
            raise ValueError('Fresh broker market data required')
        age = market.get('age')
        if type(age) not in (int, float) or not math.isfinite(age) or not 0 <= age <= 30:
            raise ValueError('Market data stale')
        cid, name, contract = owner.chart_contract(symbol)
        secondary=market.get("data_mode")=="candles"
        if contract is None or cid != data['conId'] or (secondary and market.get("con_id")!=cid) or (not secondary and symbol != 'COHR' and market.get('contract') != name):
            raise ValueError('Chart contract changed; confirm again')
    # V1 owns the execution lock, journal, account checks, reconciliation and IBKR calls.
    # No retry here, including uncertain responses. No new execution owner.
    return await owner.command(data)
