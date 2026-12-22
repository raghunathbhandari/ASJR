"""TradingView ASJR OF v1.7 total-volume profile parity, using minute OHLCV."""
import math
from .engine import active_profile_cache

def full_swing_profile(samples,count=100,va=.70,tick=.01):
    cache = active_profile_cache()
    if cache is None:
        return _full_swing_profile(samples,count,va,tick)
    rows = tuple(tuple(row) for row in samples)
    return cache.memo_profile(('swing',count,va,tick,rows),len(rows),
                              lambda: _full_swing_profile(rows,count,va,tick))


def _full_swing_profile(samples,count=100,va=.70,tick=.01):
    # Pine v1.7: positive-volume samples only; adaptive rows rounded to mintick.
    samples=[(float(h),float(l),float(v)) for h,l,v in samples
             if all(math.isfinite(float(x)) for x in (h,l,v)) and h>=l>0 and v>0]
    if not samples:return None
    bottom=math.floor(min(l for h,l,v in samples)/tick+1e-9)*tick
    hi=max(h for h,l,v in samples)
    step=max(tick,math.ceil((hi-bottom)/count/tick-1e-9)*tick)
    totals=[0.]*count
    for h,l,v in samples:
        i0=max(0,min(count-1,math.floor((l-bottom)/step+1e-9)))
        i1=max(i0,min(count-1,math.floor((h-bottom)/step+1e-9)))
        if h<=l or i0==i1:
            totals[i0]+=v
        else:
            for i in range(i0,i1+1):
                overlap=max(0.,min(h,bottom+(i+1)*step)-max(l,bottom+i*step))
                totals[i]+=v*overlap/(h-l)
    total=sum(totals)
    if total<=0:return None
    p=max(range(count),key=totals.__getitem__)
    left=right=p
    accum=totals[p]
    while accum<total*va and (left>0 or right<count-1):
        below=totals[left-1] if left>0 else -1.
        above=totals[right+1] if right<count-1 else -1.
        if above>=below and right<count-1:
            right+=1;accum+=totals[right]
        elif left>0:
            left-=1;accum+=totals[left]
        else:break
    return dict(poc=bottom+(p+.5)*step,val=bottom+left*step,
                vah=bottom+(right+1)*step,step=step,bottom=bottom,
                volume=total,rows=totals,samples=len(samples))
