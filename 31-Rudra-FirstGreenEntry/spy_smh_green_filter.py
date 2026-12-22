#!/usr/bin/env python3
"""Read-only COHR first green 5m + SPY green 5m + SMH green 5m backtest.

No Gann levels. No orders, data downloads, bot restarts or live bot edits.

All three signals use the FIRST COMPLETED 09:30-09:35 ET RTH candle,
not the future daily closing price. SMH = VanEck Semiconductor ETF.

Original COHR exit unchanged: -1% initial stop, at +2% arm a
0.2% trailing stop from high watermark; close before RTH end.
Both continuous intrabar OHLC paths estimated with existing V1 engine.

Launch from repo root:
  python Rudra-FirstGreenEntry/spy_smh_green_filter.py
"""
from __future__ import annotations

import csv
from collections import defaultdict
from datetime import date, datetime, time, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from backtest import load_bars, full_minute_coverage, simulate, Bar

ROOT = Path(__file__).resolve().parents[1]
SPY_LEGACY = ROOT / "Backtesting/BacktestData/IBKR/MarketData/5m/SPY_5m.csv"
START, END = date(2025, 12, 1), date(2026, 11, 27)
ET = ZoneInfo("America/New_York")
EARLY_CLOSES = {date(2025, 12, 24), date(2026, 11, 27)}


def date_et(bar: Bar) -> date:
    return bar.at.astimezone(ET).date()


def time_et(bar: Bar) -> time:
    return bar.at.astimezone(ET).time().replace(tzinfo=None)


def legacy_spy_bars() -> list[Bar]:
    if not SPY_LEGACY.is_file():
        return []
    out = []
    with SPY_LEGACY.open(newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            dt = datetime.fromisoformat(row["Datetime"].replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            dt = dt.astimezone(timezone.utc)
            et_day = dt.astimezone(ET).date()
            if START <= et_day <= END:
                out.append(Bar(dt, float(row["Open"]), float(row["High"]),
                               float(row["Low"]), float(row["Close"])))
    return out


def bridge_or_empty(symbol: str, frame: str) -> dict[date, list[Bar]]:
    try:
        return load_bars(symbol, frame, START, END)
    except FileNotFoundError:
        return {}


def merge_days(primary: dict[date, list[Bar]], extra: list[Bar]) -> dict[date, list[Bar]]:
    by_ts = {bar.at: bar for bars in primary.values() for bar in bars}
    for bar in extra:
        by_ts.setdefault(bar.at, bar)
    merged = defaultdict(list)
    for bar in by_ts.values():
        merged[date_et(bar)].append(bar)
    for bars in merged.values():
        bars.sort(key=lambda x: x.at)
    return merged


def first_opening_bar(bars: list[Bar]) -> Bar | None:
    return next((bar for bar in bars if time_et(bar) == time(9, 30)), None)


def sum_stats(data: list[tuple[float, float]]) -> tuple[int, int, str, str]:
    n = len(data)
    w = sum(lo > 1e-8 for lo, hi in data)
    wr = f"{w/n:.1%}" if n else "n/a"
    total = f"{sum(lo for lo, _ in data):+.2f}% to {sum(hi for _, hi in data):+.2f}%"
    return n, w, wr, total


def main() -> None:
    cohr_5m = bridge_or_empty("COHR", "5min")
    cohr_1m = bridge_or_empty("COHR", "1min")
    spy = merge_days(bridge_or_empty("SPY", "5min"), legacy_spy_bars())
    smh = bridge_or_empty("SMH", "5min")
    results = defaultdict(list)
    rows = defaultdict(lambda: defaultdict(list))
    missing_spy, missing_smh, bad_cohr, eligible = [], [], [], 0

    for day, candles in sorted(cohr_5m.items()):
        end = time(13) if day in EARLY_CLOSES else time(16)
        five = sorted((b for b in candles if time(9, 30) <= time_et(b) < end),
                      key=lambda x: x.at)
        expected = 42 if day in EARLY_CLOSES else 78
        if len(five) != expected or time_et(five[0]) != time(9, 30):
            bad_cohr.append(day.isoformat())
            continue
        first = five[0]
        if not first.c > first.o:
            continue
        eligible += 1
        spy_first = first_opening_bar(spy.get(day, []))
        smh_first = first_opening_bar(smh.get(day, []))
        if spy_first is None:
            missing_spy.append(day.isoformat())
        if smh_first is None:
            missing_smh.append(day.isoformat())

        minute = sorted((b for b in cohr_1m.get(day, []) if
                         time(9, 30) <= time_et(b) < end), key=lambda x: x.at)
        if full_minute_coverage(minute, end):
            after = [b for b in minute if time_et(b) >= time(9, 35)]
        else:
            after = five[1:]
        if not after:
            continue
        ex = simulate(after, first.c, "trail", 2, 1, 0.2)
        pcts = [(e.price / first.c - 1) * 100 for e in ex]
        outcome = (min(pcts), max(pcts))
        month = day.strftime("%Y-%m")
        results["V1_COHR_green"].append(outcome)
        rows[month]["V1_COHR_green"].append(outcome)

        if spy_first is None or smh_first is None:
            continue
        results["matched_COHR_green"].append(outcome)
        rows[month]["matched_COHR_green"].append(outcome)
        spy_ok = spy_first.c > spy_first.o
        smh_ok = smh_first.c > smh_first.o
        if spy_ok:
            results["COHR_and_SPY"].append(outcome)
            rows[month]["COHR_and_SPY"].append(outcome)
        if smh_ok:
            results["COHR_and_SMH"].append(outcome)
            rows[month]["COHR_and_SMH"].append(outcome)
        if spy_ok and smh_ok:
            results["ALL_THREE"].append(outcome)
            rows[month]["ALL_THREE"].append(outcome)

    print(f"COHR+SPY+SMH: 09:30–09:35 ET first candle, {START} through {END}")
    print(f"Eligible COHR green days: {eligible}")
    print(f"Missing SPY 5m open: {len(missing_spy)} {missing_spy}")
    print(f"Missing SMH 5m open: {len(missing_smh)} {missing_smh}")
    print(f"Incomplete COHR days skipped: {len(bad_cohr)} {bad_cohr}")
    print("Results below are matching-data historical simulations, not live signals.")
    print("| Entry filter | Trades | Wins | Win rate | Gross price return (sum) |")
    print("|---|---:|---:|---:|---:|")
    for key in ["V1_COHR_green", "matched_COHR_green", "COHR_and_SPY",
                "COHR_and_SMH", "ALL_THREE"]:
        n, w, wr, total = sum_stats(results[key])
        print(f"| {key} | {n} | {w} | {wr} | {total} |")
    print()
    print("| Month | COHR-only green | Matched COHR green | ALL_THREE trades | "
          "ALL_THREE wins | ALL_THREE win rate | ALL_THREE P/L |")
    print("|---|---:|---:|---:|---:|---:|---:|")
    for month, groups in sorted(rows.items()):
        n, _, _, _ = sum_stats(groups["V1_COHR_green"])
        matched_n, _, _, _ = sum_stats(groups["matched_COHR_green"])
        count, w, wr, pnl = sum_stats(groups["ALL_THREE"])
        status = pnl if n == matched_n else "PARTIAL COVERAGE: " + pnl
        print(f"| {month} | {n} | {matched_n} | {count} | {w} | {wr} | {status} |")
    print("Not a forecast: no slippage, costs or fill delays. Different within-bar")
    print("OHLC ordering can change stop vs trail execution. 1% price move is not")
    print("necessarily 1% account profit. Never assume missing SMH means red.")


if __name__ == "__main__":
    main()
