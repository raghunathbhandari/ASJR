"""Offline single-owner contract/L1/margin fixtures; no broker or socket."""
import unittest
from types import SimpleNamespace as NS
from .paper_market import PaperMarket
from .ticker_registry import QualifiedStock

class Event:
    def __init__(self):self.handlers=[]
    def __iadd__(self,h):self.handlers.append(h);return self
    def __isub__(self,h):self.handlers.remove(h);return self
    def emit(self,t):
        for h in list(self.handlers):h(t)

def stock(symbol="NVDA",cid=101):
    return NS(symbol=symbol,conId=cid,secType="STK",currency="USD",
              exchange="SMART",primaryExchange="NASDAQ")

class FakeIB:
    def __init__(self):
        self.connected=True;self.starts=[];self.stops=[];self.details=0;self.rules=0
        self.margin=1000;self.equity=2000;self.preview=None
    def isConnected(self):return self.connected
    async def reqContractDetailsAsync(self,c):
        self.details+=1
        return [NS(contract=c,validExchanges="SMART,NASDAQ",marketRuleIds="7,8")]
    async def reqMarketRuleAsync(self,rid):
        self.rules+=1
        return [NS(lowEdge=0,increment=.0001),NS(lowEdge=1,increment=.01)]
    def reqMktData(self,c,*args):
        self.starts.append(c.conId)
        return NS(contract=c,marketDataType=1,bid=100,ask=100.01,bidSize=10,askSize=10,
                  ticks=[],updateEvent=Event())
    def cancelMktData(self,c):self.stops.append(c.conId)
    async def whatIfOrderAsync(self,c,o):
        self.preview=o
        return NS(initMarginAfter=str(self.margin),equityWithLoanAfter=str(self.equity),status="")

class MarketTests(unittest.IsolatedAsyncioTestCase):
    async def test_exact_rules_and_cache(self):
        ib=FakeIB();m=PaperMarket();c=stock();meta=QualifiedStock("NVDA",101,"NASDAQ","0.0001")
        r=await m.rules(ib,c,meta)
        self.assertIs(r,await m.rules(ib,c,meta))
        self.assertEqual((ib.details,ib.rules),(1,1))
        with self.assertRaises(ValueError):await m.rules(ib,stock(cid=102),meta)
        m.clear()
        await m.rules(ib,c,meta)
        self.assertEqual(ib.details,2)

    async def test_one_l1_and_fresh_both_sides(self):
        t=[100.];ib=FakeIB();m=PaperMarket(lambda:t[0]);c=stock()
        m.select_quote(ib,c);ticker=m.quote_ticker
        with self.assertRaises(ValueError):await m.quote(ib,c)
        ticker.ticks=[NS(tickType=1)];ticker.updateEvent.emit(ticker)
        with self.assertRaises(ValueError):await m.quote(ib,c)
        ticker.ticks=[NS(tickType=2)];ticker.updateEvent.emit(ticker)
        self.assertEqual(await m.quote(ib,c),(100,100.01))
        self.assertEqual(ib.starts,[101])
        ticker.marketDataType=3
        with self.assertRaises(ValueError):await m.quote(ib,c)
        ticker.marketDataType=1;t[0]+=16
        with self.assertRaises(ValueError):await m.quote(ib,c)
        m.select_quote(ib,stock("AMD",102))
        self.assertEqual(ib.starts,[101,102]);self.assertEqual(ib.stops,[101])
        self.assertFalse(ticker.updateEvent.handlers)
        m.clear();self.assertEqual(ib.stops,[101,102])

    async def test_margin_preview_does_not_mutate_order(self):
        ib=FakeIB();m=PaperMarket();order=NS(orderId=42,transmit=False,parentId=123)
        await m.buying_power(ib,stock(),order)
        self.assertFalse(order.transmit);self.assertEqual(order.parentId,123);self.assertEqual(order.orderId,42)
        self.assertTrue(ib.preview.transmit);self.assertEqual(ib.preview.parentId,0);self.assertEqual(ib.preview.orderId,0)
        ib.margin=3000
        with self.assertRaises(ValueError):await m.buying_power(ib,stock(),order)

    async def test_real_bracket_ids_follow_simulation_and_preflight(self):
        from visual_trading import bracket,assign_bracket_ids
        class Sequenced(FakeIB):
            def __init__(self):
                super().__init__()
                self.next_id=62
                self.simulated=[]
            def getReqId(self):
                n=self.next_id
                self.next_id+=1
                return n
            async def whatIfOrderAsync(self,c,o):
                self.simulated.append(self.getReqId())
                return await super().whatIfOrderAsync(c,o)
        ib=Sequenced();m=PaperMarket()
        orders=bracket([0,0,0],"DU123","ASJRVT:test","BUY","LIMIT",1,100,101,99,"COHR")
        await m.buying_power(ib,stock("COHR"),orders[0])
        self.assertEqual([o.orderId for o in orders],[0,0,0])
        last_preflight_id=ib.getReqId()
        assign_bracket_ids(orders,ib)
        self.assertGreater(orders[0].orderId,max(ib.simulated+[last_preflight_id]))
        self.assertEqual([o.orderId for o in orders],[64,65,66])
        self.assertEqual([o.parentId for o in orders],[0,64,64])
        self.assertEqual([o.transmit for o in orders],[False,False,True])

    async def test_dynamic_registry_identity_and_removal(self):
        import sqlite3
        import tempfile
        import asyncio
        from pathlib import Path
        from unittest.mock import AsyncMock,patch
        from visual_trading import VisualTrading
        from .multi_ticker_import import MultiTickerImport
        from .ticker_registry import Registry,RegistryStore
        with tempfile.TemporaryDirectory() as tmp:
            db=sqlite3.connect(":memory:")
            journal=sqlite3.connect(":memory:")
            try:
                o=NS(runtime=Path(tmp),db=db,selected="MES",apply_watchlist=lambda *a:None)
                r=Registry.defaults().add_secondary(QualifiedStock("NVDA",101,"NASDAQ","0.01"))
                RegistryStore(o.runtime).initialize(r)
                o.multi=MultiTickerImport(o,r)
                v=VisualTrading.__new__(VisualTrading)
                v.collector=o;v.enabled=True;v.paper_market=PaperMarket()
                v._rules={};v._rule_retry={};v.lock=asyncio.Lock();v.ib=NS(openTrades=lambda:[])
                v.reconciled=AsyncMock(return_value=([],[]));v.unresolved=lambda: []
                self.assertTrue(v.supports_symbol("NVDA"))
                self.assertTrue(v.supports_contract(stock()))
                self.assertFalse(v.supports_contract(stock(cid=102)))
                self.assertFalse(v.supports_symbol("AMD"))
                data=dict(action="remove",symbol="NVDA",revision=0)
                with patch("paper_account.broker",new=AsyncMock(return_value=([NS(contract=stock())],[]))):
                    with self.assertRaises(ValueError):await v.remove_ticker(data)
                self.assertIsNotNone(o.multi.secondary("NVDA"))
                with patch("paper_account.broker",new=AsyncMock(return_value=([],[]))):
                    await v.remove_ticker(data)
                self.assertIsNone(o.multi.secondary("NVDA"))
                self.assertFalse(v.supports_symbol("NVDA"))
            finally:db.close();journal.close()
