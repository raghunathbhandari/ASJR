"""Bounded exact-input reuse for V2 historical-only chart buckets.

Uses existing per-selected-flow memo; V1 and mixed buckets use original path.
Keep floating-point accumulation order, never mutate captured/historical inputs.
"""
from .engine import active_profile_cache

def candle_values(parts):
    return dict(open=parts[0][1]["open"],close=parts[-1][1]["close"],
        high=max(b["high"] for _,b in parts),low=min(b["low"] for _,b in parts),
        volume=sum(b["volume"] for _,b in parts))

def historical_candles(groups,recovered,minutes):
    cache=active_profile_cache()
    if cache is None:return {}
    candidates={};key=[];weight=0
    for t,parts in groups.items():
        if not all(ts in recovered for ts,_ in parts):continue
        weight+=len(parts)
        if weight>12000:return {}
        candidates[t]=parts
        key.append((t,tuple((ts,b["open"],b["high"],b["low"],b["close"],b["volume"]) for ts,b in parts)))
    if not key:return {}
    return cache.memo_profile(("historical-candles",minutes,tuple(key)),weight,
                              lambda:{t:candle_values(parts) for t,parts in candidates.items()})

def footprint_values(parts,initial=()):
    fp={r["cents"]:dict(r) for r in initial}
    for d in parts:
        for r in d["bar"]["footprint"]:
            a=fp.setdefault(r["cents"],dict(cents=r["cents"],buy=0.,sell=0.,unknown=0.))
            for side in ("buy","sell","unknown"):a[side]+=r[side]
    return [fp[k] for k in sorted(fp)]

def historical_footprints(groups,bars,minutes):
    cache=active_profile_cache()
    if cache is None:return {}
    candidates={};key=[];weight=0
    for t,parts in groups.items():
        if t not in bars or bars[t]["footprint"]:continue
        rows=[]
        for d in parts:
            fp=d["bar"]["footprint"]
            weight+=1+len(fp)
            if weight>12000:return {}
            rows.append((d["bar"]["delta"],d["bar"]["unknown"],
                         tuple((r["cents"],r["buy"],r["sell"],r["unknown"]) for r in fp)))
        candidates[t]=parts;key.append((t,tuple(rows)))
    if not key:return {}
    def compute():
        return {t:dict(delta=sum(d["bar"]["delta"] for d in parts),
                       unknown=sum(d["bar"]["unknown"] for d in parts),
                       footprint=footprint_values(parts)) for t,parts in candidates.items()}
    return cache.memo_profile(("historical-footprints",minutes,tuple(key)),weight,compute)
