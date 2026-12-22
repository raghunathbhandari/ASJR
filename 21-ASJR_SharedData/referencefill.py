"""Previous-session reference recovery. Official minute bars, estimated VP only."""
import asyncio
from copy import copy
import json
import logging
import math
import time
from datetime import datetime, timezone, timedelta
from collections import defaultdict,OrderedDict
from zoneinfo import ZoneInfo
from .engine import value_area,active_profile_cache
from .swingprofile import full_swing_profile

ET=ZoneInfo("America/New_York")
LOG=logging.getLogger("orderflow")

def utc(ts):
    return datetime.fromtimestamp(ts,timezone.utc)

def clock(day,hour,minute=0):
    return int(datetime.fromisoformat(day).replace(hour=hour,minute=minute,tzinfo=ET).timestamp())

def smart_start(day):
    # Confirmed IBKR SMART extended session starts 21:00 ET previous calendar date from Dec 7.
    if day>='2026-12-07':
        return clock((datetime.fromisoformat(day).date()-timedelta(days=1)).isoformat(),21)
    return clock(day,4)

def reference_target(now):
    d=datetime.fromtimestamp(now,ET)
    day=d.date().isoformat()
    next_day=(d.date()+timedelta(days=1)).isoformat()
    if next_day>="2026-12-07" and d.weekday() in (0,1,2,3,6) and d.hour>=(18 if d.weekday()==6 else 20):
        return next_day
    return day

def early_bounds(day):
    prev=(datetime.fromisoformat(day).date()-timedelta(days=1)).isoformat()
    return clock(prev,18 if datetime.fromisoformat(day).weekday()==0 else 20),smart_start(day)

def overnight_bounds(day):
    """Overnight belongs to the following trading date, not the last RTH date."""
    d=datetime.fromisoformat(day).date()
    evening=(d-timedelta(days=1)).isoformat()
    # Sunday opens earlier; request the available Sunday evening range.
    return clock(evening,18 if d.weekday()==0 else 20),clock(day,3,50)

def schedule_sessions(schedule):
    """Use actual broker RTH sessions, including shortened sessions."""
    zone=ZoneInfo({"EST":"America/New_York","EDT":"America/New_York",
                   "Eastern Standard Time":"America/New_York"}.get(schedule.timeZone,schedule.timeZone))
    def stamp(s):
        for fmt in ("%Y%m%d-%H:%M:%S","%Y%m%d %H:%M:%S","%Y%m%d  %H:%M:%S"):
            try:return int(datetime.strptime(s,fmt).replace(tzinfo=zone).timestamp())
            except ValueError:pass
        raise ValueError("Unrecognised IBKR schedule timestamp")
    found=[]
    for s in schedule.sessions:
        d=datetime.strptime(s.refDate.replace("-",""),"%Y%m%d").date().isoformat()
        a,b=stamp(s.startDateTime),stamp(s.endDateTime)
        if a<b:found.append((d,a,b))
    return sorted(set(found))

def parse_schedule(schedule, day):
    found=[s for s in schedule_sessions(schedule) if s[0]<day]
    return max(found) if found else None

def reference_levels(regular, post, pre, bin_cents=10):
    levels={}
    if regular:
        levels.update(pdh=max(r["high"] for r in regular),pdl=min(r["low"] for r in regular))
        # Put each minute's reported volume at its WAP (fallback HLC3).
        # This is NOT a tick-by-tick volume-at-price distribution.
        bins=defaultdict(float)
        for r in regular:
            p=r["wap"]
            if not r["low"]<=p<=r["high"]:
                p=(r["high"]+r["low"]+r["close"])/3
            if r["volume"]>0:
                cents=int(p*100+.5)//bin_cents*bin_cents
                bins[cents]+=r["volume"]
        vp=value_area([dict(price=k/100,volume=v) for k,v in sorted(bins.items())])
        if vp:
            levels.update({k+"_est":v for k,v in vp.items()})
    overnight=post+pre
    if overnight:
        levels.update(ovh=max(r["high"] for r in overnight),ovl=min(r["low"] for r in overnight))
    return levels

def merge_chart_history(snapshot, history):
    """Presentation only: never add reference OHLCV to the tick-derived profile."""
    live={b["time"]:b for b in snapshot["bars"]}
    extra={b["time"]:b for b in history if b["time"] not in live}
    result=dict(snapshot)
    result["d0_bar_count"]=len(live)
    result["reference_chart_bars"]=len(extra)
    result["bars"]=[b for _,b in sorted({**extra,**live}.items())]
    return result

class ReferenceFill:
    def __init__(self,db):
        self.db=db
        db.executescript("""
        CREATE TABLE IF NOT EXISTS reference_sessions(
            symbol TEXT, target_day TEXT, prev_day TEXT, rth_start INTEGER, rth_end INTEGER,
            PRIMARY KEY(symbol,target_day));
        CREATE TABLE IF NOT EXISTS reference_calendar(
            symbol TEXT, day TEXT, rth_start INTEGER, rth_end INTEGER, PRIMARY KEY(symbol,day));
        CREATE TABLE IF NOT EXISTS reference_calendar_checks(
            symbol TEXT, calendar_day TEXT, anchor_day TEXT, PRIMARY KEY(symbol,calendar_day));
        CREATE TABLE IF NOT EXISTS reference_bars(
            symbol TEXT, day TEXT, ts INTEGER, open REAL, high REAL, low REAL,
            close REAL, volume REAL, wap REAL, PRIMARY KEY(symbol,ts));
        CREATE TABLE IF NOT EXISTS reference_windows(
            symbol TEXT, day TEXT, segment TEXT, start INTEGER, stop INTEGER, count INTEGER,
            PRIMARY KEY(symbol,day,segment,start));
        """)
        self.cache={}
        self.chart_cache={}
        self.swing_cache={}
        self.retry={}
        self.v2_rows=OrderedDict()
        self.v2_row_hits=0
        self.v2_row_reads=0

    def v2_query(self,sql,args):
        # Used only within V2 snapshot context. Same-connection history writes
        # change total_changes; external writer observation clears this cache.
        if active_profile_cache() is None:return list(self.db.execute(sql,args))
        key=(self.db.total_changes,sql,tuple(args))
        if key in self.v2_rows:
            self.v2_row_hits+=1;self.v2_rows.move_to_end(key)
            return self.v2_rows[key]
        rows=list(self.db.execute(sql,args));self.v2_row_reads+=1
        if len(rows)<=4000:
            while self.v2_rows and (len(self.v2_rows)>=12 or sum(map(len,self.v2_rows.values()))+len(rows)>12000):self.v2_rows.popitem(last=False)
            self.v2_rows[key]=rows
        return rows

    def session(self,symbol,day):
        return self.db.execute("""SELECT prev_day,rth_start,rth_end FROM reference_sessions
            WHERE symbol=? AND target_day=?""",(symbol,day)).fetchone()

    def anchor(self,symbol,now=None):
        now=int(time.time()) if now is None else int(now)
        day=reference_target(now)
        row=self.db.execute("SELECT anchor_day FROM reference_calendar_checks WHERE symbol=? AND calendar_day=?",(symbol,day)).fetchone()
        if row and row[0]<day and datetime.fromisoformat(day).weekday()>=5:
            return row[0],min(now,clock(row[0],23,59)+59)
        return day,now

    def record_calendar(self,symbol,target,schedule):
        sessions=[s for s in schedule_sessions(schedule) if s[0]<=target]
        if len(sessions)<2:return False
        with self.db:
            self.db.executemany("INSERT OR REPLACE INTO reference_calendar VALUES(?,?,?,?)",
                [(symbol,*s) for s in sessions])
            for prev,current in zip(sessions,sessions[1:]):
                self.db.execute("INSERT OR REPLACE INTO reference_sessions VALUES(?,?,?,?,?)",(symbol,current[0],*prev))
            if sessions[-1][0]<target and datetime.fromisoformat(target).weekday()<5:
                # IBKR historical RTH schedule may omit today before the open.
                # Previous actual session is usable; never certify today's calendar or reuse yesterday's references.
                self.db.execute("INSERT OR REPLACE INTO reference_sessions VALUES(?,?,?,?,?)",(symbol,target,*sessions[-1]))
                self.db.execute("DELETE FROM reference_calendar_checks WHERE symbol=? AND calendar_day=?",(symbol,target))
            else:
                self.db.execute("INSERT OR REPLACE INTO reference_calendar_checks VALUES(?,?,?)",(symbol,target,sessions[-1][0]))
        for cache in (self.cache,self.chart_cache,self.swing_cache):
            for key in list(cache):
                if key[0]==symbol:del cache[key]
        return True

    def plan(self,symbol,now=None):
        now=int(time.time()) if now is None else int(now)
        calendar_day=reference_target(now)
        day,now=self.anchor(symbol,now)
        checked=self.db.execute("SELECT 1 FROM reference_calendar_checks WHERE symbol=? AND calendar_day=?",(symbol,calendar_day)).fetchone()
        session=self.session(symbol,day)
        if not session:
            return calendar_day, [("schedule",calendar_day,0,0)]
        prev,a,b=session
        on0,on1=overnight_bounds(day)
        pn0,pn1=overnight_bounds(prev)
        windows=[("rth",prev,a,b),("post",prev,b,clock(prev,20)),
                 ("pre",prev,smart_start(prev),a)]
        if day<'2026-12-07':
            windows.extend([("overnight",day,on0,min(on1,now//300*300)),
                            ("overnight",prev,pn0,pn1)])
        if day>="2026-12-07":
            for d in (day,prev):
                if d<"2026-12-07":continue
                ea,eb=early_bounds(d)
                windows.append(("early",d,ea,min(eb,now//300*300)))
        end=min(clock(day,9,30),now//300*300)
        if end>smart_start(day):
            windows.insert(2,("pre",day,smart_start(day),end))
        current=self.db.execute("SELECT rth_start,rth_end FROM reference_calendar WHERE symbol=? AND day=?",(symbol,day)).fetchone()
        if current:
            ca,cb=current
            windows.extend([("rth",day,ca,min(cb,now//300*300)),
                            ("post",day,cb,min(clock(day,20),now//300*300))])
        pending=[]
        for seg,d,lo,hi in windows:
            if hi<=lo:continue
            prior=self.db.execute("""SELECT stop FROM reference_windows
                WHERE symbol=? AND day=? AND segment=? AND start=?""",(symbol,d,seg,lo)).fetchone()
            if not prior or prior[0]<hi:
                pending.append((seg,d,lo,hi))
        return day,pending

    def next_job(self,symbol,now=None,min_day=None):
        calendar_day=reference_target(int(time.time()) if now is None else int(now))
        check=self.db.execute("SELECT anchor_day FROM reference_calendar_checks WHERE symbol=? AND calendar_day=?",(symbol,calendar_day)).fetchone()
        if not check or (check[0]<calendar_day and datetime.fromisoformat(calendar_day).weekday()<5):
            if time.monotonic()>=self.retry.get((symbol,"schedule",calendar_day),0):
                return calendar_day,("schedule",calendar_day,0,0)
        day,jobs=self.plan(symbol,now)
        # Prior-session OHLCV (RTH first) precedes today's missing segments.
        jobs=sorted(jobs,key=lambda j:0 if j[0]=="schedule" else 1 if j[1]<day and j[0]=="rth" else 2 if j[1]<day else 3)
        for job in jobs:
            if min_day and job[0]!="schedule" and job[1]<min_day:continue
            if time.monotonic()>=self.retry.get((symbol,job[0],job[1]),0):
                return day,job
        return None

    async def recover(self,ib,contract,symbol,job):
        target,(seg,day,lo,hi)=job
        key=(symbol,seg,day)
        self.retry[key]=time.monotonic()+300
        started=time.monotonic()
        try:
            if seg=="schedule":
                schedule=await asyncio.wait_for(ib.reqHistoricalScheduleAsync(
                    contract,10,endDateTime=datetime.now(timezone.utc),useRTH=True),25)
                if self.record_calendar(symbol,target,schedule):
                    anchor,_=self.anchor(symbol)
                    LOG.info("REFFILL | %s | calendar anchor=%s",symbol,anchor)
                return
            # At most one day's minute bars; save only the requested D-1/D0 segment.
            request_contract=contract
            if seg in ("overnight","early"):
                # IBKR documents direct OVERNIGHT routing for overnight market data.
                # Copy, never mutate the live SMART contract.
                request_contract=copy(contract)
                request_contract.exchange="EARLY" if seg=="early" else "OVERNIGHT"
            bars=await ib.reqHistoricalDataAsync(request_contract,endDateTime=utc(hi),
                durationStr="1 D",barSizeSetting="1 min",whatToShow="TRADES",
                useRTH=seg=="rth",formatDate=2,keepUpToDate=False,timeout=25)
            count=self.store(symbol,day,seg,lo,hi,bars)
            if count:
                self.cache.pop((symbol,target),None)
                LOG.info("REFFILL | %s | %s %s bars=%d",symbol,day,seg,count)
            else:
                LOG.info("REFFILL | %s | %s %s empty/unverified; retry",symbol,day,seg)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            from .tickbackfill import log_history_error
            log_history_error("REFFILL",symbol,seg,exc,int((time.monotonic()-started)*1000),300)

    def store(self,symbol,day,seg,lo,hi,bars):
        rows=[]
        for bar in bars:
            if not isinstance(bar.date,datetime) or bar.date.tzinfo is None:
                continue
            ts=int(bar.date.timestamp())
            if not lo<=ts<hi:
                continue
            o,h,l,c,v=map(float,(bar.open,bar.high,bar.low,bar.close,bar.volume))
            if not all(math.isfinite(x) for x in (o,h,l,c,v)) or not (0<l<=min(o,c)<=max(o,c)<=h and v>=0):
                continue
            wap=float(getattr(bar,"average",0) or 0)
            if not math.isfinite(wap):wap=0.
            rows.append((symbol,day,ts,o,h,l,c,v,wap))
        if not rows:
            return 0
        # Do not mark empty responses as downloaded. Returned bars may be sparse.
        with self.db:
            self.db.executemany("INSERT OR REPLACE INTO reference_bars VALUES(?,?,?,?,?,?,?,?,?)",rows)
            self.db.execute("INSERT OR REPLACE INTO reference_windows VALUES(?,?,?,?,?,?)",
                (symbol,day,seg,lo,hi,len(rows)))
        for cache in (self.chart_cache,self.cache,self.swing_cache):
            for key in list(cache):
                if key[0]==symbol:
                    del cache[key]
        return len(rows)

    def profile_minutes(self,symbol,now=None):
        day,now=self.anchor(symbol,now)
        session=self.session(symbol,day)
        if not session:return []
        prev,a,b=session
        result=[]
        for d in (prev,day):
            lo,hi=overnight_bounds(d)
            cutoff=now//60*60
            routes=[("SMART",max(smart_start(d),clock(d,0)),min(clock(d,20),cutoff))]
            if d<'2026-12-07':routes.insert(0,("OVERNIGHT",lo,min(hi,cutoff)))
            else:routes.insert(0,("SMART_EVENING",smart_start(d),min(clock(d,0),cutoff)))
            for route,left,right in routes:
                if right<=left:continue
                rows={ts:dict(time=ts,open=o,high=h,low=l,close=c,volume=v)
                    for ts,o,h,l,c,v in self.v2_query(
                    "SELECT ts,open,high,low,close,volume FROM reference_bars WHERE symbol=? AND day=? AND ts>=? AND ts<?",
                    (symbol,d,left,right))}
                if rows:result.append((d,route,rows))
        return result

    def chart_history(self,symbol,minutes,now=None):
        """D-1 RTH/postmarket plus D0 premarket, aggregated to the chart timeframe."""
        now=int(time.time()) if now is None else int(now)
        day,now=self.anchor(symbol,now)
        session=self.session(symbol,day)
        if not session:
            return []
        prev,a,b=session
        end=min(clock(day,9,30),now//60*60)
        key=(symbol,day,minutes)
        old=self.chart_cache.get(key)
        if old and old[0]==end and old[1]==session:
            return old[2]
        pn0,pn1=overnight_bounds(prev)
        on0,on1=overnight_bounds(day)
        windows=[(prev,pn0,pn1,"D-1 overnight"),
                 (prev,smart_start(prev),a,"D-1 premarket"),
                 (prev,a,clock(prev,20),"D-1"),
                 (day,on0,min(on1,now//60*60),"D0 overnight"),
                 (day,smart_start(day),end,"D0 premarket")]
        groups={}
        # New SMART extended period includes the old overnight interval; don't count it twice.
        for d,lo,hi,label in windows:
            if d>='2026-12-07' and label.endswith("overnight"):continue
            for ts,o,h,l,c,v in self.db.execute(
                    """SELECT ts,open,high,low,close,volume FROM reference_bars
                    WHERE symbol=? AND day=? AND ts>=? AND ts<? ORDER BY ts""",
                    (symbol,d,lo,hi)):
                t=ts//(minutes*60)*(minutes*60)
                bar=groups.get(t)
                if bar is None:
                    groups[t]=dict(time=t,open=o,high=h,low=l,close=c,volume=v,
                        delta=None,unknown=None,footprint=[],source="historical",
                        session=label,backfill_minutes=1,captured_minutes=0)
                else:
                    bar["high"]=max(bar["high"],h)
                    bar["low"]=min(bar["low"],l)
                    bar["close"]=c
                    bar["volume"]+=v
                    bar["backfill_minutes"]+=1
        result=[b for _,b in sorted(groups.items())]
        self.chart_cache[key]=(end,session,result)
        for k in list(self.chart_cache):
            if k[0]==symbol and k[1]!=day:
                del self.chart_cache[k]
        return result

    def swing_profile(self,symbol,flow,recovered,minutes,now=None):
        """Previous RTH open through latest closed chart bar, including extended hours."""
        now=int(time.time()) if now is None else int(now)
        day,now=self.anchor(symbol,now)
        session=self.session(symbol,day)
        if not session:return None
        prev,start,_=session
        cutoff=now//(minutes*60)*(minutes*60)
        key=(symbol,day,minutes)
        sig=(session,cutoff,flow.day,len(flow.bars),len(recovered))
        cached=self.swing_cache.get(key)
        if cached and cached[0]==sig:return cached[1]
        # Official historical reference minutes win in their covered range.
        # Live captured and OHLCV-recovered D0 minutes supply the developing session.
        data={}
        if flow.day==day:
            for ts,b in {**recovered,**flow.bars}.items():
                if start<=ts<cutoff:
                    data[ts]=(b["high"],b["low"],b["volume"])
        for ts,h,l,v in self.db.execute("""SELECT ts,high,low,volume FROM reference_bars
                WHERE symbol=? AND day IN (?,?) AND ts>=? AND ts<? ORDER BY ts""",
                (symbol,prev,day,start,cutoff)):
            data[ts]=(h,l,v)
        result=full_swing_profile(list(data.values()))
        if result:
            result.update(anchor=start,cutoff=cutoff,minutes=minutes,
                          method="ASJR OF v1.7 full swing; 100 rows; 70% VA; OHLCV range allocation")
        self.swing_cache[key]=(sig,result)
        for k in list(self.swing_cache):
            if k[0]==symbol and k[1]!=day:del self.swing_cache[k]
        return result

    def read(self,symbol,day,lo,hi):
        return [dict(zip(("high","low","close","volume","wap"),r)) for r in self.v2_query(
            """SELECT high,low,close,volume,wap FROM reference_bars
                WHERE symbol=? AND day=? AND ts>=? AND ts<? ORDER BY ts""",(symbol,day,lo,hi))]

    def snapshot(self,symbol,bin_cents,now=None):
        now=int(time.time()) if now is None else int(now)
        day,now=self.anchor(symbol,now)
        key=(symbol,day)
        session=self.session(symbol,day)
        if not session:
            return dict(reference_target_day=day,reference_day=None,reference_levels={},reference_status="D-1 schedule pending")
        prev,a,b=session
        end=min(clock(day,9,30),now//60*60)
        cache=self.cache.get(key)
        if cache and cache[0]==bin_cents and cache[1]==end:
            return cache[2]
        reg=self.read(symbol,prev,a,b)
        post=self.read(symbol,prev,b,clock(prev,20))
        pre=self.read(symbol,day,smart_start(day),end)
        on0,on1=overnight_bounds(day)
        overnight=self.read(symbol,day,on0,min(on1,now//60*60)) if day<"2026-12-07" else []
        levels=reference_levels(reg,post+overnight,pre,bin_cents)
        def covered(d,seg,lo,hi):
            row=self.db.execute("""SELECT stop FROM reference_windows WHERE symbol=? AND day=?
                AND segment=? AND start=?""",(symbol,d,seg,lo)).fetchone()
            return bool(row and row[0]>=hi)
        regular_ok=covered(prev,"rth",a,b)
        post_ok=b>=clock(prev,20) or covered(prev,"post",b,clock(prev,20))
        pre_ok=end>=clock(day,9,30) and covered(day,"pre",smart_start(day),clock(day,9,30))
        # Never present an incomplete overnight range as a confirmed level.
        if not regular_ok:
            for k in ("pdh","pdl","poc_est","vah_est","val_est"):levels.pop(k,None)
        overnight_ok=now>=on1 and covered(day,"overnight",on0,on1)
        # Do not display the old incomplete OVH/OVL as full-session references.
        new_session=day>="2026-12-07"
        if not (post_ok and pre_ok and (new_session or overnight_ok)):
            levels.pop("ovh",None);levels.pop("ovl",None)
        overnight_status=("OVH/OVL SMART only; EARLY 20-21 ET unverified" if post_ok and pre_ok else "SMART pre/post pending") if new_session else ("overnight downloaded" if post_ok and pre_ok and overnight_ok else "overnight pending / unavailable")
        calendar_confirmed=bool(self.db.execute("SELECT 1 FROM reference_calendar WHERE symbol=? AND day=?",(symbol,day)).fetchone())
        result=dict(reference_target_day=day,reference_day=prev,reference_levels=levels,
            reference_provisional=["ovh","ovl"] if new_session and "ovh" in levels else [],
            reference_status=f"D-1 RTH bars {len(reg)} | SMART premarket bars {len(pre)} | "+overnight_status
            +" | VP estimate: minute WAP"+("" if calendar_confirmed else " | D0 calendar pending"))
        self.cache[key]=(bin_cents,end,result)
        for old in list(self.cache):
            if old[0]==symbol and old!=key:del self.cache[old]
        return result
