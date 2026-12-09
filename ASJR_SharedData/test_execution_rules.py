import unittest
from decimal import Decimal
from types import SimpleNamespace as NS
from .execution_rules import ExecutionRules,route_rule_id

def detail(symbol="NVDA",future=False):
    route="CME" if future else "SMART"
    c=NS(symbol=symbol,conId=101,currency="USD",secType="FUT" if future else "STK",
         exchange=route,primaryExchange="" if future else "NASDAQ",
         multiplier="5" if future else "")
    return NS(contract=c,validExchanges=route+",OTHER",marketRuleIds="7,8")

def rules(d,tiers=None,**kw):
    c=d.contract
    args=dict(symbol=c.symbol,con_id=c.conId,route=c.exchange,rule_id=7,
              increments=tiers if tiers is not None else [NS(lowEdge=0,increment=.25 if c.secType=="FUT" else .01)],
              primary_exchange=c.primaryExchange)
    args.update(kw)
    return ExecutionRules.from_broker(d,**args)

class ExecutionRulesTests(unittest.TestCase):
    def test_route_identity(self):
        d=detail()
        self.assertEqual(route_rule_id(d,"SMART"),7)
        for kwargs in (dict(con_id=102),dict(rule_id=8),dict(primary_exchange="NYSE")):
            with self.assertRaises(ValueError):rules(d,**kwargs)
        d.marketRuleIds="7"
        with self.assertRaises(ValueError):rules(d)
    def test_price_tiers_and_bracket(self):
        r=rules(detail(),[NS(lowEdge=0,increment=.0001),NS(lowEdge=1,increment=.01)])
        self.assertEqual(r.price(.9999),Decimal(".9999"))
        with self.assertRaises(ValueError):r.price(1.001)
        with self.assertRaises(ValueError):r.price(float("nan"))
        with self.assertRaises(ValueError):r.bracket("BUY","LIMIT",10,100,99,101)
        self.assertEqual(r.bracket("BUY","LIMIT",10,100,102,99)["estimated_risk"],Decimal(10))
        self.assertEqual(r.bracket("SELL","LIMIT",10,100,98,101)["estimated_reward"],Decimal(20))
    def test_mes_quantity_and_multiplier(self):
        d=detail("MES",True)
        r=rules(d)
        self.assertEqual(r.bracket("BUY","MARKET",1,6000,6015,5990)["estimated_risk"],Decimal(50))
        with self.assertRaises(ValueError):r.bracket("BUY","LIMIT",2,6000,6015,5990)
        with self.assertRaises(ValueError):r.bracket("BUY","LIMIT",True,6000,6015,5990)
        d.contract.multiplier="50"
        with self.assertRaises(ValueError):rules(d)
    def test_missing_or_invalid_tiers(self):
        for tiers in ([],[NS(lowEdge=1,increment=.01)],[NS(lowEdge=0,increment=0)],
                      [NS(lowEdge=0,increment=.01),NS(lowEdge=0,increment=.05)]):
            with self.assertRaises(ValueError):rules(detail(),tiers)
