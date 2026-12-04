"""CME MES/MNQ pilot: dated contracts, isolated OHLCV history."""
import asyncio
import math
import time
import logging
from datetime import datetime,timezone,timedelta
from zoneinfo import ZoneInfo
from swingprofile import full_swing_profile
from engine import Flow
from tickbackfill import merge_tick_data
ROOTS={"MES","MNQ"}
ET=ZoneInfo("America/New_York")
LOG=logging.getLogger("orderflow")

def trade_day(ts):
    d=datetime.fromtimestamp(ts,ET)
    return (d.date()+timedelta(days=int(d.hour>=18))).isoformat()

def bounds(day):
    d=datetime.fromisoformat(day).replace(tzinfo=ET,hour=18)
    return int((d-timedelta(days=1)).timestamp()),int(d.timestamp())

def pick_contract(details,root,today):
    choices=[]
    for d in details:
        c=d.contract
        expiry=str(getattr(d,"realExpirationDate","") or c.lastTradeDateOrContractMonth)[:8]
        if (c.secType=="FUT" and c.symbol==root and c.currency=="USD" and c.exchange=="CME"
            and len(expiry)==8 and expiry.isdigit() and expiry>today and expiry[4:6] in ("03","06","09","12") and c.conId):
            choices.append((expiry,c.conId,c))
    return min(choices,key=lambda x:x[:2])[2] if choices else None

async def resolve(ib,root):
    from ib_insync import Future
    details=await asyncio.wait_for(ib.reqContractDetailsAsync(Future(root,exchange="CME",currency="USD")),15)
    return pick_contract(details,root,datetime.now(ET).strftime("%Y%m%d"))

def ranges(schedule,now):
    aliases={"EST":"America/New_York","EDT":"America/New_York","CST":"America/Chicago","CDT":"America/Chicago",
             "Central Standard Time":"America/Chicago","Eastern Standard Time":"America/New_York"}
    zone=ZoneInfo(aliases.get(schedule.timeZone,schedule.timeZone))
    def stamp(s):
        for fmt in ("%Y%m%d-%H:%M:%S","%Y%m%d %H:%M:%S","%Y%m%d  %H:%M:%S"):
            try:return int(datetime.strptime(s,fmt).replace(tzinfo=zone).timestamp())
            except ValueError:pass
        raise ValueError("Unsupported schedule timestamp")
    out=[]
    for r in schedule.sessions:
        a,b=stamp(r.startDateTime),stamp(r.endDateTime)
        if a<b and a<now:
            day=datetime.strptime(r.refDate.replace("-",""),"%Y%m%d").date().isoformat()
            out.append((day,a,b))
    days=sorted({d for d,a,b in out})[-2:]
    return sorted(set((d,a,b) for d,a,b in out if d in days))

class FuturesFill:
    def __init__(self,db):
        self.db=db
        db.executescript("""
        CREATE TABLE IF NOT EXISTS future_contracts(root TEXT PRIMARY KEY, storage_key TEXT, local_symbol TEXT, expiry TEXT);
        CREATE TABLE IF NOT EXISTS future_bars(storage_key TEXT,ts INTEGER,open REAL,high REAL,low REAL,close REAL,volume REAL,PRIMARY KEY(storage_key,ts));
        CREATE TABLE IF NOT EXISTS future_windows(storage_key TEXT,start INTEGER,stop INTEGER,PRIMARY KEY(storage_key,start));
        """)
        self.schedules={};self.attempt={};self.cache={}
    def register(self,root,contract):
        key=f"FUT:{root}:{contract.conId}"
        self.db.execute("INSERT OR REPLACE INTO future_contracts VALUES(?,?,?,?)",
            (root,key,contract.localSymbol,contract.lastTradeDateOrContractMonth))
        self.db.commit()
        return key
    def info(self,root):
        return self.db.execute("SELECT storage_key,local_symbol,expiry FROM future_contracts WHERE root=?",(root,)).fetchone()
    def next_job(self,key,now=None):
        now=int(time.time()) if now is None else int(now)
        old=self.schedules.get(key)
        if not old or time.monotonic()-old[0]>=900:
            if time.monotonic()-self.attempt.get((key,"schedule"),-1e9)>=300:return ("schedule",0,0,0)
        if not old:return None
        for day,a,b in old[1]:
            end=min(b,now//300*300)
            if end<=a:continue
            saved=self.db.execute("SELECT stop FROM future_windows WHERE storage_key=? AND start=?",(key,a)).fetchone()
            lo=max(a,saved[0]) if saved else a
            if lo<end and time.monotonic()-self.attempt.get((key,a),-1e9)>=300:return ("bars",a,lo,end)
        return None
    async def recover(self,ib,contract,key,job):
        kind,a,lo,hi=job
        self.attempt[(key,"schedule" if kind=="schedule" else a)]=time.monotonic()
        if kind=="schedule":
            schedule=await asyncio.wait_for(ib.reqHistoricalScheduleAsync(contract,10,useRTH=False),25)
            found=ranges(schedule,int(time.time()))
            if found:self.schedules[key]=(time.monotonic(),found)
            LOG.info("FUTFILL | %s | sessions=%d",key,len(found))
            return
        bars=await ib.reqHistoricalDataAsync(contract,endDateTime=datetime.fromtimestamp(hi,timezone.utc),
            durationStr="1 D" if hi-lo>3600 else "3600 S",barSizeSetting="1 min",whatToShow="TRADES",
            useRTH=False,formatDate=2,keepUpToDate=False,timeout=25)
        rows=[]
        for b in bars:
            if not isinstance(b.date,datetime) or b.date.tzinfo is None:continue
            ts=int(b.date.timestamp())
            o,h,l,c,v=map(float,(b.open,b.high,b.low,b.close,b.volume))
            if lo<=ts<hi and all(math.isfinite(x) for x in (o,h,l,c,v)) and 0<l<=min(o,c)<=max(o,c)<=h and v>=0:
                rows.append((key,ts,o,h,l,c,v))
        if rows:
            with self.db:
                self.db.executemany("INSERT OR REPLACE INTO future_bars VALUES(?,?,?,?,?,?,?)",rows)
                self.db.execute("INSERT OR REPLACE INTO future_windows VALUES(?,?,?)",(key,a,min(hi,max(r[1] for r in rows)+60)))
            self.cache.pop(key,None)
        LOG.info("FUTFILL | %s | candles=%d",key,len(rows))
    def history(self,key):
        if key not in self.cache:
            rows=list(self.db.execute("SELECT ts,open,high,low,close,volume FROM future_bars WHERE storage_key=? ORDER BY ts DESC LIMIT 4000",(key,)))
            self.cache[key]={r[0]:dict(time=r[0],open=r[1],high=r[2],low=r[3],close=r[4],volume=r[5]) for r in rows}
        return self.cache[key]
    def tick_inputs(self,key,flow):
        hist=self.history(key)
        day=max({trade_day(t) for t in hist}|({flow.day} if flow.day else set()),default="")
        # No live tick is required to begin historical recovery. Do not mix dates.
        base=flow if flow.day==day else Flow(flow.bin_cents,flow.big_size,day=day,day_fn=trade_day)
        recovered={t:b for t,b in hist.items() if trade_day(t)==day and t not in base.bars and b["volume"]>0}
        return base,recovered
    def snapshot(self,key,flow,minutes,tickfill=None):
        s=flow.snapshot(minutes)
        hist=self.history(key)
        days=sorted({trade_day(t) for t in hist}|({flow.day} if flow.day else set()))[-2:]
        hist={t:b for t,b in hist.items() if trade_day(t) in days and t not in flow.bars}
        groups={}
        for t,b in sorted({**hist,**flow.bars}.items()):
            groups.setdefault(t//(minutes*60)*(minutes*60),[]).append((t,b))
        live={b["time"]:b for b in s["bars"]}
        result=[]
        for t,parts in sorted(groups.items()):
            a=live.get(t,{}).copy()
            n=sum(ts in hist for ts,_ in parts)
            a.update(time=t,open=parts[0][1]["open"],close=parts[-1][1]["close"],
                     high=max(b["high"] for _,b in parts),low=min(b["low"] for _,b in parts),
                     volume=sum(b["volume"] for _,b in parts),source="historical" if n==len(parts) else "mixed" if n else "captured")
            a.setdefault("delta",None);a.setdefault("unknown",None);a.setdefault("footprint",[])
            result.append(a)
        cutoff=int(time.time())//(minutes*60)*(minutes*60)
        vp=full_swing_profile([(b["high"],b["low"],b["volume"]) for t,b in {**hist,**flow.bars}.items() if t<cutoff],tick=.25)
        refs={k+"_est":vp[k] for k in ("poc","vah","val")} if vp else {}
        prior=[b for t,b in hist.items() if len(days)==2 and trade_day(t)==days[0]]
        if prior:refs.update(pdh=max(b["high"] for b in prior),pdl=min(b["low"] for b in prior))
        s.update(bars=result,reference_levels=refs,swing_profile=vp,reference_chart_bars=sum(b["source"]=="historical" for b in result),
                 reference_status="CME futures OHLCV; VP estimated; equity OVH/OVL not applied",
                 reference_day=days[0] if len(days)==2 else None)
        base,recovered=self.tick_inputs(key,flow)
        s["backfilled_minutes"]=len(recovered)
        if tickfill and base.day:
            if base is not flow:
                # Chart still has both sessions; stats/profile cover latest only.
                fresh=base.snapshot(minutes)
                for k in ("day","trades","volumes","profile","levels","bubbles","first_ts","last_ts"):
                    s[k]=fresh[k]
                for b in s["bars"]:
                    b.update(delta=None,unknown=None,footprint=[])
            s=merge_tick_data(s,base,recovered,tickfill.ready(key,base),minutes,futures=True)
            s["reference_status"]+=" | Tick VP/delta latest session; partial until recovered"
        else:
            s["tick_backfilled_minutes"]=0;s["tick_pending_minutes"]=len(recovered)
            s["reference_status"]+=" | Tick recovery off or pending"
        return s
