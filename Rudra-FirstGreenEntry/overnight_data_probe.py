#!/usr/bin/env python3
"""READ-ONLY IBKR Overnight historical 5-minute bar availability probe.

This does not place orders, modify the live trading bot, or manufacture bars.
It checks one selected overnight session using a *directed* IBKR venue,
instead of the SMART market-data feed used by the existing range downloader.

Example, from the ASJR repository root on the VPS:
    python Rudra-FirstGreenEntry/overnight_data_probe.py --date 2026-11-25
    python Rudra-FirstGreenEntry/overnight_data_probe.py --date 2026-11-25 --venue IBEOS

NOTE: IBKR's overnight market venue exists, but the API may not provide
historical five-minute bars for it. An empty response is a failed probe,
not evidence of a full 24-hour price series.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from ib_insync import IB, Stock

NY = ZoneInfo("America/New_York")
UTC = timezone.utc

def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--date", default="2026-11-25", help="NYSE session date whose early-morning overnight bars to query")
    p.add_argument("--ticker", default="COHR")
    p.add_argument("--venue", choices=("OVERNIGHT", "IBEOS"), default="OVERNIGHT")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=4002)
    p.add_argument("--client-id", type=int, default=79489)
    p.add_argument("--csv", help="Optional standalone CSV destination; only written if historical bars returned")
    args = p.parse_args()
    day = date.fromisoformat(args.date)
    start_ny = datetime.combine(day-timedelta(days=1), time(20), NY)
    end_ny = datetime.combine(day, time(4), NY)
    ib = IB()
    print(f"OVERNIGHT PROBE | {args.ticker} | {args.venue} | {start_ny.isoformat()} to {end_ny.isoformat()}", flush=True)
    try:
        ib.connect(args.host, args.port, clientId=args.client_id, readonly=True, timeout=12)
        contract = Stock(args.ticker, args.venue, "USD")
        qualified = ib.qualifyContracts(contract)
        if not qualified:
            print(json.dumps({"status": "NO_CONTRACT", "venue": args.venue, "bars": 0}))
            return 2
        try:
            bars = ib.reqHistoricalData(
                contract,
                endDateTime=end_ny.astimezone(UTC).strftime("%Y%m%d %H:%M:%S UTC"),
                durationStr="8 H", barSizeSetting="5 mins",
                whatToShow="TRADES", useRTH=False, formatDate=2,
                keepUpToDate=False, timeout=50,
            )
        except Exception as exc:
            print(json.dumps({"status": "REQUEST_FAILED", "error_type": type(exc).__name__}))
            return 3
        results = []
        for b in bars:
            ts = b.date
            if isinstance(ts, datetime):
                if ts.tzinfo is None:
                    ts = ts.replace(tzinfo=UTC)
                stamp = ts.astimezone(UTC)
                if start_ny.astimezone(UTC) <= stamp < end_ny.astimezone(UTC):
                    results.append({
                        "Datetime_UTC": stamp.isoformat(),
                        "Open": b.open, "High": b.high,
                        "Low": b.low, "Close": b.close, "Volume": b.volume,
                    })
        results.sort(key=lambda r: r["Datetime_UTC"])
        print(json.dumps({
            "status": "BARS_RETURNED" if results else "NO_OVERNIGHT_HISTORY",
            "ticker": args.ticker, "venue": args.venue,
            "bar_size": "5min",
            "count": len(results), "expected_slots": 94,
            "first_utc": results[0]["Datetime_UTC"] if results else None,
            "last_utc": results[-1]["Datetime_UTC"] if results else None,
            "note": "No trades or limited permissions can cause empty intervals; do not synthesize bars.",
        }))
        if args.csv and results:
            dest = Path(args.csv).resolve()
            dest.parent.mkdir(parents=True, exist_ok=True)
            if dest.exists():
                raise FileExistsError(f"Refusing to overwrite existing file: {dest}")
            with dest.open("w", newline="", encoding="utf-8") as fp:
                writer = csv.DictWriter(fp, fieldnames=list(results[0]))
                writer.writeheader()
                writer.writerows(results)
            print(f"PROBE | saved {len(results)} bars to {dest}")
        return 0 if results else 4
    except Exception as exc:
        print(json.dumps({"status": "FAILED", "error_type": type(exc).__name__}))
        return 5
    finally:
        if ib.isConnected():
            ib.disconnect()

if __name__ == "__main__":
    raise SystemExit(main())
