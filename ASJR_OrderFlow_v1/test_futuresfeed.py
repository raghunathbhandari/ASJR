import unittest
from types import SimpleNamespace as NS
from datetime import datetime,timezone
from futuresfeed import pick_contract,trade_day,bounds,ranges
class FutureTest(unittest.TestCase):
    def test_contract(self):
        def c(exp,id):return NS(realExpirationDate=exp,contract=NS(secType="FUT",symbol="MES",currency="USD",exchange="CME",conId=id,lastTradeDateOrContractMonth=exp))
        self.assertEqual(pick_contract([c("20261218",1),c("20270319",2)],"MES","20261204").conId,1)
        self.assertEqual(pick_contract([c("20261218",1),c("20270319",2)],"MES","20261218").conId,2)
    def test_trading_day(self):
        t=int(datetime(2026,12,4,23,0,tzinfo=timezone.utc).timestamp())
        self.assertEqual(trade_day(t),"2026-12-05")
        a,b=bounds("2026-12-05")
        self.assertEqual(a,t)
        self.assertEqual(b-a,86400)
