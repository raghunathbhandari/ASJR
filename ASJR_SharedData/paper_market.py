"""Contract rules and one on-demand L1 snapshot on the existing PAPER owner.

No independent connection, background worker or order placement.
"""
import asyncio
import copy
import math
import time
from datetime import datetime, timezone
from .execution_rules import ExecutionRules, route_rule_id
from .ticker_registry import QualifiedStock

class PaperMarket:
    def __init__(self,clock=time.monotonic):
        self.clock=clock
        self.cache={}
        self.owner=None

    def _bind(self,ib):
        if self.owner is not ib:
            self.cache.clear()
            self.owner=ib
        if not ib.isConnected():raise ValueError("Paper broker disconnected")

    async def rules(self,ib,contract,meta=None):
        self._bind(ib)
        cid=contract.conId
        symbol=contract.symbol
        route=contract.exchange
        if meta is not None and (not isinstance(meta,QualifiedStock) or
            (symbol,cid,route,contract.primaryExchange)!=(meta.symbol,meta.con_id,meta.exchange,meta.primary_exchange)):
            raise ValueError("Registry and broker contract differ")
        key=(cid,symbol,route,contract.secType,getattr(contract,"primaryExchange",""))
        old=self.cache.get(key)
        if old and 0<=self.clock()-old[0]<900:return old[1]
        details=await asyncio.wait_for(ib.reqContractDetailsAsync(contract),8)
        matches=[d for d in details if (d.contract.conId,d.contract.symbol,d.contract.secType,d.contract.currency)==
                 (cid,symbol,contract.secType,"USD")]
        if len(matches)!=1:raise ValueError("Exact contract details unavailable")
        d=matches[0]
        rid=route_rule_id(d,route)
        increments=await asyncio.wait_for(ib.reqMarketRuleAsync(rid),8)
        rules=ExecutionRules.from_broker(d,symbol=symbol,con_id=cid,route=route,rule_id=rid,
            increments=increments or (),primary_exchange=meta.primary_exchange if meta else getattr(contract,"primaryExchange",None))
        self._bind(ib)
        if len(self.cache)>=24:self.cache.clear()
        self.cache[key]=(self.clock(),rules)
        return rules

    async def quote(self,ib,contract):
        """One fresh non-regulatory snapshot when user confirms a new order."""
        self._bind(ib)
        start=datetime.now(timezone.utc).timestamp()
        ticks=await asyncio.wait_for(ib.reqTickersAsync(contract),15)
        self._bind(ib)
        if len(ticks)!=1:raise ValueError("Fresh L1 quote unavailable")
        t=ticks[0]
        if getattr(t.contract,"conId",None)!=contract.conId or getattr(t,"marketDataType",None)!=1:
            raise ValueError("Real-time quote for exact contract required")
        stamp=getattr(t,"time",None)
        if not isinstance(stamp,datetime) or stamp.tzinfo is None:
            raise ValueError("Quote timestamp unavailable")
        now=datetime.now(timezone.utc).timestamp()
        if not start-1<=stamp.timestamp()<=now or now-stamp.timestamp()>15:
            raise ValueError("L1 quote stale")
        bid,ask=t.bid,t.ask
        if not all(math.isfinite(x) and x>0 for x in (bid,ask)) or bid>ask:
            raise ValueError("Valid bid/ask required")
        if not all(math.isfinite(x) and x>0 for x in (t.bidSize,t.askSize)):
            raise ValueError("Positive bid/ask sizes required")
        return bid,ask

    async def buying_power(self,ib,contract,entry):
        """Broker what-if only, not a guarantee of margin or fill."""
        self._bind(ib)
        order=copy.copy(entry)
        order.transmit=True
        order.parentId=0
        state=await asyncio.wait_for(ib.whatIfOrderAsync(contract,order),8)
        self._bind(ib)
        try:
            margin=float(state.initMarginAfter)
            equity=float(state.equityWithLoanAfter)
        except (AttributeError,ValueError,TypeError) as exc:
            raise ValueError("Broker margin estimate unavailable") from exc
        if not all(math.isfinite(v) and abs(v)<1e100 for v in (margin,equity)) or margin<0 or equity<margin:
            raise ValueError("Insufficient or unverified broker margin")

    def clear(self):
        self.cache.clear()
        self.owner=None
