"""Private, read-only DU execution report. Dates use Europe/London."""
import asyncio
import logging
import math
from datetime import date,datetime,time,timedelta
from zoneinfo import ZoneInfo
from ib_insync import ExecutionFilter

UK=ZoneInfo("Europe/London")
LOG=logging.getLogger("orderflow.paper.audit")

def finite(v):
    try:n=float(v)
    except (TypeError,ValueError):return None
    return n if math.isfinite(n) and abs(n)<1e100 else None

def schema(db):
    db.execute("""CREATE TABLE IF NOT EXISTS paper_execution_report(
        account TEXT NOT NULL,exec_id TEXT NOT NULL,ts REAL NOT NULL,conid INTEGER NOT NULL,
        symbol TEXT,contract TEXT,sec_type TEXT,side TEXT,quantity REAL,price REAL,
        currency TEXT,multiplier REAL,order_ref TEXT,perm_id INTEGER,commission REAL,
        commission_currency TEXT,realized REAL,PRIMARY KEY(account,exec_id))""")
    db.commit()

def bounds(start=None,end=None):
    today=datetime.now(UK).date()
    a=date.fromisoformat(start) if start else today
    b=date.fromisoformat(end) if end else a
    if a>b or b>today or (b-a).days>365:raise ValueError("Select valid UK dates (maximum 366 days, no future dates)")
    return a,b,datetime.combine(a,time.min,UK).timestamp(),datetime.combine(b+timedelta(days=1),time.min,UK).timestamp()

def save_fill(db,account,fill):
    e,c=fill.execution,fill.contract
    if not account or not account.startswith("DU") or e.acctNumber!=account:return False
    q,p=finite(e.shares),finite(e.price)
    if not e.execId or q is None or q<=0 or p is None or not isinstance(e.time,datetime) or e.time.tzinfo is None:return False
    side={"BOT":"BUY","SLD":"SELL","BUY":"BUY","SELL":"SELL"}.get(e.side)
    if not side:return False
    r=getattr(fill,"commissionReport",None)
    reported=bool(r and r.execId==e.execId and r.currency)
    commission=finite(r.commission) if reported else None
    realized=finite(r.realizedPNL) if reported else None
    # ib_insync maps unset realizedPNL to zero. Do not assert breakeven.
    if realized==0:realized=None
    multiplier=1. if c.secType=="STK" else finite(c.multiplier)
    if multiplier is not None and multiplier<=0:multiplier=None
    with db:
        db.execute("""INSERT INTO paper_execution_report VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            ON CONFLICT(account,exec_id) DO UPDATE SET ts=excluded.ts,conid=excluded.conid,
            symbol=excluded.symbol,contract=excluded.contract,sec_type=excluded.sec_type,side=excluded.side,
            quantity=excluded.quantity,price=excluded.price,currency=excluded.currency,
            multiplier=COALESCE(excluded.multiplier,multiplier),
            order_ref=CASE WHEN excluded.order_ref<>'' THEN excluded.order_ref ELSE order_ref END,
            perm_id=excluded.perm_id,commission=COALESCE(excluded.commission,commission),
            commission_currency=COALESCE(excluded.commission_currency,commission_currency),
            realized=CASE WHEN excluded.commission_currency IS NOT NULL THEN excluded.realized ELSE realized END""",
            (account,e.execId,e.time.timestamp(),c.conId,c.symbol,c.localSymbol or c.symbol,c.secType,
             side,q,p,c.currency,multiplier,e.orderRef,e.permId,commission,r.currency if reported else None,realized))
    return True

def capture(v,fill):
    try:
        if v.db is not None:save_fill(v.db,v.account,fill)
    except Exception:LOG.exception("PAPER REPORT | execution persistence failed")

def capture_cached(v):
    for fill in v.ib.fills():capture(v,fill)

def corrected_rows(rows):
    out={}
    for r in rows:
        key=r["exec_id"];parts=key.split(".")
        if len(parts)>=4 and parts[-1].isdigit():
            k=".".join(parts[:-1]);rev=int(parts[-1])
        else:k=key;rev=0
        if k not in out or rev>out[k][0]:out[k]=(rev,r)
    return sorted((v[1] for v in out.values()),key=lambda r:(r["ts"],r["exec_id"]))

def report(db,account,start=None,end=None):
    a,b,lo,hi=bounds(start,end)
    cur=db.execute("""SELECT exec_id,ts,conid,symbol,contract,sec_type,side,quantity,price,currency,
        multiplier,order_ref,perm_id,commission,commission_currency,realized
        FROM paper_execution_report WHERE account=? ORDER BY ts,exec_id""",(account,))
    rows=corrected_rows([dict(zip([c[0] for c in cur.description],r)) for r in cur])
    # Local estimates only for explicitly tagged ASJR fills; unrelated executions invalidate matching.
    lots={}
    for r in rows:
        r["entry_price"]=r["entry_time"]=r["gross"]=None
        ref=r["order_ref"] or "";k=r["conid"]
        if ref.startswith("ASJRVT:") and ref.endswith(":ENTRY"):
            lots.setdefault(k,[]).append(dict(r,remaining=r["quantity"]))
            continue
        if not (ref.startswith("ASJRACCOUNT:") or (ref.startswith("ASJRVT:") and ref.rsplit(":",1)[-1] in ("CLOSE","TP","SL"))):
            lots.pop(k,None);continue
        queue=lots.get(k,[])
        if not queue or any(x["side"]==r["side"] for x in queue):lots.pop(k,None);continue
        remaining=r["quantity"]
        if sum(x["remaining"] for x in queue)+1e-9<remaining:lots.pop(k,None);continue
        cost=0.;first=queue[0]["ts"];sign=1 if queue[0]["side"]=="BUY" else -1
        while remaining>1e-9 and queue:
            x=queue[0];n=min(remaining,x["remaining"])
            cost+=n*x["price"];remaining-=n;x["remaining"]-=n
            if x["remaining"]<=1e-9:queue.pop(0)
        if remaining<=1e-9 and r["multiplier"]:
            r["entry_price"]=cost/r["quantity"];r["entry_time"]=datetime.fromtimestamp(first,UK).isoformat()
            r["gross"]=(r["price"]-r["entry_price"])*sign*r["quantity"]*r["multiplier"]
    selected=[r for r in rows if lo<=r["ts"]<hi]
    summaries={}
    for r in selected:
        cc=r["commission_currency"] or r["currency"] or "Unknown"
        s=summaries.setdefault(cc,dict(currency=cc,gain=0.,loss=0.,net=0.,fees=0.,known=0,unknown=0,
                                      fee_known=0,fee_unknown=0,winners=0,losers=0))
        n=r["realized"]
        if n is None:s["unknown"]+=1
        else:
            s["known"]+=1;s["net"]+=n
            if n>0:s["gain"]+=n;s["winners"]+=1
            elif n<0:s["loss"]+=n;s["losers"]+=1
        if r["commission"] is None:s["fee_unknown"]+=1
        else:s["fees"]+=r["commission"];s["fee_known"]+=1
        r["time"]=datetime.fromtimestamp(r["ts"],UK).isoformat()
        for k in ("ts","order_ref","perm_id","exec_id"):r.pop(k,None)
    for s in summaries.values():
        if not s["known"]:s["gain"]=s["loss"]=s["net"]=None
        if not s["fee_known"]:s["fees"]=None
    return dict(start=a.isoformat(),end=b.isoformat(),rows=list(reversed(selected)),summaries=list(summaries.values()),
                fills=len(selected),coverage="Available broker executions and retained local history; not a complete account statement. Zero/absent realized P&L is unverified; fees not subtracted again. Matched gross is an ASJR execution estimate only.")

async def query(v,start=None,end=None):
    bounds(start,end)
    async with v.lock:
        await v.connect()
        if not v.enabled or not v.account or not v.account.startswith("DU") or v.ib.managedAccounts()!=[v.account]:
            raise ValueError("Single DU paper account required")
        capture_cached(v)
        refresh="Broker execution refresh returned"
        try:
            fills=await asyncio.wait_for(v.ib.reqExecutionsAsync(ExecutionFilter(acctCode=v.account)),8)
            for fill in fills:capture(v,fill)
            await asyncio.sleep(.35)
            capture_cached(v)
        except Exception:refresh="Broker refresh unavailable; retained records only"
        result=report(v.db,v.account,start,end)
        result["refresh"]=refresh
        return result
