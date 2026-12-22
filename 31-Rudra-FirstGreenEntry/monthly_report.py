#!/usr/bin/env python3
"""Monthly results for frozen Rudra-FirstGreenEntry V1 (read-only).

US regular session; first 09:30–09:35 ET green 5-minute candle,
enter at reference close, initial SL -1%, after +2% activate 0.2% trailing.
No broker orders or automatic data collection.

From the repository root:
    python Rudra-FirstGreenEntry/monthly_report.py
    python Rudra-FirstGreenEntry/monthly_report.py --as-of 2026-11-30

Prints user-requested 4-column results (monthly entry types, trades,
win rate, gain/loss). Reports missing data explicitly instead of using
a shorter interval as if it were a complete month.
"""
from __future__ import annotations

import argparse
from datetime import date, datetime, time, timedelta
from calendar import monthrange

from backtest import load_bars, select_rth, full_minute_coverage, simulate

ENTRY_LABEL = "Green 5m, +2% activation, 0.2% trail, SL -1%"
EARLY_CLOSES = {
    date(2025, 12, 24): time(13, 0),
    date(2026, 11, 27): time(13, 0),
}


def months_inclusive(first: str, last: str):
    sy, sm = map(int, first.split("-"))
    ey, em = map(int, last.split("-"))
    while (sy, sm) <= (ey, em):
        yield f"{sy:04d}-{sm:02d}"
        sm += 1
        if sm == 13:
            sy, sm = sy + 1, 1


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--ticker", default="COHR")
    ap.add_argument("--from-month", default="2025-12")
    ap.add_argument("--to-month", default="2026-11")
    ap.add_argument(
        "--as-of", default="2026-11-27",
        help="Last day with completed verified regular-session bars; default 2026-11-27"
    )
    args = ap.parse_args()
    cutoff = date.fromisoformat(args.as_of)
    ticker = args.ticker.upper()
    first_day = date.fromisoformat(args.from_month + "-01")
    ey, em = map(int, args.to_month.split("-"))
    last_day = min(date(ey, em, monthrange(ey, em)[1]), cutoff)
    if last_day < first_day:
        ap.error("No months before --as-of cutoff")
    daily5 = load_bars(ticker, "5min", first_day, last_day)
    try:
        daily1 = load_bars(ticker, "1min", first_day, last_day)
    except FileNotFoundError:
        daily1 = {}

    print(f"Ticker {ticker}; data date cutoff {cutoff.isoformat()}; research only")
    print("| Entry type / Month | Total possible trades | Win rate | Gain/Loss |")
    print("|---|---:|---:|---:|")
    for month in months_inclusive(args.from_month, args.to_month):
        year, mo = map(int, month.split("-"))
        month_start = date(year, mo, 1)
        month_end = min(date(year, mo, monthrange(year, mo)[1]), cutoff)
        if month_start > cutoff:
            break
        samples = []
        checked = 0
        incomplete_dates = []
        for day in sorted(daily5):
            if not month_start <= day <= month_end:
                continue
            clock = EARLY_CLOSES.get(day, time(16))
            five = select_rth(daily5[day], clock)
            # A partial day isn't an entire valid session. Don't silently include it.
            expected = (clock.hour * 60 + clock.minute - (9 * 60 + 30)) // 5
            if (len(five) != expected
                or five[0].at.astimezone(__import__("zoneinfo").ZoneInfo("America/New_York")).strftime("%H:%M") != "09:30"):
                incomplete_dates.append(day.isoformat())
                continue
            checked += 1
            candle = five[0]
            if candle.c <= candle.o:
                continue
            minute = select_rth(daily1.get(day, []), clock)
            if full_minute_coverage(minute, clock):
                source = [
                    b for b in minute
                    if b.at.astimezone(__import__("zoneinfo").ZoneInfo("America/New_York")).strftime("%H:%M") >= "09:35"
                ]
            else:
                source = five[1:]
            exits = simulate(source, candle.c, "trail", 2, 1, .2)
            pct = [(p.price / candle.c - 1) * 100 for p in exits]
            samples.append((min(pct), max(pct)))
        label = f"{month}: {ENTRY_LABEL}"
        if not checked:
            print(f"| {label} | — | — | Data missing |")
            continue
        count = len(samples)
        lo_wins = sum(a > 1e-8 for a, _ in samples)
        hi_wins = sum(b > 1e-8 for _, b in samples)
        wr = (f"{lo_wins/count:.1%}" if count else "n/a")
        if count and hi_wins != lo_wins:
            wr += f"–{hi_wins/count:.1%}"
        low = sum(a for a, b in samples)
        high = sum(b for a, b in samples)
        p_and_l = f"{low:+.2f}%"
        if abs(high-low) >= 0.005:
            p_and_l += f" to {high:+.2f}%"
        notes = []
        if month_end != date(year, mo, monthrange(year, mo)[1]):
            notes.append("partial month")
        if checked < 15:
            notes.append("limited RTH coverage")
        if incomplete_dates:
            notes.append(f"{len(incomplete_dates)} incomplete sessions skipped")
        if notes:
            p_and_l += " (" + ", ".join(notes) + ")"
        print(f"| {label} | {count} | {wr} | {p_and_l} |")
        print(f"<!-- {month}: {checked} complete 5m sessions; {len(incomplete_dates)} incomplete -->")

    print("\nNotes: Gross, un-compounded price-return sums, not account P&L.")
    print("OHLC intrabar path envelope; finer tick data and realistic fills are needed.")
    print("Month coverage must be independently checked against the US exchange calendar.")


if __name__ == "__main__":
    main()
