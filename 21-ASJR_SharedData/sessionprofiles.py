"""Separate previous OHLCV session and current observed tick profile for chart display."""
from .engine import value_area, active_profile_cache
from .swingprofile import full_swing_profile

def previous_profile(day,bars,tick,scope,complete=False):
    if not day:return None
    p=full_swing_profile([(b["high"],b["low"],b["volume"]) for b in bars],tick=tick)
    if p is None:return None
    p.update(day=day,scope=scope,method="minute OHLCV estimate",coverage="checkpoint complete" if complete else "coverage unverified")
    return p

def current_profile(day,flow,ready,in_session):
    cache=active_profile_cache()
    if cache is None:
        return _current_profile(day,flow,ready,in_session)
    # Freeze included inputs in original summation order.
    live=[]
    recovered=[]
    weight=0
    for ts,fp in flow.footprint.items():
        if not in_session(ts):continue
        cells=tuple((cents,data.get('buy',0),data.get('sell',0),data.get('unknown',0))
                    for cents,data in fp.items())
        weight+=1+len(cells)
        if weight>12000:
            cache.memo_bypasses+=1
            return _current_profile(day,flow,ready,in_session)
        live.append((ts,cells))
    for ts,data in ready.items():
        if ts in flow.bars or not in_session(ts):continue
        cells=tuple((r['price'],r.get('buy',0),r.get('sell',0),r.get('unknown',0))
                    for r in data['profile'])
        weight+=1+len(cells)
        if weight>12000:
            cache.memo_bypasses+=1
            return _current_profile(day,flow,ready,in_session)
        recovered.append((ts,cells))
    key=('current',day,flow.bin_cents,tuple(live),tuple(recovered),tuple(sorted(getattr(flow,'reviewed_repair_minutes',()))))
    return cache.memo_profile(key,weight,lambda:_current_profile(day,flow,ready,in_session))


def _current_profile(day,flow,ready,in_session):
    rows={}
    def add(cents,data):
        r=rows.setdefault(cents,dict(price=cents/100,buy=0.,sell=0.,unknown=0.))
        for side in ("buy","sell","unknown"):r[side]+=data.get(side,0)
    live=0
    for ts,fp in flow.footprint.items():
        if not in_session(ts):continue
        live+=1
        for cents,data in fp.items():add(cents,data)
    repaired=sum(ts in getattr(flow,'reviewed_repair_minutes',()) and in_session(ts) for ts in flow.footprint)
    recovered=0
    for ts,data in ready.items():
        if ts in flow.bars or not in_session(ts):continue
        recovered+=1
        for r in data["profile"]:add(round(r["price"]*100),r)
    result=[]
    for _,r in sorted(rows.items()):
        result.append(dict(r,volume=r["buy"]+r["sell"]+r["unknown"],delta=r["buy"]-r["sell"]))
    return dict(day=day,rows=result,levels=value_area(result),method="captured/recovered ticks",
                live_minutes=live-repaired,recovered_minutes=recovered,coverage="not certified",step=flow.bin_cents/100,
                **({"reviewed_repair_minutes":repaired} if repaired else {}))
