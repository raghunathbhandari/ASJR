"""Candle-only chart projection. No broker IO, synthetic ticks or order permission."""
from datetime import datetime
from zoneinfo import ZoneInfo
import math
from .sessionlevels import clock, shift, week_key, make_sets, weekly_sets
from .swingprofile import full_swing_profile

ET=ZoneInfo("America/New_York")
FRAMES=(1,5,15,60,240,1440,10080)

def day_key(ts):
    return datetime.fromtimestamp(ts,ET).date().isoformat()

def aggregate(rows,minutes):
    if minutes not in FRAMES:raise ValueError("Invalid candle timeframe")
    out={}
    for b in rows:
        t=b["time"];day=day_key(t)
        # No overnight route in the secondary pilot.
        if not clock(day,4)<=t<clock(day,20):continue
        if minutes>=1440:
            period=week_key(day) if minutes==10080 else day
            stamp=clock(period,4)
        else:
            period=None;stamp=t//(minutes*60)*(minutes*60)
        item=out.get(stamp)
        if item is None:
            item=out[stamp]=dict(time=stamp,open=b["open"],high=b["high"],low=b["low"],
                close=b["close"],volume=b["volume"],footprint=[],delta=None,unknown=None,
                minute_count=1,source="candle",period_day=day)
            if period:item.update(period_key=period,period_partial=True)
        else:
            item.update(high=max(item["high"],b["high"]),low=min(item["low"],b["low"]),
                close=b["close"],volume=item["volume"]+b["volume"],period_day=day,
                minute_count=item["minute_count"]+1)
    return list(out.values())

def estimate_vwap(rows,minutes):
    if minutes>=1440:return []
    result={};day=None;vol=pv=p2=0.
    for b in rows:
        t=b["time"];d=day_key(t)
        if d!=day:day=d;vol=pv=p2=0.
        p=(b["high"]+b["low"]+b["close"])/3;v=b["volume"]
        vol+=v;pv+=p*v;p2+=p*p*v
        if vol<=0:continue
        mean=pv/vol;sigma=math.sqrt(max(0,p2/vol-mean*mean))
        stamp=t//(minutes*60)*(minutes*60)
        result[stamp]=dict(time=stamp,vwap=mean,sigma=sigma,upper1=mean+sigma,lower1=mean-sigma,
                          upper2=mean+2*sigma,lower2=mean-2*sigma,day=day)
    return list(result.values())

def profile(rows,current=False):
    if not rows:return None
    p=full_swing_profile([(b["high"],b["low"],b["volume"]) for b in rows])
    if not p:return None
    p=dict(p,coverage="OHLCV estimated; available minutes only")
    if current:
        p["rows"]=[dict(price=p["bottom"]+(i+.5)*p["step"],volume=v) for i,v in enumerate(p["rows"]) if v>0]
    return p

class SecondaryCharts:
    def __init__(self,multi):
        self.multi=multi
        self.cache={}
    def _closed(self,meta,now):
        m=self.multi;k=meta.con_id
        cutoff=int(now)//60*60
        key=(k,cutoff,m.worker.stored,tuple(m.calendar.get(k,(None,[],0))[1]))
        old=self.cache.get(k)
        if old and old[0]==key:return old[1]
        lower=cutoff-31*86400
        rows=m.worker.store.bars(k,lower,cutoff)
        rows=[b for b in rows if clock(day_key(b["time"]),4)<=b["time"]<clock(day_key(b["time"]),20)]
        today=day_key(now)
        plan=m.plans.get(k,{})
        # A weekend/holiday without a verified session does not silently get Friday's levels.
        target=today
        dates=sorted({day_key(b["time"]) for b in rows}|{target})
        known=sorted({d for d,a,b in m.calendar.get(k,(None,[],0))[1]})
        prior={b:a for a,b in zip(known,known[1:])}
        # Extended schedule is not a verified RTH calendar. Keep all references provisional.
        samples={b["time"]:(b["high"],b["low"],b["volume"]) for b in rows}
        sets=make_sets(samples,dates,target,cutoff,False,prior_days=prior)
        weeks=weekly_sets(samples,dates,target,cutoff,False)
        for entry in sets.values():
            entry["provisional"]=sorted(entry["levels"])
            for cov in entry["coverage"].values():cov["complete"]=False
        for entry in weeks.values():
            entry["current"]["provisional"]=True;entry["previous"]["provisional"]=True
        current=sets[target]
        prev=prior.get(target,current["prior_day"])
        d0=[b for b in rows if day_key(b["time"])==target]
        d1=[b for b in rows if day_key(b["time"])==prev and clock(prev,9,30)<=b["time"]<clock(prev,16)]
        payload=dict(day=target,reference_target_day=target,reference_day=prev,
            session_levels=sets,weekly_levels=weeks,reference_levels=current["levels"],
            reference_provisional=current["provisional"],
            reference_status="OHLCV estimates; RTH calendar/coverage provisional; no overnight route",
            opening_range_minutes=15,opening_range_status="15m provisional",
            current_session_profile=profile(d0,True),previous_session_profile=profile(d1),
            period_provenance="Available 1m OHLCV, no tick data",
            vwap_provenance="HLC3 volume-weighted minute estimate; available minutes")
        result=(rows,payload)
        self.cache={k:(key,result)} # only selected instrument, not all 20 histories
        return result

    def snapshot(self,meta,minutes,now):
        m=self.multi;k=meta.con_id
        rows,payload=self._closed(meta,now)
        live=m.worker.developing.get(k)
        if live and live.ts==int(now)//60*60 and clock(day_key(live.ts),4)<=live.ts<clock(day_key(live.ts),20):
            rows=rows+[dict(time=live.ts,open=live.open,high=live.high,low=live.low,close=live.close,volume=live.volume)]
        bars=aggregate(rows,minutes)
        updated=m.worker.updated.get(k)
        age=max(0,now-updated) if updated is not None else None
        enabled=k in m.worker.desired
        if not enabled:status="DISABLED"
        elif m.registry_error or m.worker.write_fault:status="COVERAGE UNVERIFIED"
        elif m.paused or m.owner.state!="CONNECTED":status="WAITING / STALE"
        elif k in m.worker.errors:status="ERROR"
        elif k not in m.worker.active:status="SUBSCRIBING"
        elif not m.plans.get(k,{}).get("open"):status="SESSION CLOSED / UNVERIFIED"
        elif age is not None and age<=30:status="RECEIVING"
        else:status="WAITING / STALE"
        return dict(payload,symbol=meta.symbol,contract=None,con_id=k,data_mode="candles",
            instrument_meta=dict(con_id=k,min_tick=meta.min_tick,multiplier=1,currency="USD"),
            volume_unit="shares",bin_cents=1,status=status,connection=m.owner.state,demo=False,
            age=age,last_ts=updated if updated is not None else None,bars=bars,
            vwap_points=estimate_vwap(rows,minutes),profile=[],levels={},bubbles=[],trades=0,
            error="Candle source unavailable" if status=="ERROR" else "",trade_ready=False)
