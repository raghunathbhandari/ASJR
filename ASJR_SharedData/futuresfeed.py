"""CME MES/MNQ pilot: dated contracts, isolated OHLCV history."""
import asyncio
import math
import time
import logging
from datetime import datetime,timezone,timedelta
from zoneinfo import ZoneInfo
from .swingprofile import full_swing_profile
from .chartarchive import ChartArchive, START as ARCHIVE_START
from .sessionprofiles import previous_profile, current_profile
from .engine import Flow,active_profile_cache
from .chart_analytics import enrich_vwap,enrich_range,opening_range
from .tickbackfill import merge_tick_data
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

def ranges(schedule,now,limit=2):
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
    days=sorted({d for d,a,b in out})[-limit:]
    return sorted(set((d,a,b) for d,a,b in out if d in days))

def rth_bounds(day):
    d=datetime.fromisoformat(day).replace(tzinfo=ET)
    return int(d.replace(hour=9,minute=30).timestamp()),int(d.replace(hour=16).timestamp())

def completed_rth_day(days,now):
    return max((day for day in days if rth_bounds(day)[1]<=now),default=None)

class FuturesFill:
    def __init__(self,db):
        self.db=db
        db.executescript("""
        CREATE TABLE IF NOT EXISTS future_contracts(root TEXT PRIMARY KEY, storage_key TEXT, local_symbol TEXT, expiry TEXT);
        CREATE TABLE IF NOT EXISTS future_bars(storage_key TEXT,ts INTEGER,open REAL,high REAL,low REAL,close REAL,volume REAL,PRIMARY KEY(storage_key,ts));
        CREATE TABLE IF NOT EXISTS future_windows(storage_key TEXT,start INTEGER,stop INTEGER,PRIMARY KEY(storage_key,start));
        CREATE TABLE IF NOT EXISTS future_fixed_levels(
            storage_key TEXT,kind TEXT,day TEXT,source_day TEXT,high REAL,low REAL,
            PRIMARY KEY(storage_key,kind,day));
        """)
        self.schedules={};self.attempt={};self.cache={}
        self.archive=ChartArchive(db)
    def register(self,root,contract):
        key=f"FUT:{root}:{contract.conId}"
        self.db.execute("INSERT OR REPLACE INTO future_contracts VALUES(?,?,?,?)",
            (root,key,contract.localSymbol,contract.lastTradeDateOrContractMonth))
        self.db.commit()
        return key
    def info(self,root):
        return self.db.execute("SELECT storage_key,local_symbol,expiry FROM future_contracts WHERE root=?",(root,)).fetchone()
    def next_job(self,key,now=None,min_day=None):
        now=int(time.time()) if now is None else int(now)
        old=self.schedules.get(key)
        if not old or time.monotonic()-old[0]>=900:
            if time.monotonic()-self.attempt.get((key,"schedule"),-1e9)>=300:return ("schedule",0,0,0)
        if not old:return None
        for day,a,b in old[1]:
            if min_day and day<min_day:continue
            end=min(b,now//300*300)
            if end<=a:continue
            saved=self.db.execute("SELECT stop FROM future_windows WHERE storage_key=? AND start=?",(key,a)).fetchone()
            lo=max(a,saved[0]) if saved else a
            if lo<end and time.monotonic()-self.attempt.get((key,a),-1e9)>=300:return ("bars",a,lo,end)
        # A dedicated regular-hours repair request if the full CME download
        # has not yet supplied all 390 official one-minute bars.
        day=completed_rth_day({d for d,a,b in old[1]},now)
        if day and (not min_day or day>=min_day):
            a,b=rth_bounds(day)
            if not self.fixed(key,"rth",day):
                count=self.db.execute("SELECT count(*) FROM future_bars WHERE storage_key=? AND ts>=? AND ts<?",(key,a,b)).fetchone()[0]
                if count<390 and time.monotonic()-self.attempt.get((key,"rth",a),-1e9)>=300:
                    return ("rth",a,a,b)
        return None
    async def recover(self,ib,contract,key,job):
        kind,a,lo,hi=job
        attempt_key=(key,"rth",a) if kind=="rth" else (key,"schedule" if kind=="schedule" else a)
        self.attempt[attempt_key]=time.monotonic()
        started=time.monotonic()
        LOG.info("FUTFILL | %s | %s request",key,kind)
        if kind=="schedule":
            schedule=await asyncio.wait_for(ib.reqHistoricalScheduleAsync(contract,10,useRTH=False),25)
            found=ranges(schedule,int(time.time()))
            if found:self.schedules[key]=(time.monotonic(),found)
            LOG.info("FUTFILL | %s | sessions=%d elapsed_ms=%d",key,len(found),int((time.monotonic()-started)*1000))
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
                if kind!="rth":
                    self.db.execute("INSERT OR REPLACE INTO future_windows VALUES(?,?,?)",(key,a,min(hi,max(r[1] for r in rows)+60)))
            self.cache.pop(key,None)
        LOG.info("FUTFILL | %s | candles=%d received=%d elapsed_ms=%d",key,len(rows),len(bars),int((time.monotonic()-started)*1000))
    def history(self,key):
        if key not in self.cache:
            rows=list(self.db.execute("SELECT ts,open,high,low,close,volume FROM future_bars WHERE storage_key=? ORDER BY ts DESC LIMIT 4000",(key,)))
            self.cache[key]={r[0]:dict(time=r[0],open=r[1],high=r[2],low=r[3],close=r[4],volume=r[5]) for r in rows}
        return self.cache[key]
    def fixed(self,key,kind,day):
        return self.db.execute("SELECT high,low,source_day FROM future_fixed_levels WHERE storage_key=? AND kind=? AND day=?",(key,kind,day)).fetchone()

    def latch(self,key,kind,day,source_day,rows):
        if not rows:return None
        with self.db:
            self.db.execute("INSERT OR IGNORE INTO future_fixed_levels VALUES(?,?,?,?,?,?)",
                (key,kind,day,source_day,max(b["high"] for b in rows),min(b["low"] for b in rows)))
        return self.fixed(key,kind,day)

    def fixed_references(self,key,days,now):
        """PDH/PDL frozen per CME trading day; RTHH/RTHL frozen per completed 09:30–16 ET session."""
        refs={}
        hist=self.history(key)
        pd_day=days[-1] if days else None
        prev=days[-2] if len(days)>=2 else None
        pd=self.fixed(key,"pd",pd_day) if pd_day else None
        if not pd and prev:
            # Wait for the broker's previous session windows to finish downloading.
            windows=[(a,b) for d,a,b in self.schedules.get(key,(0,[]))[1] if d==prev]
            def covered(a,b):
                row=self.db.execute("SELECT stop FROM future_windows WHERE storage_key=? AND start=?",(key,a)).fetchone()
                return bool(row and row[0]>=b)
            if windows and all(covered(a,b) for a,b in windows):
                rows=[v for t,v in hist.items() if trade_day(t)==prev]
                pd=self.latch(key,"pd",pd_day,prev,rows)
        if pd:refs.update(pdh=pd[0],pdl=pd[1])
        rth_day=completed_rth_day(days,now)
        rth=self.fixed(key,"rth",rth_day) if rth_day else None
        count=0
        if rth_day and not rth:
            a,b=rth_bounds(rth_day)
            rows=[hist[t] for t in range(a,b,60) if t in hist]
            count=len(rows)
            if count==390:rth=self.latch(key,"rth",rth_day,rth_day,rows)
        if rth:refs.update(rthh=rth[0],rthl=rth[1])
        status=("PDH/PDL fixed "+pd[2] if pd else "PDH/PDL awaiting prior CME coverage")
        status+=" | "+("RTH H/L fixed "+rth[2] if rth else ("RTH H/L pending "+str(count)+"/390" if rth_day else "RTH H/L pending"))
        return refs,status

    def eligible_tick_days(self,key,floor):
        # Broker schedule, not stale stored candles, defines the rolling dates.
        return {d for d,a,b in self.schedules.get(key,(0,[]))[1] if d>=floor}

    def tick_inputs_all(self,key,flow):
        """Recover both displayed CME sessions, keeping each persisted job date separate."""
        hist=self.history(key)
        days=sorted({trade_day(t) for t in hist}|({flow.day} if flow.day else set()))[-2:]
        inputs=[]
        for day in reversed(days):
            base=flow if flow.day==day else Flow(flow.bin_cents,flow.big_size,day=day,day_fn=trade_day)
            recovered={t:b for t,b in hist.items() if trade_day(t)==day and t not in base.bars and b["volume"]>0}
            inputs.append((base,recovered))
        return inputs

    def tick_inputs(self,key,flow):
        inputs=self.tick_inputs_all(key,flow)
        return inputs[0] if inputs else (flow,{})
    def snapshot(self,key,flow,minutes,tickfill=None,tick_start=None):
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
        now=int(time.time())
        cutoff=now//(minutes*60)*(minutes*60)
        vp=full_swing_profile([(b["high"],b["low"],b["volume"]) for t,b in {**hist,**flow.bars}.items() if t<cutoff],tick=.25)
        refs={k+"_est":vp[k] for k in ("poc","vah","val")} if vp else {}
        fixed,status=self.fixed_references(key,days,now)
        refs.update(fixed)
        s.update(bars=result,reference_levels=refs,swing_profile=vp,reference_chart_bars=sum(b["source"]=="historical" for b in result),
                 reference_status="CME futures OHLCV; VP estimated; "+status,
                 reference_day=days[0] if len(days)==2 else None)
        all_inputs=self.tick_inputs_all(key,flow)
        eligible=self.eligible_tick_days(key,tick_start) if tick_start else None
        inputs=[(base,rows) for base,rows in all_inputs if eligible is None or base.day in eligible]
        candle_only=sum(len(rows) for base,rows in all_inputs if tick_start and base.day<tick_start)
        recovered={t:b for _,rows in inputs for t,b in rows.items()}
        ready={}
        coverage=[]
        for base,rows in inputs:
            available=tickfill.ready(key,base) if tickfill else {}
            valid={t:d for t,d in available.items() if t in rows}
            ready.update(valid)
            coverage.append(dict(day=base.day,live_minutes=len(base.bars),
                                 recovered_minutes=len(valid),pending_minutes=len(rows)-len(valid)))
        s["backfilled_minutes"]=len(recovered)
        s["tick_profile_days"]=[base.day for base,_ in reversed(inputs)]
        s["tick_coverage_by_day"]=coverage
        # Merge once across both dates. Live Flow retains precedence on its minutes.
        # Never reset the profile or counts between days; OHLCV candles stay unchanged.
        s=merge_tick_data(s,flow,recovered,ready,minutes,futures=True)
        if tick_start:s["backfilled_minutes"]=len(hist)
        s["day"]=days[-1] if days else flow.day
        prior_day=days[-2] if len(days)>1 else None
        windows=[(a,b) for d,a,b in self.schedules.get(key,(0,[]))[1] if d==prior_day]
        covered=bool(windows) and all((lambda row:bool(row and row[0]>=b))(
            self.db.execute("SELECT stop FROM future_windows WHERE storage_key=? AND start=?",(key,a)).fetchone()) for a,b in windows)
        s["previous_session_profile"]=previous_profile(prior_day,[b for t,b in hist.items() if trade_day(t)==prior_day],.25,"Previous CME session",covered)
        s["current_session_profile"]=current_profile(s["day"],flow,ready,lambda ts:trade_day(ts)==s["day"])
        if tick_start:
            s["reference_status"]+=" | Before "+tick_start+": candle history only; "+str(candle_only)+" positive-volume minutes outside tick recovery"
            s["tick_candle_only_minutes"]=candle_only
        if tickfill:
            s["reference_status"]+=" | Tick VP/delta: eligible displayed CME sessions | "+", ".join(
                f"{v['day']} {v['recovered_minutes']}/{v['recovered_minutes']+v['pending_minutes']} recovered"
                for v in coverage)
        else:
            s["reference_status"]+=" | Tick recovery off"
        if tick_start:
            self.archive.add(s,key,minutes,bounds(ARCHIVE_START)[0],upper=now)
        if active_profile_cache() is not None:
            enrich_vwap(s,flow,ready,minutes,trade_day)
            opening=None
            if s['day']:
                a,b=rth_bounds(s['day'])
                if any(d==s['day'] and lo<=a and hi>=a+15*60 for d,lo,hi in self.schedules.get(key,(0,[]))[1]):
                    opening=opening_range(self.db,key,s['day'],a,b,now,future=True)
            enrich_range(s,opening)
        return s
