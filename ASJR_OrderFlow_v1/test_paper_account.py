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
