"""Deterministic offline aggregate/transport benchmark. No broker, no database."""
import json
import random
import statistics
import sys
import time
from pathlib import Path
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT.parent/'ASJR_OrderFlow_v1'))
from engine import Flow, FlowSnapshotCache
from stream_delta import delta,encode

FRAMES=(5,15,60)

def run():
    rng=random.Random(823)
    flow=Flow(25,20,day_fn=lambda _: 'fixture')
    start=1700000040
    for minute in range(720):
        for i in range(30):
            flow.add(start+minute*60+i,5000+rng.randrange(80)*.25,1+rng.randrange(6),rng.choice(('buy','sell','unknown')))
    cache=FlowSnapshotCache()
    elapsed_full=[];elapsed_cached=[];full_bytes=patch_bytes=0
    previous=None
    # Warm the cache, then change just the tail bucket on each iteration.
    with cache.activate(flow):
        for m in FRAMES:flow.snapshot(m)
    for i in range(20):
        flow.add(start+719*60+30+i,5000+rng.randrange(80)*.25,1,'buy')
        begin=time.perf_counter()
        full=[flow.full_snapshot(m) for m in FRAMES]
        elapsed_full.append((time.perf_counter()-begin)*1000)
        begin=time.perf_counter()
        with cache.activate(flow):cached=[flow.snapshot(m) for m in FRAMES]
        elapsed_cached.append((time.perf_counter()-begin)*1000)
        if full!=cached:raise AssertionError('Aggregate mismatch')
        # Detach volumes and all nested data just as the V2 payload does.
        data=json.loads(json.dumps(dict(full[0],symbol='MES',contract='FIXTURE',timeframe=5)))
        current=dict(type='snapshot',revision=i+1,data=data)
        if previous is not None:
            patch=delta(previous,current)
            full_bytes+=len(encode(current))
            patch_bytes+=len(encode(patch if patch is not None else current))
        previous=current
    result=dict(scope='synthetic captured-flow only; excludes historical merge, SQLite, broker, rendering and VPS load',
                minutes=720,timeframes=list(FRAMES),iterations=20,
                full_median_ms=round(statistics.median(elapsed_full),3),
                cached_median_ms=round(statistics.median(elapsed_cached),3),
                full_update_bytes=full_bytes,incremental_update_bytes=patch_bytes,
                reduction_percent=round(100*(1-patch_bytes/full_bytes),2),
                exact_parity=True,cache=cache.metrics())
    assert result['cache']['reused_buckets']>0
    print('PERFORMANCE_FIXTURE '+json.dumps(result,allow_nan=False))
    return result

if __name__=='__main__':run()
