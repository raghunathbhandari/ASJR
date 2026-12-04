"""Trade-based aggregates. No trading or external dependencies."""
from dataclasses import dataclass, field
from datetime import datetime, timezone
from math import isfinite
from collections import defaultdict, deque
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
        self.first_ts = min(self.first_ts, ts)
        self.last_ts = max(self.last_ts, ts)
        self.trades += 1
        self.volumes[side] += size
        bucket = ts // 60 * 60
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

    def snapshot(self, minutes=5):
        bars = {}
        footprints = {}
        for _, b in sorted(self.bars.items()):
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
            for p, v in self.footprint.get(b["time"], {}).items():
                a = target.setdefault(p, dict(buy=0., sell=0., unknown=0.))
                for side in a:
                    a[side] += v[side]
        for key, bar in bars.items():
            bar["footprint"] = [dict(cents=p, **v) for p, v in sorted(footprints[key].items())]
        rows = [dict(price=k/100, volume=sum(v.values()), delta=v["buy"]-v["sell"], **v)
                for k,v in sorted(self.bins.items())]
        return dict(day=self.day, first_ts=self.first_ts, last_ts=self.last_ts,
                    trades=self.trades, volumes=self.volumes,
                    bars=list(bars.values()), profile=rows, levels=value_area(rows),
                    bubbles=list(self.bubbles), gaps=self.gaps, bin_cents=self.bin_cents)
