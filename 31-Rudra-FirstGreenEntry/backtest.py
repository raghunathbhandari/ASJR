#!/usr/bin/env python3
"""Rudra-FirstGreenEntry: read-only IBKR CSV replay of the first-green-5m setup.

Run from anywhere:
    python Rudra-FirstGreenEntry/backtest.py --ticker COHR \
        --start 2026-11-02 --end 2026-11-27

NO broker API, order routing, bot restart, or writes to the research data.
Models two possible OHLC within-bar paths. A path envelope is not a tick replay.
"""
from __future__ import annotations

import argparse
import csv
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

NY = ZoneInfo("America/New_York")
UTC = ZoneInfo("UTC")
ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "three_candle" / "data" / "ibkr_bridge"


@dataclass(frozen=True)
class Bar:
    at: datetime
    o: float
    h: float
    l: float
    c: float


@dataclass(frozen=True)
class State:
    armed: bool = False
    peak: float = 0.0


@dataclass(frozen=True)
class Exit:
    price: float
    reason: str
    at: datetime


def load_bars(ticker: str, frame: str, start: date, end: date) -> dict[date, list[Bar]]:
    """Merge job exports by exact UTC candle timestamp, last file wins."""
    candles: dict[datetime, Bar] = {}
    pattern = f"{ticker}_*_{frame}_UTC.csv"
    files = sorted(DATA.glob(f"research-*/{pattern}"))
    if not files:
        raise FileNotFoundError(f"No IBKR {frame} files found in {DATA}")
    for file in files:
        with file.open(newline="", encoding="utf-8") as fh:
            for row in csv.DictReader(fh):
                stamp = datetime.fromisoformat(row["Datetime_UTC"].replace("Z", "+00:00"))
                ny = stamp.astimezone(NY)
                if not start <= ny.date() <= end:
                    continue
                if not time(9, 30) <= ny.time().replace(tzinfo=None) < time(16):
                    continue
                candles[stamp] = Bar(
                    stamp, float(row["Open"]), float(row["High"]),
                    float(row["Low"]), float(row["Close"])
                )
    days: dict[date, list[Bar]] = {}
    for bar in sorted(candles.values(), key=lambda x: x.at):
        day = bar.at.astimezone(NY).date()
        days.setdefault(day, []).append(bar)
    return days


def close_at(day: date, overrides: dict[date, time]) -> time:
    return overrides.get(day, time(16))


def select_rth(bars: list[Bar], end: time) -> list[Bar]:
    return [
        b for b in bars
        if time(9, 30) <= b.at.astimezone(NY).time().replace(tzinfo=None) < end
    ]


def full_minute_coverage(
    minute: list[Bar], end: time
) -> bool:
    """Only upgrade 5m replay when *all* post-entry minute bars are present."""
    post = [
        b for b in minute
        if time(9, 35) <= b.at.astimezone(NY).time().replace(tzinfo=None) < end
    ]
    required = (end.hour * 60 + end.minute) - (9 * 60 + 35)
    if len(post) != required:
        return False
    first = post[0].at.astimezone(NY).time().replace(tzinfo=None) if post else None
    last = post[-1].at.astimezone(NY).time().replace(tzinfo=None) if post else None
    expected_last = (datetime.combine(date(2000, 1, 1), end) - timedelta(minutes=1)).time()
    return first == time(9, 35) and last == expected_last


def apply_bar(
    bar: Bar, current: State, entry: float, kind: str,
    target_pct: float = 2.0, initial_sl_pct: float = 1.0,
    trail_pct: float = 0.2
) -> list[State | Exit]:
    """Branch on O-H-L-C and O-L-H-C; assume continuous moves between vertices.

    Stops at opening gaps fill at the open rather than at an unreachable stop level.
    """
    outputs: list[State | Exit] = []
    for points in ((bar.o, bar.h, bar.l, bar.c), (bar.o, bar.l, bar.h, bar.c)):
        armed, peak = current.armed, current.peak
        initial_stop = entry * (1 - initial_sl_pct / 100) if kind != "no_sl" else None
        activation = entry * (1 + target_pct / 100) if kind == "trail" else None
        fixed_target = entry * (1 + target_pct / 100) if kind != "trail" else None

        def stop_level() -> float | None:
            return peak * (1 - trail_pct / 100) if armed else initial_stop

        opened = points[0]
        stop_now = stop_level()
        if stop_now is not None and opened <= stop_now:
            outputs.append(Exit(opened, "SL_gap_or_open", bar.at))
            continue
        if fixed_target is not None and opened >= fixed_target:
            outputs.append(Exit(fixed_target, "TP", bar.at))
            continue
        if activation is not None and opened >= activation:
            armed = True
            peak = max(peak, opened)

        last = opened
        result = None
        for price in points[1:]:
            if price > last:  # moving up
                if fixed_target is not None and price >= fixed_target:
                    result = Exit(fixed_target, "TP", bar.at)
                    break
                if activation is not None and price >= activation:
                    armed = True
                    peak = max(peak, price)
                elif armed:
                    peak = max(peak, price)
            elif price < last:  # moving down
                stop_now = stop_level()
                if stop_now is not None and price <= stop_now <= last:
                    result = Exit(stop_now, "TRAIL" if armed else "SL", bar.at)
                    break
            last = price
        outputs.append(result if result is not None else State(armed, peak))
    return outputs


def simulate(
    bars: list[Bar], entry: float, kind: str,
    target_pct: float = 2.0, initial_sl_pct: float = 1.0,
    trail_pct: float = 0.2
) -> list[Exit]:
    live: list[State] = [State()]
    finished: list[Exit] = []
    for bar in bars:
        next_live: dict[State, State] = {}
        for state in live:
            branches = apply_bar(bar, state, entry, kind, target_pct, initial_sl_pct, trail_pct)
            for branch in branches:
                if isinstance(branch, Exit):
                    finished.append(branch)
                else:
                    next_live[branch] = branch
        live = list(next_live)
        if not live:
            break
    if live:
        final = bars[-1]
        finished.extend(Exit(final.c, "EOD", final.at) for _ in live)
    return finished


def parse_early_closes(values: list[str]) -> dict[date, time]:
    out: dict[date, time] = {date(2026, 11, 27): time(13)}
    for item in values:
        d, clock = item.split("=", 1)
        out[date.fromisoformat(d)] = time.fromisoformat(clock)
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ticker", default="COHR")
    parser.add_argument("--start", default="2026-11-02")
    parser.add_argument("--end", default="2026-11-27")
    parser.add_argument(
        "--early-close", action="append", default=[], metavar="YYYY-MM-DD=HH:MM",
        help="Override close time in New York, e.g. 2026-11-27=13:00"
    )
    parser.add_argument("--ledger", metavar="FILE.csv", help="Optional per-day results CSV")
    args = parser.parse_args()
    start, end = date.fromisoformat(args.start), date.fromisoformat(args.end)
    if end < start:
        parser.error("--end must not precede --start")
    early_closes = parse_early_closes(args.early_close)
    daily_5m = load_bars(args.ticker.upper(), "5min", start, end)
    try:
        daily_1m = load_bars(args.ticker.upper(), "1min", start, end)
    except FileNotFoundError:
        daily_1m = {}

    variants = [
        ("Green 5m, TP +1%, no SL", "no_sl", 1),
        ("Green 5m, TP +2%, no SL", "no_sl", 2),
        ("Green 5m, TP +1%, SL -1%", "fixed", 1),
        ("Green 5m, TP +2%, SL -1%", "fixed", 2),
        ("Green 5m, +2% activation, 0.2% trail, SL -1%", "trail", 2),
    ]
    ledger: list[dict] = []
    rows: dict[str, list[tuple[float, float]]] = {name: [] for name, _, _ in variants}
    eligible = 0
    skipped = 0

    for day in sorted(daily_5m):
        end_clock = close_at(day, early_closes)
        five = select_rth(daily_5m[day], end_clock)
        if not five or five[0].at.astimezone(NY).time().replace(tzinfo=None) != time(9, 30):
            print(f"WARNING {day}: missing 09:30 5-minute bar; skipped")
            continue
        signal = five[0]
        if not signal.c > signal.o:
            skipped += 1
            continue
        eligible += 1
        entry = signal.c
        minute = select_rth(daily_1m.get(day, []), end_clock)
        use_1m = full_minute_coverage(minute, end_clock)
        after = (
            [b for b in minute if b.at.astimezone(NY).time().replace(tzinfo=None) >= time(9, 35)]
            if use_1m else
            [b for b in five if b.at.astimezone(NY).time().replace(tzinfo=None) >= time(9, 35)]
        )
        if not after:
            print(f"WARNING {day}: no post-entry bars; skipped")
            eligible -= 1
            continue
        for name, kind, target in variants:
            fills = simulate(after, entry, kind, target)
            returns = [(f.price / entry - 1) * 100 for f in fills]
            lo, hi = min(returns), max(returns)
            rows[name].append((lo, hi))
            ledger.append({
                "date_ET": day.isoformat(),
                "ticker": args.ticker.upper(),
                "signal_green": True,
                "entry_0935_reference": round(entry, 4),
                "replay_resolution": "1min" if use_1m else "5min",
                "entry_type": name,
                "worst_exit_pct": round(lo, 6),
                "best_exit_pct": round(hi, 6),
                "ambiguous_intrabar": round(lo, 6) != round(hi, 6),
            })

    print(f"{args.ticker.upper()} | {start} to {end} | green qualifying={eligible} | skipped={skipped}")
    print("| Entry type | Total possible trades | Win rate | Gain/Loss |")
    print("|---|---:|---:|---:|")
    for name, _, _ in variants:
        trades = rows[name]
        count = len(trades)
        if not count:
            print(f"| {name} | 0 | n/a | n/a |")
            continue
        conservative_wins = sum(1 for lo, _ in trades if lo > 1e-9)
        optimistic_wins = sum(1 for _, hi in trades if hi > 1e-9)
        low_sum = sum(lo for lo, _ in trades)
        high_sum = sum(hi for _, hi in trades)
        rate = f"{conservative_wins/count:.1%}"
        if optimistic_wins != conservative_wins:
            rate += f" to {optimistic_wins/count:.1%}"
        total = f"{low_sum:+.2f}%"
        if abs(high_sum - low_sum) >= 0.005:
            total += f" to {high_sum:+.2f}%"
        print(f"| {name} | {count} | {rate} | {total} |")

    if args.ledger:
        output = Path(args.ledger)
        output.parent.mkdir(parents=True, exist_ok=True)
        with output.open("w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=list(ledger[0]) if ledger else [
                "date_ET", "ticker", "signal_green", "entry_0935_reference",
                "replay_resolution", "entry_type", "worst_exit_pct", "best_exit_pct",
                "ambiguous_intrabar"
            ])
            writer.writeheader()
            writer.writerows(ledger)
        print(f"Ledger: {output}")

    print("Research only: signal-close reference entry, no fees/slippage,")
    print("and two possible continuous intrabar OHLC paths, not tick replay.")


if __name__ == "__main__":
    main()
