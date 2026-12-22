"""Dedicated, manually controlled MES/MNQ/COHR paper execution client. No strategy filters."""
import asyncio
import copy
import logging
import inspect
import math
import os
import re
import sqlite3
import time
from pathlib import Path
from ib_insync import IB, Order

LOG=logging.getLogger("orderflow.visual")
AUDIT=logging.getLogger("orderflow.paper.audit")

def audit_status(t):
    o=t.order;s=t.orderStatus
    AUDIT.info("PAPER TEST | status symbol=%s order_id=%s ref=%s status=%s filled=%s remaining=%s",
               t.contract.symbol,o.orderId,o.orderRef,s.status,s.filled,s.remaining)

def audit_fill(t,fill):
    e=fill.execution
    AUDIT.info("PAPER TEST | fill symbol=%s order_id=%s ref=%s qty=%s price=%s",
               t.contract.symbol,t.order.orderId,t.order.orderRef,e.shares,e.price)

def audit_error(req,code,message,contract):
    AUDIT.info("PAPER TEST | IBKR event request=%s code=%s",req,code)
    if code in (201,202,321,411,10148,10147):
        # Private runtime log only: capture validation reason, redact account identifiers.
        AUDIT.warning("PAPER TEST | validation request=%s reason=%s",req,re.sub(r"\b(?:DU|U)[0-9]+\b","[account]",str(message)))

CLIENT=185
PREFIX="ASJRVT:"
TERMINAL={"Filled","Cancelled","ApiCancelled"}
WORKING={"Submitted","PreSubmitted"}
PENDING={"PendingSubmit","ApiPending"}
CANCELLABLE=WORKING|PENDING

INSTRUMENTS={"MES":(0.25,5),"MNQ":(0.25,2),"COHR":(0.01,1)}

def instrument(symbol):
    if not isinstance(symbol,str) or symbol not in INSTRUMENTS:
        raise ValueError("Choose MES, MNQ or COHR")
    return INSTRUMENTS[symbol]

def supported(c):
    return (c.currency=="USD" and ((c.secType=="FUT" and c.symbol in ("MES","MNQ"))
            or (c.secType=="STK" and c.symbol=="COHR")))

def tick(value,symbol="MES"):
    step,_=instrument(symbol)
    if (type(value) not in (float,int) or not math.isfinite(value) or not 0<value<1e7
        or abs(value/step-round(value/step))>1e-7):
        raise ValueError(f"{symbol} prices must be positive {step:.2f}-point ticks")
    return round(round(value/step)*step,2)

def qty(value):
    if type(value) is not int or not 1<=value<=100:
        raise ValueError("Enter a whole quantity from 1 to 100")
    return value

def levels(side,entry,tp,sl,symbol="MES"):
    entry,tp,sl=(tick(v,symbol) for v in (entry,tp,sl))
    if side not in ("BUY","SELL") or not (sl<entry<tp if side=="BUY" else tp<entry<sl):
        raise ValueError("TP and SL must be on correct sides of entry")
    return entry,tp,sl

def bracket(ids,account,ref,side,kind,n,entry,tp,sl,symbol="MES",rules=None):
    if rules is None:entry,tp,sl=levels(side,entry,tp,sl,symbol)
    else:
        values=rules.bracket(side,kind,n,entry,tp,sl)
        entry,tp,sl=(float(values[k]) for k in ("entry","tp","sl"))
    qty(n)
    if symbol=='MES' and n!=1:raise ValueError('MES opening quantity is fixed at 1 contract')
    if kind not in ("LIMIT","MARKET"):raise ValueError("Choose LIMIT or MARKET")
    a,b,c=ids
    opposite="SELL" if side=="BUY" else "BUY"
    common=dict(account=account,totalQuantity=n)
    futures=symbol in ("MES","MNQ")
    return [
      Order(orderId=a,action=side,orderType="LMT" if kind=="LIMIT" else "MKT",
            tif="GTC" if kind=="LIMIT" else "DAY",transmit=False,orderRef=ref+":ENTRY",
            outsideRth=futures or kind=="LIMIT",
            **({"lmtPrice":entry} if kind=="LIMIT" else {}),**common),
      Order(orderId=b,action=opposite,orderType="LMT",lmtPrice=tp,parentId=a,
            tif="GTC",transmit=False,orderRef=ref+":TP",outsideRth=True,**common),
      Order(orderId=c,action=opposite,orderType="STP",auxPrice=sl,parentId=a,
            tif="GTC",transmit=True,orderRef=ref+":SL",outsideRth=futures,**common)]

def assign_bracket_ids(orders,client):
    """Allocate only after all awaited preflight requests (including what-if).

    IBKR consumes an ID for the what-if order. Never send a real parent with
    an earlier ID, and always rebind both children to the final parent.
    """
    if len(orders)!=3:raise ValueError("Expected complete bracket")
    ids=[client.getReqId() for _ in range(3)]
    if any(type(x) is not int or x<=0 for x in ids) or not ids[0]<ids[1]<ids[2]:
        raise ValueError("Invalid broker order ID sequence")
    for i,o in enumerate(orders):
        o.orderId=ids[i]
        o.parentId=ids[0] if i else 0
    return orders

def owned(t):
    return t.order.clientId==CLIENT and (t.order.orderRef or "").startswith(PREFIX)

def key(t):return (t.order.clientId,t.order.orderId)

def role(t,p):
    o=t.order
    if owned(t):return o.orderRef.rsplit(":",1)[-1]
    if p and o.action==("SELL" if p.position>0 else "BUY"):
        return {"LMT":"TP","STP":"SL"}.get(o.orderType,"OTHER")
    return "ENTRY" if not p and not o.parentId else "OTHER"

def can_cancel(t,p):
    r=role(t,p)
    return (owned(t) and t.orderStatus.status in CANCELLABLE
            and (r in ("TP","SL","CLOSE") or (r=="ENTRY" and not p)))

def cancellation_group(t,p,orders):
    if not can_cancel(t,p):raise ValueError("Order not cancellable")
    if role(t,p)!="ENTRY":return [t]
    return [t]+[x for x in orders if owned(x) and x.contract.conId==t.contract.conId
                and x.order.clientId==t.order.clientId and x.order.parentId==t.order.orderId]

def sibling_exit(t,orders):
    r=role(t,None)
    if r not in ("TP","SL"):return None
    siblings=[x for x in orders if key(x)!=key(t) and owned(x)
        and x.contract.conId==t.contract.conId and x.order.account==t.order.account
        and x.order.clientId==t.order.clientId
        and x.order.orderRef.rsplit(":",1)[0]==t.order.orderRef.rsplit(":",1)[0]
        and role(x,None) in ("TP","SL") and role(x,None)!=r]
    if len(siblings)>1:raise ValueError("Multiple sibling exits; inspect IBKR")
    return siblings[0] if siblings else None

def retained_exit_order(t,p,sibling,rid,account):
    """Build one standalone exit only for a fully filled position."""
    r=role(sibling,p)
    o=sibling.order
    n=abs(float(p.position))
    if (r not in ("TP","SL") or not owned(t) or not owned(sibling)
        or not account.startswith("DU") or t.order.account!=account or o.account!=account
        or p.contract.conId!=sibling.contract.conId or p.contract.conId!=t.contract.conId
        or not math.isfinite(n) or n<1 or int(n)!=n or n>100
        or (p.contract.symbol=="MES" and n!=1)
        or any(x.orderStatus.status not in WORKING or x.orderStatus.filled!=0
               or x.order.totalQuantity!=n or x.order.action!=("SELL" if p.position>0 else "BUY")
               for x in (t,sibling))
        or o.orderType!=("LMT" if r=="TP" else "STP")):
        raise ValueError("Exact filled position and unfilled exits required; inspect IBKR")
    price=order_price(o)
    if not isinstance(price,(int,float)) or not math.isfinite(price) or not 0<price<1e7:
        raise ValueError("Invalid surviving exit price")
    return Order(account=account,action=o.action,orderType=o.orderType,
                 totalQuantity=int(n),tif=o.tif,outsideRth=True if o.orderType=="LMT" else o.outsideRth,transmit=True,
                 orderRef=PREFIX+rid+":"+r,
                 **({"lmtPrice":price} if r=="TP" else {"auxPrice":price}))

def clear_candidates(positions,orders):
    """Only ASJR pilot orders, and only when no pilot position is open."""
    if positions:raise ValueError("Open position exists; use Close position, not Clear pending")
    if any(not owned(t) for t in orders):
        raise ValueError("External pilot orders exist; inspect IBKR")
    return [t for t in orders if owned(t) and role(t,None) in ("ENTRY","TP","SL")
            and t.orderStatus.status not in TERMINAL]

def matching_completed(t,completed,account,is_supported=supported):
    """A completed record may supersede a local cache only with exact identity."""
    if not owned(t) or t.order.account!=account or not is_supported(t.contract):return None
    for x in completed:
        if (not is_supported(x.contract) or x.contract.conId!=t.contract.conId
            or x.order.account!=account or x.order.orderRef!=t.order.orderRef
            or x.orderStatus.status not in TERMINAL):continue
        perm=getattr(t.order,"permId",0)
        same_perm=bool(perm and perm==getattr(x.order,"permId",0))
        if owned(x) or same_perm:return x
    return None

def terminal_cache_filter(orders,broker_orders,completed,account,is_supported=supported):
    # A currently reported nonterminal broker order takes precedence over history.
    fresh={(t.contract.conId,t.order.orderRef) for t in broker_orders
           if t.orderStatus.status not in TERMINAL}
    return [t for t in orders if (t.contract.conId,t.order.orderRef) in fresh
            or not matching_completed(t,completed,account,is_supported)]

def order_price(o):
    return o.lmtPrice if o.orderType=="LMT" else o.auxPrice if o.orderType=="STP" else None

def can_modify(t,p):
    r=role(t,p)
    return (owned(t) and t.orderStatus.status in WORKING
            and ((r=="ENTRY" and not p and t.order.orderType=="LMT")
                 or (r=="TP" and t.order.orderType=="LMT")
                 or (r=="SL" and t.order.orderType=="STP")))

def modified_order(t,p,orders,value,price_validator=None):
    """Amend one existing order; never recreate or detach a bracket."""
    if not can_modify(t,p):raise ValueError("Order not editable")
    symbol=t.contract.symbol
    validate=price_validator or (lambda v:tick(v,symbol))
    v=validate(value)
    o=copy.copy(t.order)
    r=role(t,p)
    def same_bracket(x):
        return (owned(x) and x.contract.conId==t.contract.conId
                and x.order.clientId==o.clientId and x.order.account==o.account
                and x.order.orderRef.rsplit(":",1)[0]==o.orderRef.rsplit(":",1)[0])
    if r=="ENTRY":
        children=[x for x in orders if same_bracket(x) and x.order.parentId==o.orderId]
        tp=next((x.order.lmtPrice for x in children if role(x,p)=="TP"),None)
        sl=next((x.order.auxPrice for x in children if role(x,p)=="SL"),None)
        if ((tp is not None and not (v<tp if o.action=="BUY" else v>tp))
            or (sl is not None and not (sl<v if o.action=="BUY" else sl>v))):
            raise ValueError("Entry must remain between any remaining TP/SL levels")
    elif not p:
        parent=next((x for x in orders if same_bracket(x)
                     and x.order.orderId==o.parentId and role(x,None)=="ENTRY"),None)
        if (not parent or parent.order.orderType!="LMT"
            or parent.orderStatus.status not in WORKING|PENDING
            or parent.orderStatus.filled!=0
            or o.action!=("SELL" if parent.order.action=="BUY" else "BUY")):
            raise ValueError("Attached limit parent not confirmed; inspect IBKR")
        entry=validate(parent.order.lmtPrice)
        above=(r=="TP")== (parent.order.action=="BUY")
        if not (v>entry if above else v<entry):
            raise ValueError("Exit must be on correct side of pending entry")
    else:
        if (p.contract.conId!=t.contract.conId or o.action!=("SELL" if p.position>0 else "BUY")
            or o.totalQuantity-t.orderStatus.filled>abs(p.position)):
            raise ValueError("Exit does not match current position; inspect IBKR")
        if any(same_bracket(x) and x.order.orderId==o.parentId and role(x,p)=="ENTRY" for x in orders):
            raise ValueError("Partial entry fill; manage in IBKR or close position")
        # After fill a protective stop may cross entry to lock profit.
    if o.orderType=="LMT":
        o.lmtPrice=v
        o.outsideRth=True
    else:o.auxPrice=v
    o.transmit=True
    return o

def order_info(t,p):
    o=t.order
    price=o.lmtPrice if o.orderType=="LMT" else o.auxPrice if o.orderType=="STP" else None
    return dict(id=o.orderId,client=o.clientId,conId=t.contract.conId,contract=t.contract.localSymbol,
                role=role(t,p),side=o.action,kind=o.orderType,quantity=float(o.totalQuantity),
                filled=float(t.orderStatus.filled),status=t.orderStatus.status,
                price=price if price is not None and math.isfinite(price) and 0<price<1e7 else None,
                owned=owned(t),editable=can_modify(t,p),
                cancellable=can_cancel(t,p))

async def connect_paper(ib):
    # Installed ib_insync releases/forks can differ from online documentation.
    # The explicit positions/open-orders sync remains mandatory in every case.
    kwargs=dict(clientId=CLIENT,timeout=8,readonly=False)
    if "raiseSyncErrors" in inspect.signature(ib.connectAsync).parameters:
        kwargs["raiseSyncErrors"]=True
    await ib.connectAsync("127.0.0.1",4002,**kwargs)

class VisualTrading:
    def __init__(self,collector,runtime,demo=False):
        self.collector=collector
        self.runtime=Path(runtime)
        self.enabled=not demo and os.getenv("OF_TRADE_MODE","PAPER").upper()=="PAPER"
        self.ib=None
        self.account=None
        self.lock=asyncio.Lock()
        self.last_connect=-1e9
        self.connection_issue=""
        self.db=None
        self.paper_market=None
        self._rules={}
        self._rule_retry={}
        self._observed_contracts={}
        if self.enabled and getattr(collector,"multi",None) is not None:
            from ASJR_SharedData.paper_market import PaperMarket
            self.paper_market=PaperMarket()
        if self.enabled:
            self.db=sqlite3.connect(Path(runtime)/"visual_requests.sqlite")
            self.db.execute("CREATE TABLE IF NOT EXISTS requests(id TEXT PRIMARY KEY, action TEXT, state TEXT, ts REAL)")
            self.db.execute("CREATE TABLE IF NOT EXISTS request_targets(id TEXT, ref TEXT, PRIMARY KEY(id,ref))")
            self.db.execute("CREATE TABLE IF NOT EXISTS request_prices(id TEXT PRIMARY KEY, ref TEXT, conid INTEGER, price REAL)")
            self.db.execute("CREATE TABLE IF NOT EXISTS request_scopes(id TEXT PRIMARY KEY, symbol TEXT NOT NULL)")
            self.db.execute("CREATE TABLE IF NOT EXISTS visual_settings(key TEXT PRIMARY KEY, value INTEGER NOT NULL)")
            self.db.execute("INSERT OR IGNORE INTO visual_settings VALUES('multiple_trades',1)")
            self.db.execute("INSERT OR IGNORE INTO visual_settings VALUES('multiple_pending_orders',1)")
            self.db.commit()
            from transaction_report import schema
            schema(self.db)

    def close(self):
        if self.ib:self.ib.disconnect()
        if self.db:self.db.close()

    def secondary(self,symbol):
        multi=getattr(getattr(self,"collector",None),"multi",None)
        return multi.secondary(symbol) if getattr(self,"paper_market",None) is not None and multi is not None else None

    def supports_symbol(self,symbol):
        return isinstance(symbol,str) and (symbol in INSTRUMENTS or self.secondary(symbol) is not None)

    def supports_contract(self,c):
        if supported(c):return True
        meta=self.secondary(c.symbol)
        return bool(meta and c.secType=="STK" and c.currency=="USD" and c.conId==meta.con_id)

    def instrument(self,symbol):
        meta=self.secondary(symbol)
        if meta is None:return instrument(symbol)
        rule=getattr(self,"_rules",{}).get(meta.con_id)
        step=float(rule.tiers[0][1]) if rule else float(meta.min_tick)
        return step,1

    def entry_feed_ready(self,symbol):
        meta=self.secondary(symbol)
        if meta is None:return getattr(self,"paper_market",None) is None or self.collector.enabled.get(symbol,False)
        multi=self.collector.multi
        return multi.secondary_status(meta.con_id,multi.clock()) in ("LIVE","BACKFILLING")

    async def contract_rules(self,contract,symbol):
        if getattr(self,"paper_market",None) is None:return None
        rules=await self.paper_market.rules(self.ib,contract,self.secondary(symbol))
        self._rules[contract.conId]=rules
        return rules

    def chart_contract(self,symbol="MES"):
        self.instrument(symbol)
        meta=self.secondary(symbol)
        if meta is not None:
            from ASJR_SharedData.multi_ticker_import import stock_contract
            return meta.con_id,meta.symbol,stock_contract(meta)
        future=symbol!="COHR"
        if (not self.collector.enabled.get(symbol,False)
            or bool(self.collector.futures.get(symbol,False))!=future):
            if getattr(self,"paper_market",None) is not None:
                observed=getattr(self,"_observed_contracts",{}).get(symbol,{})
                if len(observed)==1:
                    c=copy.copy(next(iter(observed.values())))
                    c.exchange="CME" if future else "SMART"
                    if future:
                        info=self.collector.future_fill.info(symbol)
                        if info and int(info[0].rsplit(":",1)[-1])==c.conId:return c.conId,info[1],c
                    else:return c.conId,symbol,c
            return None,None,None
        active=self.collector.active.get(symbol)
        c=active[0] if active else None
        if not (c and self.supports_contract(c) and c.symbol==symbol and c.conId>0):c=None
        if future:
            info=self.collector.future_fill.info(symbol)
            cid=int(info[0].rsplit(":",1)[-1]) if info else None
            if not (c and c.exchange=="CME" and c.conId==cid):c=None
            return cid,info[1] if info else None,c
        if not (c and c.secType=="STK" and c.exchange=="SMART"):return None,None,None
        return c.conId,symbol,c

    async def validate_trading_mode(self, requested):
        """Explicit preflight only. Never switches ports, submits or cancels orders."""
        if requested not in ("PAPER","LIVE"):
            raise ValueError("Choose PAPER or LIVE")
        if requested=="LIVE":
            return dict(valid=False,account_verified=False,switch_ready=False,
                        blockers=["LIVE execution adapter not implemented or approved",
                                  "Separate live gateway, exact account, journal and risk validation required"])
        if not self.enabled:
            return dict(valid=False,account_verified=False,switch_ready=False,
                        blockers=["PAPER execution is disabled"])
        async with self.lock:
            try:
                from paper_account import broker
                positions,orders=await broker(self)
                if self.ib.managedAccounts()!=[self.account] or not re.fullmatch(r"DU[0-9]+",self.account or ""):
                    raise ValueError("PAPER account not verified")
                local_working=[t for t in self.ib.openTrades() if t.orderStatus.status not in TERMINAL]
                unresolved=len(self.unresolved())
                blockers=[]
                if positions:blockers.append("Account has open positions")
                if orders or local_working:blockers.append("Account has working orders")
                if unresolved:blockers.append("Unresolved order requests")
                return dict(valid=not blockers,account_verified=True,switch_ready=False,
                            positions=len(positions),working_orders=max(len(orders),len(local_working)),
                            unresolved=unresolved,blockers=blockers)
            except Exception:
                return dict(valid=False,account_verified=False,switch_ready=False,
                            blockers=["Fresh PAPER account reconciliation unavailable"])

    async def connect(self):
        if not self.enabled:raise ValueError("Paper execution disabled; LIVE not enabled in V1")
        if self.ib and self.ib.isConnected() and self.account:return
        if time.monotonic()-self.last_connect<5:raise ValueError(self.connection_issue or "Paper connection retry pending")
        self.last_connect=time.monotonic()
        if self.ib:self.ib.disconnect()
        self.account=None
        if getattr(self,"paper_market",None) is not None:
            self.paper_market.clear();self._rules.clear();self._rule_retry.clear()
        self.ib=IB()
        self.ib.RaiseRequestErrors=True
        try:
            await connect_paper(self.ib)
            accounts=self.ib.managedAccounts()
            if len(accounts)!=1 or not re.fullmatch(r"DU[0-9]+",accounts[0]):
                raise ValueError("Expected a single IBKR DU paper account")
            self.account=accounts[0]
            self.ib.orderStatusEvent += audit_status
            self.ib.execDetailsEvent += audit_fill
            from transaction_report import capture,capture_cached
            self.ib.execDetailsEvent += lambda trade,fill:capture(self,fill)
            self.ib.commissionReportEvent += lambda trade,fill,report:capture(self,fill)
            capture_cached(self)
            self.ib.errorEvent += audit_error
            self.connection_issue=""
            LOG.info("Visual paper client connected | clientId=%s",CLIENT)
        except Exception as exc:
            self.connection_issue="Paper connection failed ("+type(exc).__name__+")"
            # Full traceback stays in private VPS log; no account data in UI/Discord.
            LOG.exception("Visual paper handshake failed")
            self.ib.disconnect()
            raise

    async def sync(self):
        await self.connect()
        try:
            positions=await asyncio.wait_for(self.ib.reqPositionsAsync(),8)
            orders=await asyncio.wait_for(self.ib.reqAllOpenOrdersAsync(),8)
        except Exception:
            self.ib.disconnect();self.account=None
            raise ValueError("Broker reconciliation unavailable; no order sent")
        if not self.ib.isConnected():raise ValueError("Paper connection lost")
        if getattr(self,"paper_market",None) is not None and self.ib.managedAccounts()!=[self.account]:
            raise ValueError("Single DU paper account required")
        self.broker_orders=list(orders)  # fresh openOrder responses, separate from local cached trades
        ps=[p for p in positions if p.account==self.account and self.supports_contract(p.contract) and p.position]
        ts={key(t):t for t in orders if self.supports_contract(t.contract) and t.order.account in ("",self.account) and t.orderStatus.status not in TERMINAL}
        for t in self.ib.openTrades():
            if owned(t) and self.supports_contract(t.contract) and t.order.account==self.account and t.orderStatus.status not in TERMINAL:
                ts[key(t)]=t
        if getattr(self,"paper_market",None) is not None:
            observed={}
            for x in ps+list(ts.values()):
                c=x.contract
                observed.setdefault(c.symbol,{})[c.conId]=c
            self._observed_contracts=observed
        return ps,list(ts.values())

    def reconcile(self,ts,history,broker_orders=()):
        """Positive evidence only. Absence of an order does not prove its outcome."""
        evidence={}
        for t in list(history)+list(ts):
            if owned(t) and t.order.account==self.account and self.supports_contract(t.contract):
                evidence[t.order.orderRef]=t.orderStatus.status
        for rid,action,old in self.db.execute(
                "SELECT id,action,state FROM requests WHERE state IN ('sending','uncertain','pending')").fetchall():
            if action=="open":
                refs=[PREFIX+rid+":"+r for r in ("ENTRY","TP","SL")]
                statuses=[evidence.get(r) for r in refs]
                if all(x in WORKING|TERMINAL for x in statuses):
                    self.finish(rid,"acknowledged")
                elif all(x in WORKING|TERMINAL|PENDING|{"PendingCancel"} for x in statuses):
                    self.finish(rid,"pending")
            elif action=="modify":
                target=self.db.execute("SELECT ref,conid,price FROM request_prices WHERE id=?",(rid,)).fetchone()
                if target and any(self.matches_price(x,*target) for x in broker_orders):
                    self.finish(rid,"acknowledged")
                elif target and any(owned(x) and self.supports_contract(x.contract) and x.order.account==self.account
                                    and x.order.orderRef==target[0] and x.contract.conId==target[1]
                                    and x.orderStatus.status in TERMINAL for x in history):
                    self.finish(rid,"resolved_terminal")
            elif action in ("cancel","close","clear_pending"):
                refs=[r[0] for r in self.db.execute("SELECT ref FROM request_targets WHERE id=?",(rid,))]
                if refs and all(evidence.get(r) in TERMINAL for r in refs):
                    if action=="close" and evidence.get(PREFIX+rid+":CLOSE") in ("Cancelled","ApiCancelled"):
                        self.finish(rid,"resolved_terminal")
                    else:self.finish(rid,"acknowledged")

    def matches_price(self,t,ref,cid,price):
        return (owned(t) and t.order.account==self.account and self.supports_contract(t.contract)
                and t.contract.conId==cid and t.order.orderRef==ref
                and t.orderStatus.status in WORKING and order_price(t.order)==price)

    def settings(self):
        if self.db is None:return {"multiple_trades":False,"multiple_pending_orders":False}
        values=dict(self.db.execute("SELECT key,value FROM visual_settings WHERE key IN ('multiple_trades','multiple_pending_orders')"))
        # Existing databases retain the previous cross-ticker behavior.
        return {"multiple_trades":values.get("multiple_trades",0)==1,
                "multiple_pending_orders":values.get("multiple_pending_orders",1)==1}

    async def set_settings(self,d):
        if not self.enabled or self.db is None:raise ValueError("Paper execution disabled")
        allowed={"multiple_trades","multiple_pending_orders"}
        if not isinstance(d,dict) or not d or not set(d)<=allowed or any(type(x) is not bool for x in d.values()):
            raise ValueError("Paper settings must be true or false")
        async with self.lock:
            with self.db:
                for k,value in d.items():
                    self.db.execute("INSERT INTO visual_settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",(k,int(value)))
            LOG.info("Paper settings updated: %s",self.settings())
            return self.settings()

    def infer_legacy_scopes(self,trades):
        """Only infer from positively identified owned broker order references."""
        groups={}
        for t in trades:
            if not (owned(t) and self.supports_contract(t.contract) and t.order.account==self.account):
                continue
            ref=t.order.orderRef
            if re.fullmatch(r"ASJRVT:[a-f0-9-]{36}:(ENTRY|TP|SL|CLOSE)",ref):
                groups.setdefault(ref.rsplit(":",1)[0],set()).add(t.contract.symbol)
        for rid,action in self.db.execute(
                "SELECT r.id,r.action FROM requests r LEFT JOIN request_scopes s ON r.id=s.id "
                "WHERE s.id IS NULL AND r.state IN ('sending','uncertain','pending')").fetchall():
            if action=="open":
                symbols=groups.get(PREFIX+rid,set())
            else:
                targets=[r[0] for r in self.db.execute("SELECT ref FROM request_targets WHERE id=?",(rid,))]
                if action=="modify":
                    target=self.db.execute("SELECT ref FROM request_prices WHERE id=?",(rid,)).fetchone()
                    targets=[target[0]] if target else []
                if action=="close":
                    targets.append(PREFIX+rid+":CLOSE")
                candidates=[groups.get(ref.rsplit(":",1)[0],set()) for ref in targets]
                symbols=set().union(*candidates) if candidates and all(candidates) else set()
            if len(symbols)==1:
                self.db.execute("INSERT OR IGNORE INTO request_scopes VALUES(?,?)",(rid,next(iter(symbols))))
        self.db.commit()

    def unresolved(self,symbol=None,action=None):
        query=("SELECT r.state FROM requests r LEFT JOIN request_scopes s ON r.id=s.id "
               "WHERE r.state IN ('sending','uncertain','pending')")
        args=[]
        if symbol is not None and getattr(self,"paper_market",None) is None:
            query+=" AND (s.symbol=? OR s.symbol IS NULL OR s.symbol NOT IN ('MES','MNQ','COHR'))"
            args.append(symbol)
        if action is not None:
            query+=" AND r.action=?"
            args.append(action)
        return self.db.execute(query,args).fetchall()

    def modification_unresolved(self,symbol=None):
        if symbol is None:
            return bool(self.db.execute("SELECT 1 FROM requests WHERE action='modify' AND state IN ('sending','uncertain','pending') LIMIT 1").fetchone())
        return bool(self.unresolved(symbol,"modify"))

    @staticmethod
    def scope(ps,ts,symbol):
        return ([x for x in ps if x.contract.symbol==symbol],
                [x for x in ts if x.contract.symbol==symbol])

    async def reconciled(self):
        ps,ts=await self.sync()
        history=list(self.ib.trades())
        completed=[]
        completed_ok=False
        if ts or self.db.execute("SELECT 1 FROM requests WHERE state IN ('sending','uncertain','pending') LIMIT 1").fetchone():
            try:
                completed=list(await asyncio.wait_for(self.ib.reqCompletedOrdersAsync(apiOnly=True),5))
                completed_ok=True
            except Exception:
                LOG.warning("Visual completed-order reconciliation unavailable")
        # Some completed responses omit client/order ID. Match permanent ID
        # against an exact owned reference, account and contract before using it.
        trusted=[]
        for x in completed:
            if owned(x) and x.order.account==self.account and self.supports_contract(x.contract):
                trusted.append(x)
        for t in history+ts:
            x=matching_completed(t,completed,self.account,self.supports_contract)
            if x and not owned(x):
                # Copy identity only for reconciliation; never use this copy to send orders.
                evidence=copy.copy(x)
                evidence.order=copy.copy(x.order)
                evidence.order.clientId=CLIENT
                trusted.append(evidence)
        # Preserve the last observed terminal record even when the local cache is stale.
        ts=terminal_cache_filter(ts,self.broker_orders,trusted,self.account,self.supports_contract)
        def summary(trades):
            return [dict(id=t.order.orderId,client=t.order.clientId,
                         conId=t.contract.conId,ref=t.order.orderRef,
                         permId=getattr(t.order,"permId",0),status=t.orderStatus.status,
                         filled=t.orderStatus.filled)
                    for t in trades if self.supports_contract(t.contract) and t.order.account==self.account
                    and (t.order.orderRef or "").startswith(PREFIX)]
        self.reconcile_diagnostics=dict(broker_open=summary(self.broker_orders),
            local_cache=summary(history),broker_completed=summary(completed),completed_ok=completed_ok)
        self.infer_legacy_scopes(history+trusted+ts+list(self.broker_orders))
        self.reconcile(ts,history+trusted,self.broker_orders)
        return ps,ts

    def state(self,ps,ts,symbol="MES"):
        step,multiplier=self.instrument(symbol)
        cid,name,c=self.chart_contract(symbol)
        sp,st=self.scope(ps,ts,symbol)
        p=sp[0] if len(sp)==1 else None
        def position_info(x):
            return dict(conId=x.contract.conId,contract=x.contract.localSymbol,
                        quantity=float(x.position),entry=float(x.avgCost)/self.instrument(x.contract.symbol)[1],
                        side="BUY" if x.position>0 else "SELL")
        position=position_info(p) if p else None
        same=all(x.contract.conId==cid for x in sp+st)
        external=any(not owned(t) for t in st)
        settings=self.settings()
        multiple=settings["multiple_trades"]
        multiple_pending=settings["multiple_pending_orders"]
        unresolved=self.unresolved(symbol if multiple else None)
        # A pending entry or an orphan bracket on another ticker reserves the
        # single-pending slot. Protective exits on a confirmed position do not.
        # If another request is unresolved, do not assume its pending slot is free.
        other_pending=False
        if not multiple_pending:
            for t in ts:
                if t.contract.symbol==symbol or t.orderStatus.status in TERMINAL:continue
                tp=next((x for x in ps if x.contract.conId==t.contract.conId),None)
                if tp is None or role(t,tp)=="ENTRY" or not owned(t):
                    other_pending=True
                    break
            if self.unresolved():other_pending=True
        uncertain=any(r[0] in ("sending","uncertain") for r in unresolved)
        pending=any(r[0]=="pending" for r in unresolved) or any(t.orderStatus.status in PENDING|{"PendingCancel"} for t in st)
        message=""
        if len(sp)>1:message="Multiple "+symbol+" positions; manage in IBKR"
        elif not same:message="Another "+symbol+" expiry has an order/position; inspect IBKR"
        elif external:message="External "+symbol+" orders visible; manage in IBKR"
        elif uncertain:message="Prior "+symbol+" or unscoped request unresolved — inspect IBKR"
        elif pending:message="PENDING — awaiting broker acknowledgement"
        elif not c:message="Enable "+symbol+" and wait for contract resolution"
        elif not self.entry_feed_ready(symbol):message="Fresh enabled candle stream required for new entry"
        elif sp or st:message=symbol+" already has a position or working order"
        elif not multiple and (ps or ts):message="Single-trade mode: another pilot order/position exists"
        elif other_pending:message="Multiple pending orders OFF: another entry or unresolved request exists"
        def info(t):
            tp=next((x for x in ps if x.contract.conId==t.contract.conId),None)
            return dict(order_info(t,tp),editable=can_modify(t,tp) and not self.modification_unresolved(t.contract.symbol))
        rules=getattr(self,"_rules",{}).get(cid)
        if self.secondary(symbol) is not None and rules is None and not message:message="Waiting for broker market rules"
        return dict(mode="PAPER",connected=True,symbol=symbol,tick=step,multiplier=multiplier,contract=name,conId=cid,position=position,
                    tick_rules=[dict(edge=float(a),step=float(b)) for a,b in rules.tiers] if rules else [],
                    multiple_trades=multiple,multiple_pending_orders=multiple_pending,positions=[position_info(x) for x in ps],orders=[info(t) for t in ts],message=message,
                    can_open=bool(c and self.entry_feed_ready(symbol) and (self.secondary(symbol) is None or rules is not None) and not sp and not st and not unresolved and not other_pending and (multiple or not (ps or ts))),
                    can_manage=bool(same and len(sp)<=1 and not external),
                    can_clear=bool(not ps and not any(not owned(t) for t in ts) and (self.unresolved() or any(owned(t) for t in ts))),
                    clear_ids=sorted(t.order.orderId for t in ts if owned(t) and role(t,None) in ("ENTRY","TP","SL")),
                    uncertain=uncertain,pending=pending,
                    reconciliation=getattr(self,"reconcile_diagnostics",{}))

    async def get(self,symbol="MES"):
        from maintenance import active,blocked_message
        self.instrument(symbol)
        if active():
            return dict(mode="PAPER",connected=False,can_open=False,can_manage=False,position=None,orders=[],message=blocked_message())
        async with self.lock:
            try:
                ps,ts=await self.reconciled()
                if getattr(self,"paper_market",None) is not None:
                    cid,_,c=self.chart_contract(symbol)
                    if c and self.entry_feed_ready(symbol):
                        self.paper_market.select_quote(self.ib,c)
                    else:self.paper_market.stop_quote()
                    if c and time.monotonic()>=self._rule_retry.get(cid,0):
                        try:await self.contract_rules(c,symbol)
                        except Exception:
                            self._rules.pop(cid,None);self._rule_retry[cid]=time.monotonic()+30
                return self.state(ps,ts,symbol=symbol)
            except Exception as exc:
                LOG.warning("Visual connection: %s",type(exc).__name__)
                return dict(mode="PAPER",connected=False,can_open=False,can_manage=False,position=None,orders=[],
                            message=str(exc) if isinstance(exc,ValueError) else (self.connection_issue or "Paper Gateway unavailable"))

    def record(self,rid,action,symbol):
        if not isinstance(rid,str) or not re.fullmatch(r"[a-f0-9-]{36}",rid):raise ValueError("Request ID required")
        try:
            with self.db:
                self.db.execute("INSERT INTO requests VALUES(?,?,?,?)",(rid,action,"sending",time.time()))
                self.db.execute("INSERT INTO request_scopes VALUES(?,?)",(rid,symbol))
        except sqlite3.IntegrityError:raise ValueError("Duplicate request; inspect broker state")
        LOG.info("Paper request %s %s sending",action,symbol)

    def finish(self,rid,state):
        self.db.execute("UPDATE requests SET state=? WHERE id=?",(state,rid));self.db.commit()
        info=self.db.execute("SELECT r.action,s.symbol FROM requests r LEFT JOIN request_scopes s ON r.id=s.id WHERE r.id=?",(rid,)).fetchone()
        if info:LOG.info("Paper request %s %s %s",info[0],info[1] or "*",state)

    def targets(self,rid,trades):
        self.db.executemany("INSERT OR IGNORE INTO request_targets VALUES(?,?)",
                           [(rid,t.order.orderRef) for t in trades])
        self.db.commit()

    async def ack(self,trades):
        end=time.monotonic()+8
        while time.monotonic()<end and self.ib.isConnected():
            if any(t.orderStatus.status in ("Cancelled","ApiCancelled","Inactive") for t in trades):
                raise ValueError("Broker rejected or cancelled order; inspect IBKR")
            if all(t.orderStatus.status in WORKING|{"Filled"} for t in trades):return "acknowledged"
            await asyncio.sleep(.1)
        if self.ib.isConnected() and all(t.orderStatus.status in WORKING|PENDING|{"Filled"} for t in trades):
            return "pending"
        raise ValueError("Broker acknowledgement uncertain; inspect IBKR")

    async def cancel_wait(self,trades):
        for t in trades:
            if not owned(t):raise ValueError("External order cannot be cancelled here")
        for t in trades:
            if t.orderStatus.status not in TERMINAL:self.ib.cancelOrder(t.order)
        end=time.monotonic()+8
        while time.monotonic()<end and self.ib.isConnected():
            if all(t.orderStatus.status in TERMINAL for t in trades):return
            await asyncio.sleep(.1)
        raise ValueError("Cancellation not confirmed; inspect IBKR")

    async def cancel_retain_exit(self,rid,t,sibling,p,replacement):
        """One explicit operator command, never retry uncertain outcomes."""
        from paper_account import broker
        symbol=p.contract.symbol
        cid=p.contract.conId
        original_quantity=float(p.position)
        self.targets(rid,[t,sibling])
        await self.cancel_wait([t])
        # IBKR may cancel the OCA sibling asynchronously. Never replace
        # while any previous exit could still execute.
        deadline=time.monotonic()+8
        while time.monotonic()<deadline and self.ib.isConnected():
            if sibling.orderStatus.status in TERMINAL:break
            await asyncio.sleep(.1)
        if t.orderStatus.status not in ("Cancelled","ApiCancelled") or t.orderStatus.filled!=0:
            raise ValueError("Selected exit cancellation not confirmed; no replacement sent")
        ps,ts=await broker(self)
        current=[x for x in ps if x.contract.symbol==symbol or x.contract.conId==cid]
        working=[x for x in ts if x.contract.symbol==symbol or x.contract.conId==cid]
        local=[x for x in self.ib.openTrades() if (x.contract.symbol==symbol or x.contract.conId==cid)
               and x.orderStatus.status not in TERMINAL]
        if len(current)!=1 or current[0].contract.conId!=cid or float(current[0].position)!=original_quantity:
            raise ValueError("Position changed; no replacement sent; inspect IBKR")
        # If the other exit is still confirmed working, do not duplicate it.
        if (len(working)==1 and key(working[0])==key(sibling) and
            working[0].order.orderRef==sibling.order.orderRef and
            working[0].order.account==self.account and
            working[0].orderStatus.status in WORKING and working[0].orderStatus.filled==0 and
            working[0].order.totalQuantity==replacement.totalQuantity and
            working[0].order.action==replacement.action and
            order_price(working[0].order)==order_price(replacement) and
            all(key(x)==key(sibling) for x in local)):
            return "acknowledged"
        if (sibling.orderStatus.status not in ("Cancelled","ApiCancelled") or
            sibling.orderStatus.filled!=0 or working or local):
            raise ValueError("Sibling cancellation not positively confirmed; no replacement sent; inspect IBKR")
        replacement.orderId=self.ib.client.getReqId()
        self.db.execute("INSERT OR IGNORE INTO request_targets VALUES(?,?)",(rid,replacement.orderRef))
        self.db.commit()
        new=self.ib.placeOrder(sibling.contract,replacement)
        outcome=await self.ack([new])
        if outcome!="acknowledged":raise ValueError("Replacement exit acknowledgement uncertain; inspect IBKR")
        return outcome

    async def clear_pending(self,d,symbol,ps,ts):
        """Called under the execution lock; never global-cancel or place an order."""
        if d.get("confirmed") is not True:raise ValueError("Confirm clearing all ASJR pending orders")
        group=clear_candidates(ps,ts)
        expected=d.get("expected_ids")
        if not isinstance(expected,list) or any(type(x) is not int for x in expected):
            raise ValueError("Expected order list required")
        if sorted(expected)!=sorted(t.order.orderId for t in group):
            raise ValueError("Pending orders changed; refresh and confirm again")
        if not group:
            # Reconciled just before entry; missing evidence remains blocked.
            state=self.state(ps,ts,symbol)
            return {"accepted":state["can_open"],"outcome":"pending" if state["uncertain"] or state["pending"] else "acknowledged","state":state}
        fresh={key(t):t for t in self.broker_orders if owned(t) and self.supports_contract(t.contract)
               and t.order.account==self.account and t.orderStatus.status not in TERMINAL}
        parents=[t for t in group if role(t,None)=="ENTRY"]
        if not parents:
            raise ValueError("No open entry parent confirmed; inspect orphan exits in IBKR")
        if any(key(t) not in fresh for t in parents):
            raise ValueError("Entry is not confirmed open by IBKR; inspect pending/completed orders in IBKR")
        rid=d.get("request_id")
        symbols={t.contract.symbol for t in group}
        self.record(rid,"clear_pending",next(iter(symbols)) if len(symbols)==1 else "*")
        self.targets(rid,group)
        try:
            # Cancel entry first. Do not remove protection if it fills during cancellation.
            for t in parents:
                t=fresh[key(t)]
                if t.orderStatus.status!="PendingCancel":
                    self.ib.cancelOrder(t.order)
            end=time.monotonic()+8
            while time.monotonic()<end and self.ib.isConnected():
                ps2,ts2=await self.reconciled()
                if ps2:raise ValueError("Entry filled during cancellation; protection retained; inspect IBKR")
                if any(not owned(t) for t in ts2):
                    raise ValueError("External order appeared; inspect IBKR")
                if any(role(t,None)=="ENTRY" for t in ts2):
                    await asyncio.sleep(.25);continue
                # Parent absence alone is not proof of cancellation. Require positive status.
                completed=list(await asyncio.wait_for(self.ib.reqCompletedOrdersAsync(apiOnly=True),5))
                known=list(self.ib.trades())+completed
                if not all(any(owned(x) and self.supports_contract(x.contract) and x.order.account==self.account
                               and x.order.orderRef==t.order.orderRef and x.contract.conId==t.contract.conId
                               and x.orderStatus.status in ("Cancelled","ApiCancelled")
                               and float(x.orderStatus.filled)==0 for x in known) for t in parents):
                    await asyncio.sleep(.25);continue
                if ts2:
                    # Recheck exact bracket membership, do not touch a newly appeared order.
                    parent_keys={(t.contract.conId,t.order.orderId,t.order.orderRef.rsplit(":",1)[0]) for t in parents}
                    allowed={key(t) for t in group}
                    children=[t for t in ts2 if key(t) in allowed and role(t,None) in ("TP","SL")
                              and (t.contract.conId,t.order.parentId,t.order.orderRef.rsplit(":",1)[0]) in parent_keys]
                    if len(children)!=len(ts2):raise ValueError("Unexpected order remains; inspect IBKR")
                    broker={key(t):t for t in self.broker_orders if owned(t) and t.order.account==self.account}
                    for t in children:
                        if key(t) in broker and t.orderStatus.status not in TERMINAL|{"PendingCancel"}:
                            self.ib.cancelOrder(broker[key(t)].order)
                    await asyncio.sleep(.25);continue
                state=self.state(ps2,ts2,symbol)
                # Reconciliation must also positively resolve the journal targets.
                result=self.db.execute("SELECT state FROM requests WHERE id=?",(rid,)).fetchone()[0]
                if result=="acknowledged":
                    return {"accepted":True,"outcome":"acknowledged","state":state}
                await asyncio.sleep(.25)
            self.finish(rid,"pending")
            return {"accepted":False,"outcome":"pending","state":self.state(*(await self.reconciled()),symbol=symbol)}
        except BaseException:
            self.finish(rid,"uncertain")
            raise

    def preflight_not_sent(self,rid):
        return bool(getattr(self,"paper_market",None) is not None and self.db is not None and isinstance(rid,str)
                    and not self.db.execute("SELECT 1 FROM requests WHERE id=?",(rid,)).fetchone())

    async def remove_ticker(self,d):
        """Serialize registry removal with every order action on this single owner."""
        multi=getattr(self.collector,"multi",None)
        if not self.enabled or getattr(self,"paper_market",None) is None or multi is None:
            raise ValueError("PAPER broker verification required")
        if not isinstance(d,dict) or set(d)!={"action","symbol","revision"} or d["action"]!="remove":
            raise ValueError("Invalid removal request")
        async with self.lock:
            from paper_account import broker
            meta=multi.secondary(d["symbol"])
            if meta is None or d["revision"]!=multi.registry.revision:
                raise ValueError("Registry changed; reload")
            await self.reconciled()
            if self.unresolved():raise ValueError("Resolve outstanding broker requests first")
            ps,ts=await broker(self)
            if any(x.contract.conId==meta.con_id or x.contract.symbol==meta.symbol for x in ps+ts):
                raise ValueError("Ticker has a position or working order")
            if any((x.contract.conId==meta.con_id or x.contract.symbol==meta.symbol)
                   and x.orderStatus.status not in TERMINAL for x in self.ib.openTrades()):
                raise ValueError("Ticker has an unresolved local order")
            multi.remove_verified(meta,d["revision"])
            self._rules.pop(meta.con_id,None);self._rule_retry.pop(meta.con_id,None)

    async def command(self,d):
        if not isinstance(d,dict):raise ValueError("JSON object required")
        a,rid=d.get("action"),d.get("request_id")
        symbol=d.get("symbol","MES")
        self.instrument(symbol)
        if a=="open" and getattr(self,"paper_market",None) is not None and not (self.runtime/"enable_mckv2_paper_execution").is_file():
            raise ValueError("PAPER opening permission disabled")
        if getattr(self,"paper_market",None) is not None and d.get("confirmed") is not True:
            raise ValueError("Explicit manual confirmation required")
        if a=="open" and symbol=="MES" and (type(d.get("quantity")) is not int or d["quantity"]!=1):
            raise ValueError("MES opening quantity is fixed at 1 contract")
        async with self.lock:
            from maintenance import active,blocked_message
            if active() and a=="open":
                LOG.warning("Paper order blocked: scheduled IBKR maintenance")
                raise ValueError(blocked_message())
            ps,ts=await self.reconciled()
            if a=="clear_pending":return await self.clear_pending(d,symbol,ps,ts)
            state=self.state(ps,ts,symbol)
            cid,name,c=self.chart_contract(symbol)
            if not c or type(d.get("conId")) is not int or d["conId"]!=cid:raise ValueError("Chart contract changed")
            ps,ts=self.scope(ps,ts,symbol)
            p=ps[0] if len(ps)==1 else None
            if a=="open":
                if not state["can_open"]:raise ValueError(state["message"] or "One active bracket per ticker; check paper trading settings")
                rules=await self.contract_rules(c,symbol)
                if rules is not None:
                    if self.collector.selected!=symbol or not self.entry_feed_ready(symbol):
                        raise ValueError("Selected instrument or market feed changed")
                    market=self.collector.snapshot(symbol,5)
                    if market.get("status")!="RECEIVING" or market.get("demo") or market.get("error"):
                        raise ValueError("Fresh broker market data required")
                    age=market.get("age")
                    if type(age) not in (int,float) or not math.isfinite(age) or not 0<=age<=30:
                        raise ValueError("Market data stale")
                    if self.secondary(symbol) is not None and market.get("con_id")!=cid:
                        raise ValueError("Chart contract changed")
                    bid,ask=await self.paper_market.quote(self.ib,c)
                    rules.bracket(d.get("side"),d.get("kind"),d.get("quantity"),d.get("entry"),d.get("tp"),d.get("sl"))
                    if d.get("kind")=="MARKET":
                        mark=ask if d.get("side")=="BUY" else bid
                        if not (d["sl"]<mark<d["tp"] if d["side"]=="BUY" else d["tp"]<mark<d["sl"]):
                            raise ValueError("Market quote moved outside bracket; adjust and confirm again")
                    if self.collector.selected!=symbol or self.chart_contract(symbol)[0]!=cid or not self.entry_feed_ready(symbol):
                        raise ValueError("Instrument changed while checking quote")
                if d.get("kind")=="MARKET" and c.secType=="STK":
                    from paper_account import require_market_session
                    await require_market_session(self,c)
                orders=bracket([0,0,0],self.account,PREFIX+str(rid),
                               d.get("side"),d.get("kind"),d.get("quantity"),d.get("entry"),d.get("tp"),d.get("sl"),symbol,rules=rules)
                if rules is not None:
                    await self.paper_market.buying_power(self.ib,c,orders[0])
                    ps,ts=await self.reconciled()
                    if not self.state(ps,ts,symbol)["can_open"]:raise ValueError("Broker state changed; confirm again")
                    bid,ask=await self.paper_market.quote(self.ib,c)
                    if d.get("kind")=="MARKET":
                        mark=ask if d.get("side")=="BUY" else bid
                        if not (d["sl"]<mark<d["tp"] if d["side"]=="BUY" else d["tp"]<mark<d["sl"]):
                            raise ValueError("Market moved outside bracket; adjust and confirm again")
            elif a in ("modify","cancel","close"):
                if a in ("cancel","close") and d.get("confirmed") is not True:
                    raise ValueError("Explicit cancellation/close confirmation required")
                if not state["can_manage"]:raise ValueError(state["message"] or "Cannot manage current order state")
                if a=="close":
                    if not p:raise ValueError("No open position")
                    if d.get("expected_quantity")!=float(p.position):raise ValueError("Position size changed; confirm again")
                    from paper_account import prepare_contract,close_policy
                    if any(role(x,p)=="CLOSE" for x in ts):raise ValueError("Close order already working; manage it before resubmitting")
                    # Do not send a second close while a previous close outcome is unknown.
                    if self.db.execute("SELECT 1 FROM requests WHERE action IN ('close','account_cleanup') AND state IN ('sending','uncertain','pending') LIMIT 1").fetchone():
                        raise ValueError("Prior close request unresolved; verify in IBKR before submitting another")
                    exit_contract=await prepare_contract(self,p)
                    exit_policy=await close_policy(self,exit_contract,d.get("limit_price"))
                else:
                    t=next((x for x in ts if owned(x) and x.contract.conId==cid and x.order.orderId==d.get("order_id")),None)
                    allowed=CANCELLABLE if a=="cancel" else WORKING
                    if not t or t.orderStatus.status not in allowed:raise ValueError("Order not "+("cancellable" if a=="cancel" else "editable"))
                    r=role(t,p)
                    if r not in ("ENTRY","TP","SL","CLOSE") or (r=="CLOSE" and a!="cancel"):raise ValueError("Unsupported order")
                    if r=="ENTRY" and p:raise ValueError("Partial entry fill; manage in IBKR or close position")
                    if a=="cancel":
                        if d.get("expected_role")!=r:raise ValueError("Order role changed; confirm again")
                        group=cancellation_group(t,p,ts)
                        sibling=sibling_exit(t,ts) if getattr(self,"paper_market",None) is not None else None
                        if sibling is not None:
                            if not p or any(role(x,p)=="ENTRY" for x in ts):
                                raise ValueError("Linked exits on pending/partial entry: edit levels or cancel entry; independent cancellation requires filled position")
                            if d.get("retain_other_exit") is not True:
                                raise ValueError("Confirm cancel and retain opposite exit in V2")
                            if len(ts)!=2:
                                raise ValueError("Exact two working exits required")
                            fresh={key(x):x for x in self.broker_orders if owned(x) and x.order.account==self.account and x.contract.conId==cid}
                            if any(key(x) not in fresh or fresh[key(x)].order.orderRef!=x.order.orderRef for x in (t,sibling)):
                                raise ValueError("Both exits must be confirmed open by IBKR")
                            t,sibling=fresh[key(t)],fresh[key(sibling)]
                            replacement=retained_exit_order(t,p,sibling,rid,self.account)
                    if a=="modify":
                        if self.modification_unresolved(symbol):
                            raise ValueError("Previous price modification unresolved; inspect IBKR")
                        fresh=next((x for x in self.broker_orders if key(x)==key(t)
                                    and x.order.orderRef==t.order.orderRef
                                    and x.contract.conId==cid and x.order.account==self.account),None)
                        if not fresh:raise ValueError("Order not confirmed open by IBKR")
                        t=fresh
                        rules=await self.contract_rules(c,symbol)
                        if rules is not None:
                            ps,ts=self.scope(*(await self.reconciled()),symbol)
                            p=ps[0] if len(ps)==1 else None
                            if len(ps)>1 or any(not owned(x) or x.contract.conId!=cid for x in ts):
                                raise ValueError("Broker state changed; confirm again")
                            t=next((x for x in self.broker_orders if owned(x) and x.contract.conId==cid
                                    and x.order.orderId==d.get("order_id") and x.order.account==self.account),None)
                            if not t or not can_modify(t,p):raise ValueError("Order state changed; confirm again")
                        validate=(lambda v:float(rules.price(v))) if rules else (lambda v:tick(v,symbol))
                        v=validate(d.get("price"))
                        if validate(d.get("expected_price"))!=order_price(t.order):
                            raise ValueError("Order price changed; refresh and drag again")
                        o=modified_order(t,p,self.broker_orders,v,validate)
            else:raise ValueError("Unknown action")
            if a=="open" and getattr(self,"paper_market",None) is not None and (self.collector.selected!=symbol or self.chart_contract(symbol)[0]!=cid or not self.entry_feed_ready(symbol)):
                raise ValueError("Instrument changed; confirm again")
            if a=="open" and active():
                LOG.warning("Paper order blocked: scheduled IBKR maintenance")
                raise ValueError(blocked_message())
            if a=="open":assign_bracket_ids(orders,self.ib.client)
            self.record(rid,"cancel_retain" if a=="cancel" and sibling is not None else a,symbol)
            started=time.monotonic()
            AUDIT.info("PAPER TEST | action=%s symbol=%s request=%s sending",a,symbol,rid)
            outcome="acknowledged"
            close_working=False
            try:
                if a=="open":
                    submitted=[self.ib.placeOrder(c,o) for o in orders]
                    outcome=await self.ack(submitted)
                elif a=="modify":
                    self.db.execute("INSERT INTO request_prices VALUES(?,?,?,?)",(rid,o.orderRef,cid,v))
                    self.db.commit()
                    self.ib.placeOrder(t.contract,o)
                    # Fresh broker openOrder response at exact price, not cached local order.
                    await asyncio.sleep(.25)
                    await self.sync()
                    if not any(key(x)==key(t) and self.matches_price(x,o.orderRef,cid,v)
                               for x in self.broker_orders):
                        outcome="pending"
                elif a=="cancel":
                    if sibling is not None:outcome=await self.cancel_retain_exit(rid,t,sibling,p,replacement)
                    else:
                        self.targets(rid,group)
                        await self.cancel_wait(group)
                elif a=="close":
                    # Use the same contract qualification and exit routine as the verified account flatten.
                    from paper_account import close_one
                    # Wait for cancellation, then reconcile position again; TP/SL could fill during cancel.
                    await self.cancel_wait(ts)
                    ps2,ts2=self.scope(*(await self.sync()),symbol)
                    if ts2:raise ValueError("Working orders remain for this ticker; no market exit sent")
                    if ps2:
                        if len(ps2)!=1 or ps2[0].contract.conId!=cid:raise ValueError("Position changed; inspect IBKR")
                        p2=ps2[0]
                        if p2.position*p.position<=0 or abs(p2.position)>abs(p.position):raise ValueError("Position direction or size changed; inspect IBKR")
                        n=abs(p2.position)
                        if not n or int(n)!=n:raise ValueError("Unexpected position quantity")
                        result=await close_one(self,p2,exit_contract,rid,order_ref=PREFIX+rid+":CLOSE",
                                        on_submit=lambda t:self.targets(rid,[t]),policy=exit_policy)
                        outcome="acknowledged"
                        close_working=result=="working"
                self.finish(rid,outcome)
                AUDIT.info("PAPER TEST | action=%s symbol=%s request=%s outcome=%s elapsed_ms=%d",a,symbol,rid,outcome,int((time.monotonic()-started)*1000))
                return {"accepted":outcome=="acknowledged","outcome":outcome,"close_working":close_working,"state":self.state(*(await self.reconciled()),symbol=symbol)}
            except BaseException as exc:
                self.finish(rid,"uncertain")
                AUDIT.warning("PAPER TEST | action=%s symbol=%s request=%s uncertain elapsed_ms=%d error=%s",a,symbol,rid,int((time.monotonic()-started)*1000),type(exc).__name__)
                raise
