import unittest
import asyncio
import sqlite3
from types import SimpleNamespace
from visual_trading import bracket, levels, tick, qty, owned, CLIENT, connect_paper, VisualTrading, order_info, can_cancel, cancellation_group, can_modify, modified_order, instrument, supported, clear_candidates, terminal_cache_filter, matching_completed

class VisualTest(unittest.TestCase):
    def test_buy_limit_bracket(self):
        a,b,c=bracket([1,2,3],"DU123","ASJRVT:test","BUY","LIMIT",1,7300,7310,7290)
        self.assertEqual((a.action,a.orderType,a.tif,a.transmit),("BUY","LMT","GTC",False))
        self.assertEqual((b.action,b.parentId,b.lmtPrice,b.transmit),("SELL",1,7310,False))
        self.assertEqual((c.action,c.parentId,c.auxPrice,c.transmit),("SELL",1,7290,True))
        self.assertTrue(all(o.totalQuantity==1 for o in (a,b,c)))
        with self.assertRaises(ValueError):bracket([1,2,3],'DU123','ASJRVT:test','BUY','LIMIT',2,7300,7310,7290,'MES')
        other=bracket([1,2,3],'DU123','ASJRVT:test','BUY','LIMIT',2,7300,7310,7290,'MNQ')
        self.assertTrue(all(o.totalQuantity==2 for o in other))
    def test_mes_direct_owner_blocks_before_broker(self):
        v=VisualTrading.__new__(VisualTrading)
        for n in (2,0,True,1.0,'1',None):
            with self.assertRaisesRegex(ValueError,'fixed at 1'):
                asyncio.run(v.command(dict(action='open',symbol='MES',quantity=n)))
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
        # Match the migrated production schema; no scope row for legacy requests.
        v.db.execute("CREATE TABLE request_scopes(id TEXT PRIMARY KEY, symbol TEXT NOT NULL)")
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
                 contract=SimpleNamespace(conId=123,localSymbol="MESZ6",symbol="MES"),
                 orderStatus=SimpleNamespace(status="PendingSubmit",filled=0))
        info=order_info(t,None)
        self.assertTrue(info["cancellable"])
        self.assertFalse(info["editable"])

    def test_pending_bracket_individual_exit_cancel(self):
        def trade(r,oid,parent,status,client=CLIENT):
            return SimpleNamespace(
                order=SimpleNamespace(clientId=client,orderId=oid,parentId=parent,orderRef="ASJRVT:test:"+r),
                contract=SimpleNamespace(conId=123,symbol="MES"),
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

    def test_retain_linked_exit_after_fill_only(self):
        from visual_trading import sibling_exit,retained_exit_order
        from ib_insync import Order
        c=SimpleNamespace(conId=123,symbol="MES")
        p=SimpleNamespace(contract=c,position=1)
        def leg(role,oid,kind,price):
            return SimpleNamespace(contract=c,
                order=Order(orderId=oid,clientId=CLIENT,account="DU123",parentId=1,
                    orderRef="ASJRVT:old:"+role,action="SELL",orderType=kind,totalQuantity=1,
                    tif="GTC",outsideRth=True,ocaGroup="linked",ocaType=1,
                    **({"lmtPrice":price} if kind=="LMT" else {"auxPrice":price})),
                orderStatus=SimpleNamespace(status="Submitted",filled=0))
        tp=leg("TP",2,"LMT",7310);sl=leg("SL",3,"STP",7290)
        self.assertIs(sibling_exit(tp,[tp,sl]),sl)
        self.assertIs(sibling_exit(sl,[tp,sl]),tp)
        for selected,keep,kind,price in ((tp,sl,"STP",7290),(sl,tp,"LMT",7310)):
            o=retained_exit_order(selected,p,keep,"new","DU123")
            self.assertEqual((o.action,o.orderType,o.totalQuantity,o.parentId,o.ocaGroup),("SELL",kind,1,0,""))
            self.assertEqual(o.auxPrice if kind=="STP" else o.lmtPrice,price)
            self.assertEqual(o.orderRef,"ASJRVT:new:"+keep.order.orderRef.rsplit(":",1)[-1])
        with self.assertRaises(ValueError):retained_exit_order(tp,SimpleNamespace(contract=c,position=2),sl,"new","DU123")
        sl.orderStatus.filled=1
        with self.assertRaises(ValueError):retained_exit_order(tp,p,sl,"new","DU123")

    def test_attached_exit_modification_before_fill(self):
        def trade(r,oid,parent,status,side,kind,price):
            return SimpleNamespace(order=SimpleNamespace(clientId=CLIENT,orderId=oid,parentId=parent,
                account="DU123",orderRef="ASJRVT:test:"+r,action=side,orderType=kind,
                lmtPrice=price if kind=="LMT" else 0,auxPrice=price if kind=="STP" else 0,
                totalQuantity=1,tif="GTC",transmit=True),
                contract=SimpleNamespace(conId=123,localSymbol="MESZ6",symbol="MES"),
                orderStatus=SimpleNamespace(status=status,filled=0))
        entry=trade("ENTRY",1,0,"PendingSubmit","BUY","LMT",7300)
        tp=trade("TP",2,1,"PreSubmitted","SELL","LMT",7310)
        sl=trade("SL",3,1,"PreSubmitted","SELL","STP",7290)
        orders=[entry,tp,sl]
        self.assertTrue(order_info(tp,None)["editable"])
        self.assertTrue(order_info(sl,None)["editable"])
        for t,price,field in ((tp,7320,"lmtPrice"),(sl,7295,"auxPrice")):
            amend=modified_order(t,None,orders,price)
            self.assertEqual(getattr(amend,field),price)
            self.assertNotEqual(getattr(t.order,field),price)
            for attr in ("orderId","parentId","clientId","orderRef","account","totalQuantity","action","tif"):
                self.assertEqual(getattr(amend,attr),getattr(t.order,attr))
        with self.assertRaises(ValueError):modified_order(tp,None,orders,7299)
        with self.assertRaises(ValueError):modified_order(sl,None,orders,7301)
        with self.assertRaises(ValueError):modified_order(sl,None,[sl],7295)
        entry.order.action="SELL";tp.order.action=sl.order.action="BUY"
        self.assertEqual(modified_order(tp,None,orders,7295).lmtPrice,7295)
        self.assertEqual(modified_order(sl,None,orders,7305).auxPrice,7305)
        sl.orderStatus.status="PendingCancel"
        self.assertFalse(can_modify(sl,None))

    def test_filled_stop_can_lock_profit_without_detaching(self):
        p=SimpleNamespace(position=1,contract=SimpleNamespace(conId=123))
        t=SimpleNamespace(order=SimpleNamespace(clientId=CLIENT,orderId=3,parentId=1,
            orderRef="ASJRVT:test:SL",account="DU123",action="SELL",orderType="STP",
            auxPrice=7290,totalQuantity=1,transmit=True),
            contract=SimpleNamespace(conId=123,symbol="MES"),
            orderStatus=SimpleNamespace(status="Submitted",filled=0))
        self.assertEqual(modified_order(t,p,[t],7305).auxPrice,7305)
        self.assertEqual(modified_order(t,p,[t],7305).parentId,1)
        t.order.totalQuantity=2
        with self.assertRaises(ValueError):modified_order(t,p,[t],7305)

    def test_modify_reconcile_needs_fresh_matching_broker_price(self):
        v=VisualTrading.__new__(VisualTrading);v.account="DU123"
        v.db=sqlite3.connect(":memory:");self.addCleanup(v.db.close)
        v.db.execute("CREATE TABLE requests(id TEXT PRIMARY KEY,action TEXT,state TEXT,ts REAL)")
        # Match the migrated production schema; no scope row for legacy requests.
        v.db.execute("CREATE TABLE request_scopes(id TEXT PRIMARY KEY, symbol TEXT NOT NULL)")
        v.db.execute("CREATE TABLE request_prices(id TEXT PRIMARY KEY,ref TEXT,conid INTEGER,price REAL)")
        v.db.execute("INSERT INTO requests VALUES('r','modify','pending',0)")
        v.db.execute("INSERT INTO request_prices VALUES('r','ASJRVT:test:TP',123,7320)")
        t=SimpleNamespace(order=SimpleNamespace(clientId=CLIENT,account=v.account,
            orderRef="ASJRVT:test:TP",orderType="LMT",lmtPrice=7310),
            contract=SimpleNamespace(secType="FUT",symbol="MES",currency="USD",conId=123),
            orderStatus=SimpleNamespace(status="PreSubmitted"))
        v.reconcile([t],[],[t])
        self.assertTrue(v.modification_unresolved())
        t.order.lmtPrice=7320
        v.reconcile([t],[],[])
        self.assertTrue(v.modification_unresolved())
        v.reconcile([t],[],[t])
        self.assertFalse(v.modification_unresolved())

    def test_pilot_instruments_and_brackets(self):
        self.assertEqual(instrument("MES"),(0.25,5))
        self.assertEqual(instrument("MNQ"),(0.25,2))
        self.assertEqual(instrument("COHR"),(0.01,1))
        self.assertEqual(tick(273.13,"COHR"),273.13)
        with self.assertRaises(ValueError):tick(273.13,"MNQ")
        with self.assertRaises(ValueError):instrument("AAPL")
        a,b,c=bracket([1,2,3],"DU123","ASJRVT:test","BUY","LIMIT",3,273.13,275.13,271.13,"COHR")
        self.assertTrue(a.outsideRth)
        self.assertTrue(b.outsideRth)
        self.assertFalse(c.outsideRth)
        market=bracket([1,2,3],"DU123","ASJRVT:test","BUY","MARKET",1,273.13,275.13,271.13,"COHR")
        self.assertEqual([o.outsideRth for o in market],[False,True,False])
        self.assertEqual((b.parentId,c.parentId,b.lmtPrice,c.auxPrice),(1,1,275.13,271.13))
        a,b,c=bracket([4,5,6],"DU123","ASJRVT:test","SELL","LIMIT",1,25000,24990,25010,"MNQ")
        self.assertTrue(a.outsideRth)
        self.assertEqual((b.parentId,c.parentId),(4,4))
        self.assertTrue(supported(SimpleNamespace(currency="USD",secType="STK",symbol="COHR")))
        self.assertFalse(supported(SimpleNamespace(currency="USD",secType="STK",symbol="MES")))

    def test_symbol_contract_selection(self):
        v=VisualTrading.__new__(VisualTrading)
        mes=SimpleNamespace(currency="USD",secType="FUT",symbol="MES",exchange="CME",conId=123)
        mnq=SimpleNamespace(currency="USD",secType="FUT",symbol="MNQ",exchange="CME",conId=456)
        cohr=SimpleNamespace(currency="USD",secType="STK",symbol="COHR",exchange="SMART",conId=789)
        v.collector=SimpleNamespace(enabled={"MES":True,"MNQ":True,"COHR":True},
            futures={"MES":True,"MNQ":True,"COHR":False},
            active={"MES":(mes,[]),"MNQ":(mnq,[]),"COHR":(cohr,[])},
            future_fill=SimpleNamespace(info=lambda s:{"MES":("MES:123","MESZ6"),"MNQ":("MNQ:456","MNQZ6")}[s]))
        self.assertEqual(v.chart_contract("MNQ"),(456,"MNQZ6",mnq))
        self.assertEqual(v.chart_contract("COHR"),(789,"COHR",cohr))
        v.collector.enabled["COHR"]=False
        self.assertEqual(v.chart_contract("COHR"),(None,None,None))

    def test_clear_pending_scope(self):
        def t(role,status,client=CLIENT):
            return SimpleNamespace(order=SimpleNamespace(clientId=client,orderRef="ASJRVT:test:"+role),
                                   orderStatus=SimpleNamespace(status=status))
        entry=t("ENTRY","PendingCancel")
        tp=t("TP","PreSubmitted")
        sl=t("SL","Inactive")
        self.assertEqual(clear_candidates([], [entry,tp,sl]),[entry,tp,sl])
        self.assertEqual(clear_candidates([], [t("ENTRY","Cancelled")]),[])
        with self.assertRaises(ValueError):clear_candidates([object()],[entry,tp])
        with self.assertRaises(ValueError):clear_candidates([],[entry,t("TP","Submitted",0)])

    def test_completed_evidence_removes_only_matching_stale_cache(self):
        def t(status,client=CLIENT,ref="ASJRVT:test:ENTRY",perm=42,cid=123,account="DU123"):
            return SimpleNamespace(order=SimpleNamespace(clientId=client,orderRef=ref,
                account=account,permId=perm,orderId=3),
                contract=SimpleNamespace(secType="FUT",symbol="MES",currency="USD",conId=cid),
                orderStatus=SimpleNamespace(status=status,filled=0))
        stale=t("PendingCancel")
        done=t("Cancelled")
        self.assertEqual(terminal_cache_filter([stale],[],[done],"DU123"),[])
        self.assertEqual(terminal_cache_filter([stale],[stale],[done],"DU123"),[stale])
        self.assertEqual(terminal_cache_filter([stale],[],[],"DU123"),[stale])
        self.assertIsNone(matching_completed(stale,[t("Cancelled",cid=456)],"DU123"))
        self.assertIsNone(matching_completed(stale,[t("Cancelled",account="DU999")],"DU123"))
        self.assertIsNone(matching_completed(stale,[t("Cancelled",client=0,perm=99)],"DU123"))
        self.assertIsNotNone(matching_completed(stale,[t("Cancelled",client=0)],"DU123"))

    def test_independent_paper_scopes_and_setting(self):
        v=VisualTrading.__new__(VisualTrading);v.account="DU123";v.enabled=True;v.lock=asyncio.Lock()
        v.db=sqlite3.connect(":memory:");self.addCleanup(v.db.close)
        for sql in ("CREATE TABLE requests(id TEXT PRIMARY KEY,action TEXT,state TEXT,ts REAL)",
                    "CREATE TABLE request_targets(id TEXT,ref TEXT,PRIMARY KEY(id,ref))",
                    "CREATE TABLE request_prices(id TEXT PRIMARY KEY,ref TEXT,conid INTEGER,price REAL)",
                    "CREATE TABLE request_scopes(id TEXT PRIMARY KEY,symbol TEXT NOT NULL)",
                    "CREATE TABLE visual_settings(key TEXT PRIMARY KEY,value INTEGER NOT NULL)",
                    "INSERT INTO visual_settings VALUES('multiple_trades',1)"):
            v.db.execute(sql)
        contracts={s:SimpleNamespace(symbol=s,conId=i,localSymbol=s,secType="STK" if s=="COHR" else "FUT",currency="USD") for s,i in (("MES",123),("MNQ",456),("COHR",789))}
        v.chart_contract=lambda s:(contracts[s].conId,s,contracts[s])
        rid="11111111-1111-1111-1111-111111111111"
        ref="ASJRVT:"+rid+":ENTRY"
        entry=SimpleNamespace(contract=contracts["MES"],order=SimpleNamespace(clientId=CLIENT,orderId=3,account=v.account,orderRef=ref,orderType="LMT",lmtPrice=100,action="BUY",totalQuantity=1,parentId=0),orderStatus=SimpleNamespace(status="PendingCancel",filled=0))
        v.db.execute("INSERT INTO requests VALUES(?,?,?,0)",(rid,"open","pending"))
        for r,action in (("cancel1","cancel"),("clear1","clear_pending")):
            v.db.execute("INSERT INTO requests VALUES(?,?,?,0)",(r,action,"uncertain"))
            v.db.execute("INSERT INTO request_targets VALUES(?,?)",(r,ref))
        self.assertFalse(v.state([], [entry],"COHR")["can_open"])
        v.infer_legacy_scopes([entry])
        self.assertFalse(v.state([], [entry],"MES")["can_open"])
        self.assertTrue(v.state([], [entry],"COHR")["can_open"])
        self.assertTrue(v.state([], [entry],"MNQ")["can_open"])
        self.assertEqual(v.db.execute("SELECT COUNT(*) FROM request_scopes WHERE symbol='MES'").fetchone()[0],3)
        self.assertEqual(v.db.execute("SELECT state FROM requests WHERE id=?",(rid,)).fetchone()[0],"pending")
        pos=SimpleNamespace(contract=contracts["MNQ"],position=1,avgCost=200)
        self.assertTrue(v.state([pos],[entry],"COHR")["can_open"])
        self.assertIsNone(v.state([pos],[entry],"COHR")["position"])
        self.assertEqual(len(v.state([pos],[entry],"COHR")["positions"]),1)
        self.assertFalse(v.state([pos],[entry],"MNQ")["can_open"])
        self.assertFalse(v.state([pos],[entry],"COHR")["can_clear"])
        asyncio.run(v.set_settings({"multiple_trades":False}))
        self.assertFalse(v.state([pos],[entry],"COHR")["can_open"])
        self.assertTrue(v.state([pos],[entry],"MNQ")["can_manage"])
        asyncio.run(v.set_settings({"multiple_trades":True}))
        self.assertTrue(v.state([pos],[entry],"COHR")["can_open"])
        self.assertTrue(v.settings()["multiple_pending_orders"])
        asyncio.run(v.set_settings({"multiple_pending_orders":False}))
        self.assertFalse(v.state([pos],[entry],"COHR")["can_open"])
        self.assertIn("Multiple pending orders OFF",v.state([pos],[entry],"COHR")["message"])
        # With neither pending orders nor unresolved journal entries, an
        # existing position elsewhere is permitted by multiple_trades.
        v.db.execute("UPDATE requests SET state='acknowledged'")
        entry.orderStatus.status="Submitted"
        self.assertFalse(v.state([pos],[entry],"COHR")["can_open"])
        self.assertTrue(v.state([pos],[],"COHR")["can_open"])
        asyncio.run(v.set_settings({"multiple_trades":True,"multiple_pending_orders":True}))
        self.assertTrue(v.state([pos],[entry],"COHR")["can_open"])
        self.assertFalse(v.state([], [entry],"MES")["can_open"])
        with self.assertRaises(ValueError):asyncio.run(v.set_settings({"multiple_pending_orders":1}))
        v.record("22222222-2222-2222-2222-222222222222","open","COHR")
        self.assertFalse(v.state([],[],"COHR")["can_open"])
        self.assertTrue(v.state([],[],"MNQ")["can_open"])
        v.record("33333333-3333-3333-3333-333333333333","clear_pending","*")
        self.assertFalse(v.state([],[],"MNQ")["can_open"])
        with self.assertRaises(ValueError):asyncio.run(v.set_settings({"multiple_trades":1}))
