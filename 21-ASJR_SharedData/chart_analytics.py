"""V2 chart-only observed VWAP and verified 15-minute RTH opening range.

No new market requests. Captured trade-price moments are exact for observed
prints; recovered footprint moments are bin estimates, never coverage proof.
"""
import math
from datetime import datetime,timedelta
from zoneinfo import ZoneInfo
ET=ZoneInfo("America/New_York")
OR_MINUTES=15

def combine(a,b):
    wa,ma,qa=a;wb,mb,qb=b
    if not wb:return a
    if not wa:return b
    total=wa+wb;d=mb-ma
    return total,ma+d*wb/total,qa+qb+d*d*wa*wb/total

def equity_session(ts):
    dt=datetime.fromtimestamp(ts,ET)
    following=dt.date()+timedelta(days=1)
    # Existing SMART session policy from Dec 7; older overnight route
    # starts 18 ET Sunday / 20 ET other evenings.
    boundary=21 if following.isoformat()>="2026-12-07" else 18 if dt.weekday()==6 else 20
    return (following if dt.hour>=boundary else dt.date()).isoformat()

def series(flow,ready,minutes,session_fn):
    observed={ts:(moment,False) for ts,moment in flow.minute_moments.items()}
    for ts,d in ready.items():
        if ts in flow.bars:continue
        moment=(0.,0.,0.)
        for r in d.get("bar",{}).get("footprint",[]):
            size=sum(r.get(k,0) for k in ("buy","sell","unknown"))
            price=r["cents"]/100
            if size>0 and math.isfinite(size) and math.isfinite(price):
                moment=combine(moment,(size,price,0.))
        if moment[0]:observed[ts]=(moment,True)
    points={};day=None;moment=(0.,0.,0.);estimated=False
    for ts,(sample,approx) in sorted(observed.items()):
        key=session_fn(ts)
        if key!=day:day=key;moment=(0.,0.,0.);estimated=False
        moment=combine(moment,sample);estimated=estimated or approx
        volume,mean,m2=moment
        if not volume:continue
        sd=math.sqrt(max(0.,m2/volume));bucket=ts//(minutes*60)*(minutes*60)
        # A large chart bucket may straddle an actual session boundary. Use
        # the last observed minute's session, not the bucket start's session.
        points[bucket]=dict(time=bucket,day=day,vwap=mean,sigma=sd,upper1=mean+sd,lower1=mean-sd,
            upper2=mean+2*sd,lower2=mean-2*sd,estimated=estimated)
    return list(points.values())

def enrich_vwap(snapshot,flow,ready,minutes,session_fn):
    points=series(flow,ready,minutes,session_fn)
    valid={b["time"] for b in snapshot["bars"]}
    snapshot["vwap_points"]=[p for p in points if p["time"] in valid]
    snapshot["vwap_provenance"]="Observed trade prices; recovered price bins estimated; coverage not certified"
    return snapshot

def opening_range(db,key,day,lo,hi,now,future=False):
    stop=lo+OR_MINUTES*60
    if not day or stop>min(hi,now):return None
    if future:
        checkpoint=db.execute("SELECT 1 FROM future_windows WHERE storage_key=? AND start<=? AND stop>=?",(key,lo,stop)).fetchone()
        rows=db.execute("SELECT ts,high,low FROM future_bars WHERE storage_key=? AND ts>=? AND ts<? ORDER BY ts",(key,lo,stop)).fetchall()
    else:
        checkpoint=db.execute("SELECT 1 FROM reference_windows WHERE symbol=? AND day=? AND segment='rth' AND start=? AND stop>=?",(key,day,lo,stop)).fetchone()
        rows=db.execute("SELECT ts,high,low FROM reference_bars WHERE symbol=? AND day=? AND ts>=? AND ts<? ORDER BY ts",(key,day,lo,stop)).fetchall()
    if not checkpoint or [r[0] for r in rows]!=list(range(lo,stop,60)):return None
    if any(not (math.isfinite(h) and math.isfinite(l) and 0<l<=h) for _,h,l in rows):return None
    return dict(orh=max(r[1] for r in rows),orl=min(r[2] for r in rows))

def enrich_range(snapshot,result):
    snapshot["opening_range_minutes"]=OR_MINUTES
    snapshot["opening_range_status"]="15m RTH official OHLCV" if result else "15m RTH pending verified minute coverage"
    if result:snapshot.setdefault("reference_levels",{}).update(result)
    return snapshot
