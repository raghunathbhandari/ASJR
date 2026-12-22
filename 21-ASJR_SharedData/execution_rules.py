"""Phase D1: offline contract/market-rule validation for future PAPER adapter.

No broker connection, order submission or execution authorization. Callers must
obtain contract details and price tiers from the trusted execution owner, not
browser inputs. Missing or ambiguous broker metadata fails closed.
"""
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

def decimal_value(value):
    if type(value) not in (str,int,float,Decimal):
        raise ValueError("Invalid numeric value")
    try:
        if len(str(value))>40:raise ValueError("Numeric value too long")
        d=Decimal(str(value))
    except InvalidOperation as exc:
        raise ValueError("Invalid numeric value") from exc
    if not d.is_finite() or abs(d)>Decimal("10000000") or d.as_tuple().exponent < -12:
        raise ValueError("Invalid numeric value")
    return d

def route_rule_id(details,route):
    """IBKR validExchanges and marketRuleIds correspond by index."""
    exchanges=str(details.validExchanges).split(",")
    ids=str(details.marketRuleIds).split(",")
    if len(exchanges)!=len(ids) or exchanges.count(route)!=1:
        raise ValueError("No unambiguous market rule for route")
    raw=ids[exchanges.index(route)].strip()
    if not raw.isascii() or not raw.isdecimal() or len(raw)>10 or int(raw)<=0:
        raise ValueError("Market rule unavailable")
    return int(raw)

@dataclass(frozen=True)
class ExecutionRules:
    symbol:str
    con_id:int
    route:str
    multiplier:Decimal
    tiers:tuple

    @classmethod
    def from_broker(cls,details,*,symbol,con_id,route,rule_id,increments,primary_exchange=None):
        c=details.contract
        if type(con_id) is not int or con_id<=0 or (c.symbol,c.conId,c.currency)!=(symbol,con_id,"USD"):
            raise ValueError("Qualified contract identity changed")
        if c.exchange!=route or route_rule_id(details,route)!=rule_id:
            raise ValueError("Routing or market rule mismatch")
        if c.secType=="FUT":
            if symbol not in ("MES","MNQ") or route!="CME":
                raise ValueError("Unsupported futures contract")
            multiplier=decimal_value(c.multiplier)
            if multiplier!=({"MES":5,"MNQ":2}[symbol]):
                raise ValueError("Futures multiplier mismatch")
        elif c.secType=="STK":
            if route!="SMART" or not primary_exchange or c.primaryExchange!=primary_exchange:
                raise ValueError("Stock primary exchange mismatch")
            multiplier=Decimal(1)
        else:
            raise ValueError("Unsupported contract type")
        tiers=tuple((decimal_value(t.lowEdge),decimal_value(t.increment)) for t in increments)
        if (not tiers or len(tiers)>100 or tiers[0][0]!=0
            or any(edge<0 or step<=0 for edge,step in tiers)
            or any(a[0]>=b[0] for a,b in zip(tiers,tiers[1:]))):
            raise ValueError("Invalid market-rule tiers")
        return cls(symbol,con_id,route,multiplier,tiers)

    def price(self,value):
        if type(value) not in (int,float,Decimal):
            raise ValueError("Numeric order price required")
        p=decimal_value(value)
        if not 0<p<Decimal("10000000"):raise ValueError("Invalid order price")
        edge,step=next(t for t in reversed(self.tiers) if t[0]<=p)
        if (p-edge)%step!=0:raise ValueError("Price is off the qualified market-rule tick")
        return p

    def bracket(self,side,kind,quantity,entry,tp,sl):
        # Preserve existing whole-quantity safety cap. Risk/buying power and
        # fresh L1 checks remain responsibilities of the real execution owner.
        if type(quantity) is not int or not 1<=quantity<=100:
            raise ValueError("Whole quantity 1–100 required")
        if self.symbol=="MES" and quantity!=1:
            raise ValueError("MES opening quantity is fixed at 1 contract")
        if kind not in ("LIMIT","MARKET") or side not in ("BUY","SELL"):
            raise ValueError("Invalid order side/type")
        entry,tp,sl=map(self.price,(entry,tp,sl))
        if not (sl<entry<tp if side=="BUY" else tp<entry<sl):
            raise ValueError("TP and SL must be on correct sides of entry")
        return dict(entry=entry,tp=tp,sl=sl,quantity=quantity,
                    estimated_risk=abs(entry-sl)*quantity*self.multiplier,
                    estimated_reward=abs(tp-entry)*quantity*self.multiplier)
