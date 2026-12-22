"""Explicit account-wide DU paper cleanup; shares the VisualTrading client and lock."""
import asyncio
import hashlib
import logging
import json
import math
import re
import time
from ib_insync import Order, ExecutionFilter
from visual_trading import CLIENT, TERMINAL
from maintenance import active

AUDIT=logging.getLogger('orderflow.paper.audit')

def identity(t):
    o=t.order
    return [int(o.clientId),int(o.orderId),int(getattr(o,"permId",0) or 0),int(t.contract.conId)]

def qty(p):
    return float(p.position)

def number(v):
    try:v=float(v)
    except (TypeError,ValueError):return None
    return v if math.isfinite(v) and abs(v)<1e100 else None

def position_row(p):
    c=p.contract
    return dict(conId=c.conId,symbol=c.symbol,contract=c.localSymbol or c.symbol,
                type=c.secType,currency=c.currency,quantity=qty(p),avgCost=number(p.avgCost))

def order_row(t):
    o=t.order;s=t.orderStatus;c=t.contract
    return dict(key=identity(t),conId=c.conId,symbol=c.symbol,contract=c.localSymbol or c.symbol,
                side=o.action,type=o.orderType,quantity=number(o.totalQuantity),status=s.status,
                filled=number(s.filled),price=number(o.lmtPrice if o.orderType=="LMT" else o.auxPrice if o.orderType=="STP" else None),
                cancellable=o.clientId==CLIENT and o.orderId>0 and s.status!="PendingCancel")

def fingerprint(ps,ts):
    data=[sorted((p.contract.conId,qty(p)) for p in ps),
          sorted((identity(t),t.orderStatus.status,number(t.order.totalQuantity),number(t.orderStatus.filled),
                  number(t.order.lmtPrice),number(t.order.auxPrice)) for t in ts)]
    return hashlib.sha256(json.dumps(data,separators=(",",":")).encode()).hexdigest()

def same_order(t,old,account):
    if t.order.account!=account or t.contract.conId!=old.contract.conId:return False
    a,b=t.order,old.order
    if b.permId:return a.permId==b.permId
    return (a.clientId==b.clientId and a.orderId==b.orderId and bool(b.orderRef)
            and a.orderRef==b.orderRef)

def safe_position(p):
    n=qty(p)
    return p.contract.conId>0 and p.contract.secType in ("STK","FUT") and math.isfinite(n) and n!=0 and (p.contract.secType!="FUT" or int(n)==n)

async def broker(v):
    await v.connect()
    if not v.enabled or not re.fullmatch(r"DU[0-9]+",v.account or "") or v.ib.managedAccounts()!=[v.account]:
        raise ValueError("Single DU paper account required")
    ps=await asyncio.wait_for(v.ib.reqPositionsAsync(),8)
    ts=await asyncio.wait_for(v.ib.reqAllOpenOrdersAsync(),8)
    if not v.ib.isConnected():raise ValueError("Paper connection lost")
    if any(t.order.account not in ("",v.account) for t in ts):raise ValueError("Unexpected account in broker orders")
    return ([p for p in ps if p.account==v.account and qty(p)],
            [t for t in ts if t.orderStatus.status not in TERMINAL])

def positive(v):
    n=number(v)
    return n if n is not None and n>0 else None

def completed_fill(t):
    row=order_row(t)
    o=t.order;s=t.orderStatus
    n=positive(getattr(s,"filled",None)) or positive(getattr(o,"filledQuantity",None))
    row.update(quantity=positive(o.totalQuantity) or n,filled=n,
               price=positive(getattr(s,"avgFillPrice",None)),
               time=str(getattr(getattr(t,"orderState",None),"completedTime","") or ""),
               cancellable=False)
    return row

def merge_executions(rows,executions,account):
    groups={}
    for fill in executions:
        e,c=fill.execution,fill.contract
        if e.acctNumber!=account or not positive(e.shares):continue
        key=(int(e.permId),int(c.conId)) if e.permId>0 else ("exec",str(e.execId))
        group=groups.setdefault(key,dict(items={},contract=c))
        group["items"][str(e.execId)]=e
    for group in groups.values():
        items=list(group["items"].values());c=group["contract"]
        e=max(items,key=lambda x:positive(getattr(x,"cumQty",None)) or 0)
        cumulative=positive(getattr(e,"cumQty",None))
        n=cumulative or sum(float(x.shares) for x in items)
        avg=positive(getattr(e,"avgPrice",None)) if cumulative else None
        if avg is None and len(items)==1:avg=positive(e.price)
        stamp=max(str(getattr(x,"time","") or "") for x in items)
        row=next((r for r in rows if e.permId>0 and r["key"][2]==e.permId and r["conId"]==c.conId),None)
        if row is None:
            rows.append(dict(key=[e.clientId,e.orderId,e.permId,c.conId],conId=c.conId,symbol=c.symbol,
                contract=c.localSymbol or c.symbol,side=e.side,type="Execution",quantity=None,status="Execution",
                filled=n,price=avg,time=stamp,cancellable=False))
        else:
            if row["filled"] is None or n>=row["filled"]:
                row["filled"]=n
                if avg is not None:row["price"]=avg
            if row["status"]=="Filled" and row["quantity"] is None:row["quantity"]=row["filled"]
            if not row["time"]:row["time"]=stamp
    return rows

async def snapshot(v,include_fills=True):
    ps,ts=await broker(v)
    fills=[];fill_status="not requested"
    if include_fills:
        try:
            completed=await asyncio.wait_for(v.ib.reqCompletedOrdersAsync(apiOnly=False),8)
            for t in completed:
                if t.order.account==v.account and t.orderStatus.status=="Filled":
                    fills.append(completed_fill(t))
            fill_status="Broker completed orders (available history, not lifetime)"
        except Exception:
            fill_status="Completed orders unavailable"
        try:
            executions=await asyncio.wait_for(v.ib.reqExecutionsAsync(ExecutionFilter(acctCode=v.account)),8)
            merge_executions(fills,executions,v.account)
            fill_status+="; matched execution details when available"
        except Exception:fill_status+="; execution history unavailable"
    unresolved=[dict(action=a,state=s,symbol=sym or "*") for a,s,sym in v.db.execute(
        """SELECT r.action,r.state,s.symbol FROM requests r LEFT JOIN request_scopes s ON r.id=s.id
           WHERE r.state IN ('pending','uncertain','sending') ORDER BY r.ts DESC LIMIT 100""")]
    return dict(mode="PAPER",token=fingerprint(ps,ts),positions=[position_row(p) for p in ps],
                orders=[order_row(t) for t in ts],filled=fills,fill_status=fill_status,unresolved=unresolved)

async def wait_cancel(v,targets,timeout=30):
    deadline=time.monotonic()+timeout
    while time.monotonic()<deadline:
        if not v.ib.isConnected():raise ValueError("Connection lost during cancellation")
        ps,ts=await broker(v)
        if not any(same_order(t,old,v.account) or identity(t)==identity(old) for t in ts for old in targets):
            completed=await asyncio.wait_for(v.ib.reqCompletedOrdersAsync(apiOnly=False),8)
            evidence=list(v.ib.trades())+list(completed)
            if all(any(same_order(t,old,v.account) and t.orderStatus.status in ("Cancelled","ApiCancelled","Filled")
                       for t in evidence) for old in targets):return ps,ts
        await asyncio.sleep(.5)
    raise ValueError("Cancellation not positively confirmed; inspect IBKR; no retry")

async def prepare_contract(v,p):
    import copy
    if not safe_position(p):raise ValueError("Unsupported position; close directly in IBKR")
    c=copy.copy(p.contract)
    if c.secType=="STK":c.exchange="SMART"
    elif not c.exchange:c.exchange=c.primaryExchange or "CME"
    qualified=await asyncio.wait_for(v.ib.qualifyContractsAsync(c),10)
    if len(qualified)!=1 or qualified[0].conId!=p.contract.conId:
        raise ValueError("Exact closing contract could not be qualified")
    return qualified[0]

def market_session_open(details,now=None):
    """Use broker contract liquid-hours calendar, including holidays/early closes."""
    from datetime import datetime,timezone
    from zoneinfo import ZoneInfo
    now=now or datetime.now(timezone.utc)
    zone=getattr(details,"timeZoneId","")
    if zone in ("EST","EDT","US/Eastern"):zone="America/New_York"
    try:
        tz=ZoneInfo(zone)
        for item in details.liquidHours.split(";"):
            if not item or item.endswith(":CLOSED"):continue
            left,right=item.split("-")
            start=datetime.strptime(left,"%Y%m%d:%H%M").replace(tzinfo=tz)
            end=datetime.strptime(right,"%Y%m%d:%H%M").replace(tzinfo=tz)
            if start<=now<end:return True
    except (AttributeError,ValueError,KeyError,TypeError):return False
    return False

async def require_market_session(v,c):
    if c.secType!="STK":return
    try:
        details=await asyncio.wait_for(v.ib.reqContractDetailsAsync(c),8)
        matches=[d for d in details if d.contract.conId==c.conId]
    except Exception as exc:
        raise ValueError("Stock regular session unverified; no market order sent") from exc
    if len(matches)!=1 or not market_session_open(matches[0]):
        raise ValueError("Stock market orders require regular trading hours; use an eligible Outside RTH limit order in IBKR. No new market order sent.")

async def close_policy(v,c,limit_price=None):
    if limit_price is None:
        await require_market_session(v,c)
        return dict(orderType="MKT",tif="DAY",outsideRth=c.secType=="FUT")
    if c.secType!="STK" or c.currency!="USD" or c.exchange!="SMART":
        raise ValueError("Outside RTH limit close requires a USD SMART stock")
    if type(limit_price) not in (int,float) or not math.isfinite(limit_price) or not 0<limit_price<1e7:
        raise ValueError("Confirm a valid positive closing limit price")
    from ASJR_SharedData.paper_market import PaperMarket
    market=getattr(v,"paper_market",None) or PaperMarket()
    rules=await market.rules(v.ib,c)
    return dict(orderType="LMT",lmtPrice=float(rules.price(limit_price)),tif="GTC",outsideRth=True)

async def close_one(v,p,c,rid,order_ref=None,on_submit=None,limit_price=None,policy=None):
    policy=policy if policy is not None else await close_policy(v,c,limit_price)
    if policy["orderType"]=="MKT":await require_market_session(v,c)
    ps,ts=await broker(v)
    if any(t.contract.conId==c.conId for t in ts):raise ValueError("Open orders remain for position; no exit sent")
    found=[x for x in ps if x.contract.conId==c.conId]
    if not found:return "acknowledged"
    if len(found)!=1 or qty(found[0])!=qty(p):raise ValueError("Position changed; refresh and confirm")
    n=abs(qty(p))
    o=Order(orderId=v.ib.client.getReqId(),account=v.account,action="SELL" if qty(p)>0 else "BUY",
            totalQuantity=int(n) if n.is_integer() else n,
            transmit=True,orderRef=order_ref or "ASJRACCOUNT:"+rid+":"+str(c.conId),**policy)
    AUDIT.info("PAPER TEST | close contract symbol=%s conId=%s exchange=%s localSymbol=%s type=%s outsideRth=%s limit=%s",c.symbol,c.conId,c.exchange,c.localSymbol,o.orderType,o.outsideRth,policy.get("lmtPrice"))
    trade=v.ib.placeOrder(c,o)
    if on_submit is not None:on_submit(trade)
    deadline=time.monotonic()+30
    while time.monotonic()<deadline and v.ib.isConnected():
        if trade.orderStatus.status=="Filled":
            ps,ts=await broker(v)
            if not any(x.contract.conId==c.conId for x in ps):return "acknowledged"
        if trade.orderStatus.status in ("Cancelled","ApiCancelled","Inactive"):
            raise ValueError("Close order not filled; inspect IBKR")
        if o.orderType=="LMT" and trade.orderStatus.status in ("Submitted","PreSubmitted"):
            ps,ts=await broker(v)
            if any(same_order(t,trade,v.account) and t.orderStatus.status in ("Submitted","PreSubmitted") and t.order.lmtPrice==o.lmtPrice for t in ts):return "working"
            if not any(x.contract.conId==c.conId for x in ps):return "acknowledged"
        await asyncio.sleep(.25)
    raise ValueError("Close not confirmed; inspect IBKR; do not resend")

def dismiss_stale(db,request_id):
    """Operator review in paper mode; preserve prior states, not broker acknowledgement."""
    if not isinstance(request_id,str) or not re.fullmatch(r"[a-f0-9-]{36}",request_id):
        raise ValueError("Request ID required")
    with db:
        db.execute("""CREATE TABLE IF NOT EXISTS paper_review_audit(
            review_id TEXT,request_id TEXT,previous_state TEXT,reviewed_at REAL,
            PRIMARY KEY(review_id,request_id))""")
        if db.execute("SELECT 1 FROM paper_review_audit WHERE review_id=?",(request_id,)).fetchone():
            raise ValueError("Duplicate review")
        rows=db.execute("SELECT id,state FROM requests WHERE state IN ('sending','uncertain','pending')").fetchall()
        db.executemany("INSERT INTO paper_review_audit VALUES(?,?,?,?)",
                       [(request_id,rid,state,time.time()) for rid,state in rows])
        db.executemany("UPDATE requests SET state='operator_reviewed_paper' WHERE id=?",
                       [(rid,) for rid,state in rows])
    return len(rows)

async def command(v,d):
    if not isinstance(d,dict) or d.get("confirmed") is not True:raise ValueError("Explicit confirmation required")
    action=d.get("action")
    if action not in ("cancel","cancel_all","close","flatten","reset_stale"):raise ValueError("Unknown account action")
    async with v.lock:
        if active():raise ValueError("Scheduled maintenance; use IBKR directly if necessary")
        ps,ts=await broker(v)
        if d.get("token")!=fingerprint(ps,ts):raise ValueError("Account changed; refresh and confirm again")
        if action=="reset_stale":
            if ps or ts:raise ValueError("Close positions and cancel open orders before resetting stale paper requests")
            v.ib.disconnect()
            v.account=None
            v.last_connect=-1e9
            ps2,ts2=await broker(v)
            own=await asyncio.wait_for(v.ib.reqOpenOrdersAsync(),8)
            await asyncio.sleep(1)
            ps3,ts3=await broker(v)
            if ps2 or ts2 or ps3 or ts3 or any(t.orderStatus.status not in TERMINAL for t in own):
                raise ValueError("Broker still reports positions or orders; reset refused")
            count=dismiss_stale(v.db,d.get("request_id"))
            AUDIT.info("PAPER TEST | operator review | requests=%d",count)
            return dict(outcome="operator_reviewed_paper",reviewed=count,positions=0,orders=0)
        if "limit_price" in d and action!="close":raise ValueError("Limit price is for individual position close only")
        if action in ("close","flatten") and v.db.execute("SELECT 1 FROM requests WHERE action='account_cleanup' AND state IN ('pending','uncertain','sending')").fetchone():
            raise ValueError("Prior account cleanup unresolved; inspect IBKR, never resend")
        selected=[]
        targets=[]
        if action=="cancel":
            targets=[t for t in ts if identity(t)==d.get("key")]
            if len(targets)!=1 or not order_row(targets[0])["cancellable"]:raise ValueError("Order not owned by this client or cancellation already pending; use IBKR")
            # Avoid cancelling a bracket's protection or a partially filled entry.
            t=targets[0]
            if any(p.contract.conId==t.contract.conId for p in ps) and not ((t.order.orderRef or "").startswith("ASJRACCOUNT:") or (t.order.orderRef or "").startswith("ASJRVT:") and (t.order.orderRef or "").endswith(":CLOSE")):raise ValueError("Position exists; close via pilot controls or Close All")
            if t.order.parentId:raise ValueError("Cancel the entry parent rather than its protective child")
            targets += [x for x in ts if x.order.clientId==t.order.clientId and x.order.parentId==t.order.orderId]
        elif action=="cancel_all":
            targets=ts
        elif action=="close":
            selected=[p for p in ps if p.contract.conId==d.get("conId")]
            if len(selected)!=1:raise ValueError("No matching current position")
            targets=[t for t in ts if t.contract.conId==selected[0].contract.conId]
            if any(t.order.clientId!=CLIENT or t.order.orderId<=0 for t in targets):
                raise ValueError("External working orders exist for this position; cancel in IBKR first")
        else:
            selected=ps
            targets=ts
        if not selected and not targets:return dict(outcome="nothing_to_do")
        qualified=[(p,await prepare_contract(v,p)) for p in selected]
        policies={c.conId:await close_policy(v,c,d.get("limit_price")) for p,c in qualified}
        if action=="close" and any((t.order.orderRef or "").startswith("ASJRACCOUNT:") or (t.order.orderRef or "").endswith(":CLOSE") for t in targets):
            raise ValueError("A close order is already working; manage it in IBKR before submitting another")
        # Recheck after qualification; no order if positions or orders changed.
        ps2,ts2=await broker(v)
        if fingerprint(ps2,ts2)!=d.get("token"):raise ValueError("Account changed during preflight; refresh")
        v.record(d.get("request_id"),"account_cleanup","*")
        start=time.monotonic()
        AUDIT.info("PAPER TEST | account action=%s positions=%d orders=%d",action,len(selected),len(targets))
        try:
            if targets:
                if action in ("cancel_all","flatten"):
                    v.ib.reqGlobalCancel()
                elif action=="close":
                    for t in sorted(targets,key=lambda x:bool(x.order.parentId)):
                        if t.orderStatus.status!="PendingCancel":v.ib.cancelOrder(t.order)
                else:
                    v.ib.cancelOrder(targets[0].order)
                after,remaining=await wait_cancel(v,targets)
                if remaining and action in ("flatten","cancel_all"):raise ValueError("Orders remain; inspect IBKR")
                if action in ("flatten","cancel_all") and sorted((p.contract.conId,qty(p)) for p in after)!=sorted((p.contract.conId,qty(p)) for p in ps):
                    raise ValueError("Position changed during cancellation; inspect IBKR; no market exits sent")
            working=False
            for p,c in qualified:
                result=await close_one(v,p,c,d["request_id"],policy=policies[c.conId])
                working=working or result=="working"
            end_ps,end_ts=await broker(v)
            if action=="flatten" and (end_ps or end_ts):raise ValueError("Account is not flat; inspect IBKR")
            if action=="cancel_all" and end_ts:raise ValueError("Orders remain")
            v.finish(d["request_id"],"acknowledged")
            AUDIT.info("PAPER TEST | account action=%s confirmed elapsed_ms=%d",action,int((time.monotonic()-start)*1000))
            return dict(outcome="working" if working else "acknowledged",positions=len(end_ps),orders=len(end_ts))
        except BaseException as exc:
            v.finish(d["request_id"],"uncertain")
            AUDIT.warning("PAPER TEST | account action=%s uncertain elapsed_ms=%d error=%s",action,int((time.monotonic()-start)*1000),type(exc).__name__)
            raise
