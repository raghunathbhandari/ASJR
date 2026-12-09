"""Contract rules and one selected L1 stream on the existing PAPER owner.

No independent connection, background worker or order placement.
"""
import asyncio
import copy
import math
import time
from .execution_rules import ExecutionRules, route_rule_id
from .ticker_registry import QualifiedStock

class PaperMarket:
    def __init__(self,clock=time.monotonic):
        self.clock=clock
        self.cache={}
        self.owner=None
        self.quote_contract=None
        self.quote_ticker=None
        self.quote_callback=None
        self.bid_at=self.ask_at=None

    def _bind(self,ib):
        if self.owner is not ib:
            self.clear()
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
            increments=increments or (),primary_exchange=meta.primary_exchange if meta else (getattr(contract,"primaryExchange",None) or getattr(d.contract,"primaryExchange",None)))
        self._bind(ib)
        if len(self.cache)>=24:self.cache.clear()
        self.cache[key]=(self.clock(),rules)
        return rules

    def select_quote(self,ib,contract):
        """At most one selected real-time L1 stream; no per-order snapshot."""
        self._bind(ib)
        if self.quote_contract is not None and self.quote_contract.conId==contract.conId:return
        self.stop_quote()
        ticker=ib.reqMktData(contract,"",False,False)
        self.quote_contract=contract
        self.quote_ticker=ticker
        def updated(t):
            if t is not self.quote_ticker or getattr(t,"marketDataType",None)!=1:return
            kinds={x.tickType for x in t.ticks}
            now=self.clock()
            if 0 in kinds or 1 in kinds:self.bid_at=now
            if 2 in kinds or 3 in kinds:self.ask_at=now
        self.quote_callback=updated
        ticker.updateEvent+=updated

    def stop_quote(self):
        if self.quote_ticker is None:return
        if self.owner and self.owner.isConnected():
            self.owner.cancelMktData(self.quote_contract)
        self.quote_ticker.updateEvent-=self.quote_callback
        self.quote_contract=self.quote_ticker=self.quote_callback=None
        self.bid_at=self.ask_at=None

    async def quote(self,ib,contract):
        self.select_quote(ib,contract)
        t=self.quote_ticker
        now=self.clock()
        if (self.bid_at is None or self.ask_at is None or
                not 0<=now-self.bid_at<=15 or not 0<=now-self.ask_at<=15 or
                getattr(t,"marketDataType",None)!=1):
            raise ValueError("Wait for fresh real-time bid/ask")
        if getattr(t.contract,"conId",None)!=contract.conId:
            raise ValueError("L1 contract mismatch")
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
        order.orderId=0  # simulation receives its own broker request ID
        order.transmit=True
        order.parentId=0
        state=await asyncio.wait_for(ib.whatIfOrderAsync(contract,order),8)
        self._bind(ib)
        try:
            margin=float(state.initMarginAfter)
            equity=float(state.equityWithLoanAfter)
        except (AttributeError,ValueError,TypeError) as exc:
            raise ValueError("Broker margin estimate unavailable") from exc
        if getattr(state,"status","") in ("Inactive","Cancelled","ApiCancelled") or not all(math.isfinite(v) and abs(v)<1e100 for v in (margin,equity)) or margin<0 or equity<margin:
            raise ValueError("Insufficient or unverified broker margin")

    def clear(self):
        self.stop_quote()
        self.cache.clear()
        self.owner=None
