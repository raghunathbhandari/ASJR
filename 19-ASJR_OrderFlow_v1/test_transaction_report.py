import unittest,sqlite3
from datetime import datetime,timezone,timedelta
from types import SimpleNamespace as N
from transaction_report import schema,save_fill,report,bounds,UK
class TransactionReportTest(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(":memory:");self.addCleanup(self.db.close);schema(self.db)
        self.day=(datetime.now(UK).date()-timedelta(days=1)).isoformat()
    def fill(self,id,side,price,ref,realized=0,fee=.5,account="DU1",hour=12):
        e=N(execId=id,acctNumber=account,shares=1,price=price,side=side,orderRef=ref,permId=1,time=datetime.fromisoformat(self.day).replace(hour=hour,tzinfo=timezone.utc))
        c=N(conId=1,symbol="MES",localSymbol="MESZ6",secType="FUT",currency="USD",multiplier="5")
        return N(execution=e,contract=c,commissionReport=N(execId=id,currency="USD",commission=fee,realizedPNL=realized))
    def test_matched_and_reported(self):
        a=self.fill("a","BOT",7213,"ASJRVT:r:ENTRY")
        b=self.fill("b","SLD",7221,"ASJRACCOUNT:r:1",39,hour=13)
        for x in (a,b,b):save_fill(self.db,"DU1",x)
        r=report(self.db,"DU1",self.day,self.day)
        self.assertEqual(r["fills"],2);self.assertEqual(r["rows"][0]["gross"],40)
        self.assertEqual(r["summaries"][0]["net"],39);self.assertEqual(r["summaries"][0]["fees"],1)
        self.assertIsNone(r["rows"][1]["realized"])
    def test_no_invented_entry_and_account_isolation(self):
        save_fill(self.db,"DU1",self.fill("x","SLD",10,"ASJRACCOUNT:r:1",-5))
        self.assertFalse(save_fill(self.db,"DU1",self.fill("y","BOT",10,"",account="DU2")))
        r=report(self.db,"DU1",self.day,self.day)
        self.assertEqual(r["fills"],1);self.assertIsNone(r["rows"][0]["gross"]);self.assertEqual(r["summaries"][0]["loss"],-5)
    def test_date_range(self):
        save_fill(self.db,"DU1",self.fill("x","BOT",10,""))
        old=(datetime.fromisoformat(self.day).date()-timedelta(days=1)).isoformat()
        self.assertEqual(report(self.db,"DU1",old,old)["fills"],0)
        with self.assertRaises(ValueError):bounds(self.day,old)
