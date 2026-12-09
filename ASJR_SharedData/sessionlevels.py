"""V2 trading-date references, shared across chart frames; no broker I/O.
Historical day summaries are end-of-session context, NOT point-in-time replay.
"""
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
import time
import math
from .swingprofile import full_swing_profile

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

def week_key(day):
    d=datetime.fromisoformat(day).date()
    return (d-timedelta(days=d.weekday())).isoformat()

def weekly_sets(rows,days,target,cutoff,future,calendar=None,windows=None):
    """Trading-week summaries. Equities RTH, futures full session.
    No fallback to another week; OHLCV-estimated profile, no tick claims.
    Historical weeks are end-of-week summaries, not point-in-time replay.
    """
    calendar=calendar or {};windows=windows or {}
    grouped={}
    for t,r in rows.items():
        if t<cutoff:grouped.setdefault(trading_day(t,future),{})[t]=r
    def one_week(key):
        data=[];available=expected=0;known=True
        for i in range(5):
            day=shift(key,i)
            if day>target:break
            a,b=nominal(day,future)
            session=windows.get(day,[]) if future else []
            if future:
                if session:a,b=min(x for x,y in session),max(y for x,y in session)
                else:known=False
            else:
                if day in calendar:a,b=calendar[day]
                else:a,b=clock(day,9,30),clock(day,16);known=False
            stop=min(b,cutoff)
            for x,y in session or [(a,b)]:
                lo=max(a,x);hi=min(stop,y)
                if hi<=lo:continue
                expected+=(hi-lo)//60
                selected=[r for t,r in grouped.get(day,{}).items() if lo<=t<hi]
                data.extend(selected);available+=len(selected)
        values={};pair=extrema(data)
        if pair:values.update(high=pair[0],low=pair[1])
        profile=full_swing_profile(data,tick=.25 if future else .01)
        if profile:values.update({k+"_est":profile[k] for k in ("poc","vah","val")})
        developing=key==week_key(target) and cutoff<nominal(shift(key,4),future)[1]
        return dict(week=key,levels=values,available=available,expected=expected,
                    provisional=developing or not known or expected<=0 or available<expected,
                    method="1m OHLCV estimate",scope="CME full session" if future else "US equity RTH")
    keys={week_key(d) for d in days}|{week_key(target)}
    all_weeks={w:one_week(w) for w in keys|{shift(w,-7) for w in keys}}
    return {w:dict(current=all_weeks[w],previous=all_weeks[shift(w,-7)]) for w in sorted(keys)}

def valid_ohlcv(rows):
    out={}
    for t,o,h,l,c,v in rows:
        if not isinstance(t,(int,float)) or not math.isfinite(t) or t%60:continue
        if not all(isinstance(x,(int,float)) and math.isfinite(x) for x in (o,h,l,c,v)):continue
        if h>=max(o,c)>=min(o,c)>=l>0 and v>=0:
            out[int(t)]=(float(o),float(h),float(l),float(c),float(v))
    return out

def period_candles(rows,target,future,weekly=False,windows=None):
    """Aggregate actual available minutes into exchange trading dates/weeks.
    No synthetic candles or footprint; gaps remain partial.
    """
    result={}
    for t,(o,h,l,c,v) in sorted(rows.items()):
        day=trading_day(t,future)
        if day>target:continue
        a,b=nominal(day,future)
        if not a<=t<b:continue
        if future and windows and day in windows and not any(x<=t<y for x,y in windows[day]):continue
        key=week_key(day) if weekly else day
        stamp=nominal(key,future)[0]
        bar=result.get(key)
        if bar is None:
            bar=result[key]=dict(time=stamp,open=o,high=h,low=l,close=c,volume=v,
                period_key=key,period_day=day,minute_count=1,source="historical",
                footprint=[],delta=None,unknown=None,period_partial=True)
        else:
            bar.update(high=max(bar["high"],h),low=min(bar["low"],l),close=c,
                       volume=bar["volume"]+v,period_day=day,minute_count=bar["minute_count"]+1)
    return list(result.values())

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
            ohlcv=valid_ohlcv(self.db.execute("SELECT ts,open,high,low,close,volume FROM future_bars WHERE storage_key=? AND ts>=? AND ts<?",(key,lower,cutoff)))
        else:
            calendar={d:(a,b) for d,a,b in self.db.execute("SELECT day,rth_start,rth_end FROM reference_calendar WHERE symbol=? AND day>=?",(symbol,start_day)) }
            prior={d:p for d,p in self.db.execute("SELECT target_day,prev_day FROM reference_sessions WHERE symbol=? AND target_day>=?",(symbol,start_day))}
            ohlcv=valid_ohlcv(self.db.execute("SELECT ts,open,high,low,close,volume FROM reference_bars WHERE symbol=? AND ts>=? AND ts<?",(symbol,lower,cutoff)))
            # Historical reference bars take precedence over partially captured minutes.
            for t,b in valid_ohlcv(self.db.execute("SELECT ts,open,high,low,close,volume FROM candle_backfill WHERE symbol=? AND ts>=? AND ts<?",(symbol,lower,cutoff))).items():
                ohlcv.setdefault(t,b)
        for t,b in valid_ohlcv((t,b["open"],b["high"],b["low"],b["close"],b["volume"]) for t,b in flow.bars.items() if lower<=t<cutoff).items():
            ohlcv.setdefault(t,b)
        rows={t:(h,l,v) for t,(o,h,l,c,v) in ohlcv.items()}
        days=sorted({trading_day(t,future) for t in rows}|{target})
        # Do not silently skip a missing weekday and use an older day's levels.
        sets=make_sets(rows,days[-MAX_DAYS:],target,cutoff,future,calendar,prior,windows)
        current=sets[target]
        weeks=weekly_sets(rows,days[-MAX_DAYS:],target,cutoff,future,calendar,windows)
        result=dict(session_levels=sets,weekly_levels=weeks,reference_target_day=target,reference_day=current["prior_day"],
                    reference_levels=current["levels"],reference_provisional=current["provisional"],
                    opening_range_minutes=OR_MINUTES,
                    opening_range_status="15m opening range; provisional until verified",
                    reference_status="Trading-date 1m OHLCV estimates; * provisional / incomplete")
        for k in list(self.cache):
            if k[0]==symbol and k!=cache_key:del self.cache[k]
        self.cache[cache_key]=(cutoff,result,period_candles(ohlcv,target,future,windows=windows),period_candles(ohlcv,target,future,True,windows),windows)
        return result

    def long_bars(self,symbol,key,future,flow,minutes,now=None):
        now=int(time.time()) if now is None else int(now)
        cutoff=now//60*60
        entry=self.cache.get((symbol,key))
        if not entry:return []
        target=entry[1]["reference_target_day"]
        bars=[dict(b) for b in entry[2 if minutes==1440 else 3]]
        live=flow.bars.get(cutoff)
        if live and trading_day(cutoff,future)==target:
            row=valid_ohlcv([(cutoff,live["open"],live["high"],live["low"],live["close"],live["volume"])])
            partial=period_candles(row,target,future,minutes==10080,entry[4])
            if partial:
                b=partial[0]
                if bars and bars[-1]["period_key"]==b["period_key"]:
                    last=bars[-1]
                    last.update(high=max(last["high"],b["high"]),low=min(last["low"],b["low"]),
                        close=b["close"],volume=last["volume"]+b["volume"],
                        period_day=b["period_day"],minute_count=last["minute_count"]+1)
                else:bars.append(b)
        return bars
