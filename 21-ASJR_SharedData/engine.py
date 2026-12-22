"""Trade-based aggregates. No trading or external dependencies."""
from dataclasses import dataclass, field
from datetime import datetime, timezone
from math import isfinite
from collections import defaultdict, deque, OrderedDict
from contextvars import ContextVar
from contextlib import contextmanager
from copy import deepcopy
from zoneinfo import ZoneInfo

ET = ZoneInfo("America/New_York")

def day_et(ts):
    return datetime.fromtimestamp(ts, timezone.utc).astimezone(ET).date().isoformat()

def session_start(flow):
    """Regular US session open, retaining earlier live premarket coverage if present."""
    if not flow.day or not flow.bars:
        return 0
    d=datetime.fromisoformat(flow.day).replace(hour=9,minute=30,tzinfo=ET)
    return min(min(flow.bars),int(d.timestamp()))

def classify(price, bid, ask, quote_age, max_age=2.0):
    """Quote-rule inference. Do not invent a side for inside-spread/stale trades."""
    if (not all(isfinite(x) for x in (price, bid, ask, quote_age))
            or not 0 < bid < ask or not 0 <= quote_age <= max_age):
        return "unknown"
    if price >= ask:
        return "buy"
    if price <= bid:
        return "sell"
    return "unknown"

def value_area(rows):
    if not rows:
        return None
    # Ascending integer price bins; ties resolved toward lower price.
    poc = max(range(len(rows)), key=lambda i: rows[i]["volume"])
    lo = hi = poc
    total = sum(r["volume"] for r in rows)
    covered = rows[poc]["volume"]
    while covered < total * .7 and (lo > 0 or hi < len(rows)-1):
        left = rows[lo-1]["volume"] if lo > 0 else -1
        right = rows[hi+1]["volume"] if hi < len(rows)-1 else -1
        if left >= right:
            lo -= 1
            covered += rows[lo]["volume"]
        else:
            hi += 1
            covered += rows[hi]["volume"]
    return {"poc": rows[poc]["price"], "val": rows[lo]["price"], "vah": rows[hi]["price"]}

_v2_snapshot_cache = ContextVar('v2_snapshot_cache', default=None)


def active_profile_cache():
    return _v2_snapshot_cache.get()

def aggregate_bars(minute_bars, footprint, minutes):
    bars = {}
    footprints = {}
    for _, b in sorted(minute_bars.items()):
        key = b["time"] // (minutes*60) * minutes*60
        if key not in bars:
            bars[key] = {k: b[k] for k in ("open","high","low","close","volume","delta","unknown")}
            bars[key]["time"] = key
        else:
            a = bars[key]
            a["high"], a["low"], a["close"] = max(a["high"],b["high"]), min(a["low"],b["low"]), b["close"]
            for k in ("volume","delta","unknown"):
                a[k] += b[k]
        target = footprints.setdefault(key, {})
        for p, v in footprint.get(b["time"], {}).items():
            a = target.setdefault(p, dict(buy=0., sell=0., unknown=0.))
            for side in a:
                a[side] += v[side]
    for key, bar in bars.items():
        bar["footprint"] = [dict(cents=p, **v) for p, v in sorted(footprints[key].items())]
    return bars

@dataclass
class Flow:
    bin_cents: int = 10
    big_size: float = 500
    day: str = ""
    first_ts: int = 0
    last_ts: int = 0
    trades: int = 0
    volumes: dict = field(default_factory=lambda: dict(buy=0., sell=0., unknown=0.))
    bars: dict = field(default_factory=dict)
    footprint: dict = field(default_factory=dict)
    bins: dict = field(default_factory=lambda: defaultdict(lambda: dict(buy=0., sell=0., unknown=0.)))
    bubbles: deque = field(default_factory=lambda: deque(maxlen=1000))
    gaps: int = 0
    day_fn: object = day_et
    reviewed_repair_minutes: set = field(default_factory=set)
    minute_moments: dict = field(default_factory=dict)

    def add(self, ts, price, size, side):
        if not (isfinite(price) and isfinite(size) and price > 0 and size > 0):
            return
        day = self.day_fn(ts)
        if self.day and day < self.day:
            return
        if day != self.day:
            self.day, self.first_ts, self.last_ts, self.trades = day, ts, 0, 0
            self.volumes = dict(buy=0., sell=0., unknown=0.)
            self.bars.clear()
            self.footprint.clear()
            self.bins.clear()
            self.bubbles.clear()
            self.gaps = 0
            self.reviewed_repair_minutes.clear()
            self.minute_moments.clear()
        self.first_ts = min(self.first_ts, ts)
        self.last_ts = max(self.last_ts, ts)
        self.trades += 1
        self.volumes[side] += size
        bucket = ts // 60 * 60
        weight,mean,m2=self.minute_moments.get(bucket,(0.,0.,0.))
        total=weight+size;d=price-mean;next_mean=mean+d*size/total
        self.minute_moments[bucket]=(total,next_mean,m2+size*d*(price-next_mean))
        b = self.bars.setdefault(bucket, dict(time=bucket, open=price, high=price,
            low=price, close=price, volume=0., delta=0., unknown=0.,
            first=ts, last=ts))
        if ts < b["first"]:
            b["open"], b["first"] = price, ts
        if ts >= b["last"]:
            b["close"], b["last"] = price, ts
        b["high"], b["low"] = max(b["high"], price), min(b["low"], price)
        b["volume"] += size
        b["delta"] += size if side == "buy" else -size if side == "sell" else 0
        b["unknown"] += size if side == "unknown" else 0
        cents = int(price * 100 + 0.5)
        price_bin = cents // self.bin_cents * self.bin_cents
        self.bins[price_bin][side] += size
        rows = self.footprint.setdefault(bucket, {})
        row = rows.setdefault(price_bin, dict(buy=0., sell=0., unknown=0.))
        row[side] += size
        if size >= self.big_size:
            self.bubbles.append(dict(time=ts, price=price, size=size, side=side))
        observer = getattr(self, '_v2_observer', None)
        if observer is not None:
            observer.changed(self, bucket)

    def snapshot(self, minutes=5):
        cache = _v2_snapshot_cache.get()
        if cache is not None and cache.flow is self:
            return cache.snapshot(self, minutes)
        return self.full_snapshot(minutes)

    def full_snapshot(self, minutes=5):
        bars = aggregate_bars(self.bars, self.footprint, minutes)
        rows = [dict(price=k/100, volume=sum(v.values()), delta=v["buy"]-v["sell"], **v)
                for k,v in sorted(self.bins.items())]
        return dict(day=self.day, first_ts=self.first_ts, last_ts=self.last_ts,
                    trades=self.trades, volumes=self.volumes,
                    bars=list(bars.values()), profile=rows, levels=value_area(rows),
                    bubbles=list(self.bubbles), gaps=self.gaps, bin_cents=self.bin_cents)


class FlowSnapshotCache:
    """Optional single-flow live aggregation cache for V2 only.

    V1's full_snapshot and history/recovery merges remain authoritative.
    Flow.add is the sole live-bar writer; same-day late trades dirty their exact
    bucket. Rebuild dirty buckets in original chronological summation order.
    Copies protect cached results from mutable downstream tick/history merges.
    """
    def __init__(self, max_frames=3, max_cells=90000):
        self.max_frames = max_frames
        self.max_cells = max_cells
        self.flow = None
        self.day = None
        self.frames = OrderedDict()
        self.profile = None
        self.profile_levels = None
        self.trade_revision = None
        self.rebuilt_buckets = 0
        self.reused_buckets = 0
        self.profile_builds = 0
        self.fallbacks = 0
        self.profile_memo = OrderedDict()
        self.memo_weight = 0
        self.memo_hits = self.memo_misses = self.memo_bypasses = 0

    def clear(self):
        if self.flow is not None and getattr(self.flow, '_v2_observer', None) is self:
            del self.flow._v2_observer
        self.flow = None
        self.day = None
        self.frames.clear()
        self.profile_memo.clear()
        self.memo_weight = 0
        self.profile = self.profile_levels = self.trade_revision = None

    @contextmanager
    def activate(self, flow):
        if self.flow is not flow:
            self.clear()
            self.flow, self.day = flow, flow.day
            flow._v2_observer = self
        token = _v2_snapshot_cache.set(self)
        try:
            yield
        finally:
            _v2_snapshot_cache.reset(token)

    def changed(self, flow, minute):
        if flow is not self.flow:
            return
        if self.day != flow.day:
            self.day = flow.day
            self.frames.clear()
            self.profile_memo.clear()
            self.memo_weight = 0
        for minutes, frame in self.frames.items():
            frame['dirty'].add(minute//(minutes*60)*(minutes*60))
        self.profile = self.profile_levels = self.trade_revision = None

    def snapshot(self, flow, minutes):
        if self.day != flow.day:
            self.frames.clear()
            self.profile = self.profile_levels = self.trade_revision = None
            self.day = flow.day
        # Conservative count bound: each aggregated cell can correspond to at
        # most one input footprint cell, for each of at most three frames.
        raw_cells = len(flow.bars)+sum(len(rows) for rows in flow.footprint.values())
        if minutes not in (1,5,15,60,240) or raw_cells*self.max_frames > self.max_cells:
            self.frames.clear()
            self.profile = self.profile_levels = self.trade_revision = None
            self.fallbacks += 1
            return flow.full_snapshot(minutes)
        groups = {}
        width = minutes*60
        for t, bar in sorted(flow.bars.items()):
            groups.setdefault(t//width*width, {})[t] = bar
        frame = self.frames.get(minutes)
        if frame is None:
            frame = {'bars': {}, 'dirty': set(groups)}
            self.frames[minutes] = frame
        self.frames.move_to_end(minutes)
        while len(self.frames) > self.max_frames:
            self.frames.popitem(last=False)
        cached, dirty = frame['bars'], frame['dirty']
        for key in list(cached):
            if key not in groups:
                del cached[key]
        for key, parts in groups.items():
            if key not in cached or key in dirty:
                cached[key] = aggregate_bars(parts, flow.footprint, minutes)[key]
                self.rebuilt_buckets += 1
            else:
                self.reused_buckets += 1
        dirty.clear()
        if self.profile is None or self.trade_revision != flow.trades:
            self.profile = [dict(price=k/100, volume=sum(v.values()), delta=v['buy']-v['sell'], **v)
                            for k,v in sorted(flow.bins.items())]
            self.profile_levels = value_area(self.profile)
            self.trade_revision = flow.trades
            self.profile_builds += 1
        bars = [dict(cached[key], footprint=[dict(r) for r in cached[key]['footprint']]) for key in groups]
        return dict(day=flow.day, first_ts=flow.first_ts, last_ts=flow.last_ts,
                    trades=flow.trades, volumes=dict(flow.volumes),
                    bars=bars, profile=[dict(r) for r in self.profile],
                    levels=dict(self.profile_levels) if self.profile_levels is not None else None,
                    bubbles=[dict(b) for b in flow.bubbles], gaps=flow.gaps, bin_cents=flow.bin_cents)

    def memo_profile(self, key, weight, compute):
        """Exact immutable input keys; bounded entries and retained row count."""
        if weight > 12000:
            self.memo_bypasses += 1
            return compute()
        if key in self.profile_memo:
            self.memo_hits += 1
            self.profile_memo.move_to_end(key)
            return deepcopy(self.profile_memo[key][1])
        self.memo_misses += 1
        result = compute()
        while self.profile_memo and (len(self.profile_memo) >= 6 or self.memo_weight + weight > 24000):
            _, (old_weight, _) = self.profile_memo.popitem(last=False)
            self.memo_weight -= old_weight
        self.profile_memo[key] = (weight, deepcopy(result))
        self.memo_weight += weight
        return result

    def metrics(self):
        return dict(frames=len(self.frames), rebuilt_buckets=self.rebuilt_buckets,
                    reused_buckets=self.reused_buckets, profile_builds=self.profile_builds,
                    fallbacks=self.fallbacks, profile_memo_entries=len(self.profile_memo),
                    profile_memo_rows=self.memo_weight, profile_memo_hits=self.memo_hits,
                    profile_memo_misses=self.memo_misses, profile_memo_bypasses=self.memo_bypasses)
