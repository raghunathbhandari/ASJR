import unittest
from types import SimpleNamespace as N
from paper_account import fingerprint,identity,same_order,safe_position,order_row
class AccountTest(unittest.TestCase):
    def trade(self,perm=10,client=185,order=2,account="DU1",cid=12,status="Submitted"):
        return N(contract=N(conId=cid,symbol="MES",localSymbol="MESZ6"),
                 order=N(clientId=client,orderId=order,permId=perm,account=account,orderRef="x",
                         action="BUY",orderType="LMT",totalQuantity=1,lmtPrice=100,auxPrice=0),
                 orderStatus=N(status=status,filled=0))
    def test_exact_identity(self):
        a=self.trade()
        self.assertTrue(same_order(self.trade(client=0,order=0),a,"DU1"))
        self.assertFalse(same_order(self.trade(cid=13),a,"DU1"))
        self.assertFalse(same_order(self.trade(account="DU2"),a,"DU1"))
        self.assertFalse(order_row(self.trade(client=7))["cancellable"])
    def test_snapshot_changes(self):
        t=self.trade()
        a=fingerprint([], [t])
        t.orderStatus.status="PendingCancel"
        self.assertNotEqual(a,fingerprint([], [t]))
    def test_supported_close(self):
        self.assertTrue(safe_position(N(position=2,contract=N(conId=1,secType="FUT"))))
        self.assertFalse(safe_position(N(position=1.5,contract=N(conId=1,secType="FUT"))))
        self.assertFalse(safe_position(N(position=1,contract=N(conId=1,secType="OPT"))))

    def test_market_session_uses_broker_calendar(self):
        from datetime import datetime,timezone
        from paper_account import market_session_open
        d=N(timeZoneId="US/Eastern",liquidHours="20261209:0930-20261209:1600;20261210:CLOSED")
        for hour,minute,expected in [(14,29,False),(14,30,True),(20,59,True),(21,0,False),(21,1,False)]:
            self.assertEqual(market_session_open(d,datetime(2026,12,9,hour,minute,tzinfo=timezone.utc)),expected)
        self.assertFalse(market_session_open(d,datetime(2026,12,10,15,tzinfo=timezone.utc)))
        d.liquidHours="20261127:0930-20261127:1300"
        self.assertFalse(market_session_open(d,datetime(2026,11,27,18,tzinfo=timezone.utc)))
        d.liquidHours="unverified"
        self.assertFalse(market_session_open(d,datetime(2026,11,27,16,tzinfo=timezone.utc)))

    def test_outside_rth_close_policy_requires_confirmed_price(self):
        import asyncio
        from unittest.mock import AsyncMock
        from paper_account import close_policy
        c=N(secType="STK",currency="USD",exchange="SMART")
        v=N(ib=None,paper_market=N(rules=AsyncMock(return_value=N(price=lambda x:x))))
        result=asyncio.run(close_policy(v,c,244.25))
        self.assertEqual(result,dict(orderType="LMT",lmtPrice=244.25,tif="GTC",outsideRth=True))
        for price in (True,0,-1,float("nan"),"244.25"):
            with self.assertRaises(ValueError):asyncio.run(close_policy(v,c,price))
        with self.assertRaises(ValueError):asyncio.run(close_policy(v,N(secType="FUT"),244.25))

    def test_operator_review_keeps_original_rows(self):
        import sqlite3
        from paper_account import dismiss_stale
        db=sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.execute("CREATE TABLE requests(id TEXT PRIMARY KEY, state TEXT)")
        db.executemany("INSERT INTO requests VALUES(?,?)",[("a","pending"),("b","uncertain"),("c","acknowledged")])
        rid="00000000-0000-0000-0000-000000000001"
        self.assertEqual(dismiss_stale(db,rid),2)
        self.assertEqual(dict(db.execute("SELECT * FROM requests")),{"a":"operator_reviewed_paper","b":"operator_reviewed_paper","c":"acknowledged"})
        self.assertEqual(dict(db.execute("SELECT request_id,previous_state FROM paper_review_audit")),{"a":"pending","b":"uncertain"})
        with self.assertRaises(ValueError):dismiss_stale(db,rid)

    def test_completed_fill_enriched_by_execution(self):
        from paper_account import completed_fill,merge_executions
        t=self.trade(status="Filled")
        t.order.totalQuantity=0
        row=completed_fill(t)
        self.assertIsNone(row["quantity"])
        self.assertIsNone(row["filled"])
        e=N(acctNumber="DU1",shares=1,permId=10,execId="x",cumQty=1,avgPrice=7213,price=7213,
            clientId=185,orderId=2,side="BOT",time="2026-12-07 18:00:50")
        merge_executions([row],[N(execution=e,contract=t.contract)],"DU1")
        self.assertEqual((row["quantity"],row["filled"],row["price"]),(1,1,7213))
