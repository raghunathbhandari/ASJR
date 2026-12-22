#!/usr/bin/env python3
"""Read-only first-green COHR + SPY green + ASJR Gann Dynamic H 5m replay.

Reference: Gann Ideas/ASJR_Gann_Ideas_V15.pine
  f_lastSwingHigh(3) = last confirmed ta.pivothigh(high,3,3)[1]
  Square of 9 = (sqrt(anchor) +/- k * 45 / 180)^2
  H-line touch = opening 5m low <= a rounded S9 level <= opening 5m high.

No TradingView hindsight: at 09:35 we use the last prior-bar confirmed
5m swing high. The default bar history is regular trading hours only.
For sensitivity testing we also calculate an extended-hours 04:00–20:00 anchor.

Entry = first 09:30–09:35 ET COHR candle close, if both COHR and SPY
close above their respective opening price. Initial stop -1%; at +2%
activate 0.2% trailing stop, close any remaining position at RTH close.

The result is a historical OHLC path estimate, NOT executable signal,
and the script makes NO broker requests, trades or modifications.
"""
from __future__ import annotations

import csv
import math
from collections import defaultdict
from datetime import date, datetime, time, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from backtest import Bar, simulate

ROOT = Path(__file__).resolve().parents[1]
BRIDGE = ROOT / "three_candle" / "data" / "ibkr_bridge"
SPY_EXISTING = ROOT / "Backtesting" / "BacktestData" / "IBKR" / "MarketData" / "5m" / "SPY_5m.csv"
NY = ZoneInfo("America/New_York")
FIRST = date(2025, 12, 1)
LAST = date(2026, 11, 27)
EARLY = {date(2025, 12, 24), date(2026, 11, 27)}
PIVOT = 3
MAX_GANN_INTERVALS = 80
ROOT_STEP = 45 / 180   # Gann V15 Auto density on 5-minute charts

COHR_FILES = [
    BRIDGE / ("research-" + str(1796026023000 + index))
    / f"COHR_{d1}_{d2}_5min_UTC.csv"
    for index in range(11)
    for d1, d2 in [(
        f"{2025 if index == 0 else 2026}-{12 if index == 0 else index:02d}-01",
        f"{2025 if index == 0 else 2026}-{12 if index == 0 else index:02d}-"
        f"{(date(2026 if index == 0 else 2027, 1 if index == 0 else index + 1, 1) - __import__('datetime').timedelta(days=1)).day:02d}"
    )]
] + [BRIDGE / "research-1795805412345" / "COHR_2026-11-01_2026-11-27_5min_UTC.csv"]

SPY_FILES = [
    SPY_EXISTING,
    BRIDGE / "research-1796031730000" / "SPY_2026-10-01_2026-10-31_5min_UTC.csv",
    BRIDGE / "research-1796031730001" / "SPY_2026-11-01_2026-11-27_5min_UTC.csv",
]


def load(files: list[Path]) -> tuple[list[Bar], list[str]]:
    records: dict[datetime, Bar] = {}
    missing = []
    for file in files:
        if not file.is_file():
            missing.append(str(file.relative_to(ROOT)))
            continue
        with file.open(newline="", encoding="utf-8") as handle:
            for row in csv.DictReader(handle):
                txt = row.get("Datetime_UTC") or row.get("Datetime")
                if not txt:
                    continue
                at = datetime.fromisoformat(txt.replace("Z", "+00:00"))
                if at.tzinfo is None:
                    at = at.replace(tzinfo=timezone.utc)
                at = at.astimezone(timezone.utc)
                d = at.astimezone(NY).date()
                if FIRST <= d <= LAST:
                    records[at] = Bar(at, float(row["Open"]), float(row["High"]), float(row["Low"]), float(row["Close"]))
    return [records[k] for k in sorted(records)], missing


def local(bar: Bar) -> tuple[date, time]:
    et = bar.at.astimezone(NY)
    return et.date(), et.time().replace(tzinfo=None)


def rth_end(d: date) -> time:
    return time(13) if d in EARLY else time(16)


def in_rth(bar: Bar) -> bool:
    d, clock = local(bar)
    return time(9, 30) <= clock < rth_end(d)


def in_extended(bar: Bar) -> bool:
    _, clock = local(bar)
    return time(4) <= clock < time(20)


def previous_confirmed_high(bars: list[Bar]) -> dict[date, float]:
    """Pivot confirmed after three RIGHT bars, and known before target bar."""
    known = {}
    anchor = math.nan
    for i, bar in enumerate(bars):
        d, clock = local(bar)
        if clock == time(9, 30):
            known[d] = anchor
        if i >= 2 * PIVOT:
            candidate = bars[i - PIVOT]
            lh = [b.h for b in bars[i - 2 * PIVOT:i - PIVOT]]
            rh = [b.h for b in bars[i - PIVOT + 1:i + 1]]
            # Approximation to ta.pivothigh's handling of equal-high ties.
            if all(candidate.h >= h for h in lh + rh):
                anchor = candidate.h
    return known


def touches_dynamic_h(bar: Bar, anchor: float) -> bool:
    if not math.isfinite(anchor) or anchor <= 0:
        return False
    root = math.sqrt(anchor)
    min_k = math.floor((math.sqrt(bar.l) - root) / ROOT_STEP) - 1
    max_k = math.ceil((math.sqrt(bar.h) - root) / ROOT_STEP) + 1
    for k in range(min_k, max_k + 1):
        if abs(k) > MAX_GANN_INTERVALS or root + k * ROOT_STEP <= 0:
            continue
        raw = (root + k * ROOT_STEP) ** 2
        # TradingView round_to_mintick, positive share price with a 0.01 tick.
        level = math.floor(raw * 100 + 0.5) / 100
        if bar.l - 1e-8 <= level <= bar.h + 1e-8:
            return True
    return False


def summarise(trades: list[dict]) -> tuple[int, int, float, float, float]:
    n = len(trades)
    w = sum(t["lo"] > 1e-8 for t in trades)
    return n, w, (100 * w / n if n else 0), sum(t["lo"] for t in trades), sum(t["hi"] for t in trades)


def main() -> None:
    cohr, cmissing = load(COHR_FILES)
    spy, smissing = load(SPY_FILES)
    if cmissing:
        raise FileNotFoundError("COHR monthly export(s) missing: " + ", ".join(cmissing))
    print("Missing optional SPY files:", smissing if smissing else "none")
    spy_first = {local(b)[0]: b for b in spy if local(b)[1] == time(9, 30)}
    rth = [b for b in cohr if in_rth(b)]
    extended = [b for b in cohr if in_extended(b)]
    # The two anchor universes reproduce the 5m chart's session-setting sensitivity.
    prior_h = previous_confirmed_high(rth)
    prior_ext_h = previous_confirmed_high(extended)
    days: dict[date, list[Bar]] = defaultdict(list)
    for b in rth:
        days[local(b)[0]].append(b)

    groups: dict[str, list[dict]] = defaultdict(list)
    excluded = []
    matched_dates = []
    for d, candles in sorted(days.items()):
        expected = 42 if d in EARLY else 78
        candles.sort(key=lambda b: b.at)
        if (len(candles) != expected or local(candles[0])[1] != time(9, 30)):
            excluded.append((d.isoformat(), len(candles), expected))
            continue
        first = candles[0]
        if not first.c > first.o:
            continue
        outcomes = simulate(candles[1:], first.c, "trail", 2, 1, 0.2)
        row = {
            "date": d.isoformat(), "entry": first.c,
            "lo": min((z.price / first.c - 1) * 100 for z in outcomes),
            "hi": max((z.price / first.c - 1) * 100 for z in outcomes),
        }
        groups["baseline"].append(row)
        spy_bar = spy_first.get(d)
        if spy_bar is None:
            matched_dates.append(d.isoformat())
            continue
        groups["matched_spy"].append(row)
        sgreen = spy_bar.c > spy_bar.o
        gh = touches_dynamic_h(first, prior_h.get(d, math.nan))
        ext_h = touches_dynamic_h(first, prior_ext_h.get(d, math.nan))
        if sgreen:
            groups["spy_green"].append(row)
        if gh:
            groups["gann_rth"].append(row)
        if ext_h:
            groups["gann_extended"].append(row)
        if sgreen and gh:
            groups["three_filters_rth"].append(row)
        if sgreen and ext_h:
            groups["three_filters_extended"].append(row)

    print("Filter | Trades | Wins | Win rate | Total price return (range)")
    for name in ["baseline", "matched_spy", "spy_green", "gann_rth",
                 "gann_extended", "three_filters_rth", "three_filters_extended"]:
        n, w, rate, lo, hi = summarise(groups[name])
        print(f"{name} | {n} | {w} | {rate:.1f}% | {lo:+.2f}% to {hi:+.2f}%")
    print("Missing SPY first bars on green COHR days:", ", ".join(matched_dates) or "none")
    print("Incomplete COHR RTH days:", excluded)
    print("IMPORTANT: 5m OHLC envelope; possible stop sequence ambiguity,")
    print("data-revision and cross-platform Gann pivot tie differences; no costs.")
    print("Do not use the historical chart's final extended-left Gann line as if")
    print("that anchor had been known at a prior opening.")


if __name__ == "__main__":
    main()
