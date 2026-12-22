"""Bounded read-only tape and L1 quotes. No order logic or market depth fabrication."""
import math
import time

def captured_tape(collector,symbol,limit=40):
    multi=getattr(collector,"multi",None)
    if multi is not None and multi.secondary(symbol) is not None:
        return dict(symbol=symbol,contract=None,trades=[],quote=None,quote_fresh=False,
                    depth="Candle-only; no L1 quote",demo=False)
    if symbol not in collector.watchlist:
        raise ValueError("Unknown watchlist ticker")
    key=collector.storage_key(symbol)
    info=collector.future_fill.info(symbol) if collector.futures.get(symbol,False) else None
    trades=[]
    for ts,p,size,side in collector.db.execute(
        "SELECT ts,price,size,side FROM ticks WHERE symbol=? AND kind='trade' ORDER BY ts DESC,id DESC LIMIT ?",
        (key,limit)):
        if all(isinstance(v,(int,float)) and math.isfinite(v) for v in (ts,p,size)) and p>0 and size>0:
            item=dict(ts=ts,price=p,size=size,side=side if side in ("buy","sell") else "unknown")
            if (key,ts//60*60) in getattr(collector,"reviewed_repairs",{}):item["source"]="raw capture; minute replaced in chart"
            trades.append(item)
    row=collector.db.execute("SELECT ts,received,bid,ask,bid_size,ask_size FROM ticks WHERE symbol=? AND kind='quote' ORDER BY ts DESC,id DESC LIMIT 1",(key,)).fetchone()
    quote=None
    fresh=False
    if row and all(isinstance(v,(int,float)) and math.isfinite(v) for v in row):
        ts,received,bid,ask,bs,az=row
        if 0<bid<=ask and bs>=0 and az>=0:
            quote=dict(ts=ts,bid=bid,ask=ask,bid_size=bs,ask_size=az)
            fresh=bool(not collector.demo and collector.state=="CONNECTED" and symbol in collector.active and 0<=time.time()-received<=15)
    return dict(symbol=symbol,contract=info[1] if info else None,trades=trades,quote=quote,quote_fresh=fresh,depth="L1 only",demo=bool(collector.demo))
