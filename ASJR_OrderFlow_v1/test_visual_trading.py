import unittest
import asyncio
from types import SimpleNamespace
from visual_trading import bracket, levels, tick, qty, owned, CLIENT, connect_paper

class VisualTest(unittest.TestCase):
    def test_buy_limit_bracket(self):
        a,b,c=bracket([1,2,3],"DU123","ASJRVT:test","BUY","LIMIT",2,7300,7310,7290)
        self.assertEqual((a.action,a.orderType,a.tif,a.transmit),("BUY","LMT","GTC",False))
        self.assertEqual((b.action,b.parentId,b.lmtPrice,b.transmit),("SELL",1,7310,False))
        self.assertEqual((c.action,c.parentId,c.auxPrice,c.transmit),("SELL",1,7290,True))
        self.assertTrue(all(o.totalQuantity==2 for o in (a,b,c)))
    def test_sell_market_bracket(self):
        a,b,c=bracket([4,5,6],"DU123","ASJRVT:test","SELL","MARKET",1,7300,7290,7310)
        self.assertEqual((a.action,a.orderType,a.tif),("SELL","MKT","DAY"))
        self.assertEqual((b.action,c.action,b.lmtPrice,c.auxPrice),("BUY","BUY",7290,7310))
    def test_validation(self):
        for p in (None,True,7300.1,float("nan"),-1):
            with self.assertRaises(ValueError):tick(p)
        for n in (0,True,1.2,101):
            with self.assertRaises(ValueError):qty(n)
        with self.assertRaises(ValueError):levels("BUY",7300,7290,7310)
    def test_ownership(self):
        self.assertTrue(owned(SimpleNamespace(order=SimpleNamespace(clientId=CLIENT,orderRef="ASJRVT:x:TP"))))
        self.assertFalse(owned(SimpleNamespace(order=SimpleNamespace(clientId=0,orderRef="ASJRVT:x:TP"))))

    def test_connect_legacy_signature(self):
        class Legacy:
            async def connectAsync(self,host,port,clientId,timeout,readonly):
                self.args=(host,port,clientId,timeout,readonly)
        ib=Legacy()
        asyncio.run(connect_paper(ib))
        self.assertEqual(ib.args,("127.0.0.1",4002,CLIENT,8,False))

    def test_connect_modern_signature(self):
        class Modern:
            async def connectAsync(self,host,port,clientId,timeout,readonly,raiseSyncErrors=False):
                self.args=(host,port,clientId,timeout,readonly,raiseSyncErrors)
        ib=Modern()
        asyncio.run(connect_paper(ib))
        self.assertEqual(ib.args,("127.0.0.1",4002,CLIENT,8,False,True))
