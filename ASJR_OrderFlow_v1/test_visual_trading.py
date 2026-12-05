import unittest
import asyncio
import sqlite3
from types import SimpleNamespace
from visual_trading import bracket, levels, tick, qty, owned, CLIENT, connect_paper, VisualTrading, order_info, can_cancel, cancellation_group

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

    def test_reconcile_legacy_open_requires_all_three_exact_refs(self):
        v=VisualTrading.__new__(VisualTrading)
        v.account="DU123"
        v.db=sqlite3.connect(":memory:")
        self.addCleanup(v.db.close)
        v.db.execute("CREATE TABLE requests(id TEXT PRIMARY KEY,action TEXT,state TEXT,ts REAL)")
        rid="11111111-1111-1111-1111-111111111111"
        v.db.execute("INSERT INTO requests VALUES(?,?,?,0)",(rid,"open","uncertain"))
        def trade(role,status):
            return SimpleNamespace(order=SimpleNamespace(clientId=CLIENT,account=v.account,orderRef="ASJRVT:"+rid+":"+role),
              contract=SimpleNamespace(secType="FUT",symbol="MES",currency="USD"),
              orderStatus=SimpleNamespace(status=status))
        def state():return v.db.execute("SELECT state FROM requests").fetchone()[0]
        trades=[trade("ENTRY","PendingSubmit"),trade("TP","PreSubmitted"),trade("SL","PreSubmitted")]
        v.reconcile(trades[:2],[])
        self.assertEqual(state(),"uncertain")
        v.reconcile(trades,[])
        self.assertEqual(state(),"pending")
        v.reconcile([],[])
        self.assertEqual(state(),"pending")
        trades[0].orderStatus.status="Submitted"
        v.reconcile(trades,[])
        self.assertEqual(state(),"acknowledged")

    def test_pending_entry_cancellable_not_editable(self):
        t=SimpleNamespace(order=SimpleNamespace(clientId=CLIENT,orderId=1,orderRef="ASJRVT:test:ENTRY",
                 orderType="LMT",lmtPrice=7300,action="BUY",totalQuantity=1),
                 contract=SimpleNamespace(conId=123,localSymbol="MESZ6"),
                 orderStatus=SimpleNamespace(status="PendingSubmit",filled=0))
        info=order_info(t,None)
        self.assertTrue(info["cancellable"])
        self.assertFalse(info["editable"])

    def test_pending_bracket_individual_exit_cancel(self):
        def trade(r,oid,parent,status,client=CLIENT):
            return SimpleNamespace(
                order=SimpleNamespace(clientId=client,orderId=oid,parentId=parent,orderRef="ASJRVT:test:"+r),
                contract=SimpleNamespace(conId=123),
                orderStatus=SimpleNamespace(status=status))
        entry=trade("ENTRY",1,0,"PendingSubmit")
        tp=trade("TP",2,1,"PreSubmitted")
        sl=trade("SL",3,1,"PreSubmitted")
        foreign=trade("TP",4,1,"PreSubmitted",client=0)
        orders=[entry,tp,sl,foreign]
        self.assertTrue(can_cancel(tp,None))
        self.assertTrue(can_cancel(sl,None))
        self.assertEqual(cancellation_group(tp,None,orders),[tp])
        self.assertEqual(cancellation_group(sl,None,orders),[sl])
        self.assertEqual(cancellation_group(entry,None,orders),[entry,tp,sl])
        self.assertFalse(can_cancel(entry,SimpleNamespace(position=1)))
        self.assertTrue(can_cancel(sl,SimpleNamespace(position=1)))
        sl.orderStatus.status="PendingCancel"
        self.assertFalse(can_cancel(sl,None))
        self.assertFalse(can_cancel(foreign,None))
