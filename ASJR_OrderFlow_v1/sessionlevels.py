"""V2 trading-date references, shared across chart frames; no broker I/O.
Historical day summaries are end-of-session context, NOT point-in-time replay.
"""
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
import time
import math
from swingprofile import full_swing_profile

ET=ZoneInfo("America/New_York")
OR_MINUTES=15
MAX_DAYS=32

def shift(day,n):
    return (datetime.fromisoformat(day).date()+timedelta(days=n)).isoformat()

def clock(day,h,m=0):
    return int(datetime.fromisoformat(day).replace(hour=h,minute=m,tzinfo=ET).timestamp())

def stock_start(day):
    prev=shift(day,-1)
    return clock(prev,18 if datetime.fromisoformat(day).weekday()==0 else 20)

def trading_day(ts,future):
    d=datetime.fromtimestamp(ts,ET)
    day=d.date().isoformat()
    boundary=18 if future or d.weekday()==6 else 20
    if d.hour>=boundary:day=shift(day,1)
    # Closed weekends retain Friday as the context until Sunday evening.
    while datetime.fromisoformat(day).weekday()>=5:day=shift(day,-1)
    return day

def nominal(day,future):
    start=clock(shift(day,-1),18) if future else stock_start(day)
    return start,clock(day,17 if future else 20)

def prior_weekday(day):
    p=shift(day,-1)
    while datetime.fromisoformat(p).weekday()>=5:p=shift(p,-1)
    return p

def valid_rows(rows):
    return {int(t):(float(h),float(l),float(v)) for t,h,l,v in rows
            if t%60==0 and all(math.isfinite(x) for x in (h,l,v)) and h>=l>0 and v>=0}

def extrema(rows):
    return (max(r[0] for r in rows),min(r[1] for r in rows)) if rows else None

def make_sets(rows,days,target,cutoff,future,calendar=None,prior_days=None,windows=None):
    """One-minute OHLCV only. Missing minutes are never treated as zero.
    A sparse window remains provisional; no later session data enters a historical set.
    """
    calendar=calendar or {};prior_days=prior_days or {};windows=windows or {}
    grouped={}
    for t,r in rows.items():grouped.setdefault(trading_day(t,future),{})[t]=r
    out={}
    for day in days:
        start,end=nominal(day,future)
        # Broker-confirmed shortened session bounds for CME when available.
        sessions=windows.get(day,[])
        if future and sessions:start,end=min(a for a,b in sessions),max(b for a,b in sessions)
        rth0,rth1=calendar.get(day,(clock(day,9,30),clock(day,16)))
        prev=prior_days.get(day,prior_weekday(day))
        pstart,pend=nominal(prev,future)
        pwin=windows.get(prev,[])
        if future and pwin:pstart,pend=min(a for a,b in pwin),max(b for a,b in pwin)
        if not future:pstart,pend=calendar.get(prev,(clock(prev,9,30),clock(prev,16)))
        stop=min(cutoff,end)
        current=grouped.get(day,{})
        previous=grouped.get(prev,{})
        refs={};provisional=[];coverage={}
        def sample(source,a,b,expected_windows=None):
            selected=[r for t,r in source.items() if a<=t<b]
            expected=sum(max(0,(min(b,y)-max(a,x))//60) for x,y in expected_windows) if expected_windows else max(0,(b-a)//60)
            # Count only expected timestamps when broker windows are available.
            count=sum(1 for t in source if a<=t<b and (not expected_windows or any(x<=t<y for x,y in expected_windows)))
            return selected,expected>0 and count>=expected,count,expected
        def add_pair(keys,source,a,b,known=True,developing=False,expected_windows=None):
            data,complete,n,total=sample(source,a,b,expected_windows)
            coverage[keys[0]]=dict(available=n,expected=total,complete=complete and known and not developing)
            values=extrema(data)
            if values:
                refs.update(zip(keys,values))
                if not complete or not known or developing:provisional.extend(keys)
        def add_profile(prefix,source,a,b,known=True,developing=False,expected_windows=None):
            data,complete,n,total=sample(source,a,b,expected_windows)
            coverage[prefix+"poc_est"]=dict(available=n,expected=total,complete=complete and known and not developing)
            p=full_swing_profile(data,tick=.25 if future else .01)
            if p:
                keys=[prefix+k+"_est" for k in ("poc","vah","val")]
                refs.update(zip(keys,(p["poc"],p["vah"],p["val"])))
                if not complete or not known or developing:provisional.extend(keys)
        prior_known=bool(pwin) if future else prev in calendar
        add_pair(("pdh","pdl"),previous,pstart,pend,prior_known,expected_windows=pwin or None)
        add_profile("d1_",previous,pstart,pend,prior_known,expected_windows=pwin or None)
        # Overnight starts at trading-day open, not yesterday's regular close.
        ov_end=min(stop,rth0)
        add_pair(("ovh","ovl"),current,start,ov_end,True,stop<rth0, sessions or None)
        # Opening range develops only after RTH begins; fixed at 09:45 ET.
        or_end=min(stop,rth0+OR_MINUTES*60,rth1)
        add_pair(("orh","orl"),current,rth0,or_end, future or day in calendar,stop<rth0+OR_MINUTES*60)
        add_profile("d0_",current,start,stop,True,day==target and cutoff<end,sessions or None)
        out[day]=dict(day=day,prior_day=prev,start=start,end=end,asof=stop,
                      levels=refs,provisional=sorted(set(provisional)),coverage=coverage,
                      historical=day!=target,opening_range_minutes=OR_MINUTES)
    return out

class SessionLevels:
    def __init__(self,db):self.db=db;self.cache={}
    def snapshot(self,symbol,key,future,flow,now=None,schedules=None):
        now=int(time.time()) if now is None else int(now)
        cutoff=now//60*60;target=trading_day(now,future)
        cache_key=(symbol,key)
        old=self.cache.get(cache_key)
        if old and old[0]==cutoff:return old[1]
        start_day=shift(target,-MAX_DAYS)
        lower=nominal(start_day,future)[0]
        calendar={};prior={};windows={}
        if future:
            for d,a,b in schedules or []:windows.setdefault(d,[]).append((a,b))
            dates=sorted(windows)
            for a,b in zip(dates,dates[1:]):prior[b]=a
            rows=valid_rows(self.db.execute("SELECT ts,high,low,volume FROM future_bars WHERE storage_key=? AND ts>=? AND ts<?",(key,lower,cutoff)))
        else:
            calendar={d:(a,b) for d,a,b in self.db.execute("SELECT day,rth_start,rth_end FROM reference_calendar WHERE symbol=? AND day>=?",(symbol,start_day)) }
            prior={d:p for d,p in self.db.execute("SELECT target_day,prev_day FROM reference_sessions WHERE symbol=? AND target_day>=?",(symbol,start_day))}
            rows=valid_rows(self.db.execute("SELECT ts,high,low,volume FROM reference_bars WHERE symbol=? AND ts>=? AND ts<?",(symbol,lower,cutoff)))
            # Historical reference bars take precedence over partially captured minutes.
            for t,h,l,v in self.db.execute("SELECT ts,high,low,volume FROM candle_backfill WHERE symbol=? AND ts>=? AND ts<?",(symbol,lower,cutoff)):
                if t%60==0 and all(math.isfinite(x) for x in (h,l,v)) and h>=l>0 and v>=0:rows.setdefault(t,(h,l,v))
        for t,b in flow.bars.items():
            if lower<=t<cutoff and t%60==0 and all(math.isfinite(b[k]) for k in ("high","low","volume")) and b["high"]>=b["low"]>0 and b["volume"]>=0:rows.setdefault(t,(b["high"],b["low"],b["volume"]))
        days=sorted({trading_day(t,future) for t in rows}|{target})
        # Do not silently skip a missing weekday and use an older day's levels.
        sets=make_sets(rows,days[-MAX_DAYS:],target,cutoff,future,calendar,prior,windows)
        current=sets[target]
        result=dict(session_levels=sets,reference_target_day=target,reference_day=current["prior_day"],
                    reference_levels=current["levels"],reference_provisional=current["provisional"],
                    opening_range_minutes=OR_MINUTES,
                    opening_range_status="15m opening range; provisional until verified",
                    reference_status="Trading-date 1m OHLCV estimates; * provisional / incomplete")
        for k in list(self.cache):
            if k[0]==symbol and k!=cache_key:del self.cache[k]
        self.cache[cache_key]=(cutoff,result)
        return result
