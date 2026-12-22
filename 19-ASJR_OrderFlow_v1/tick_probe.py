"""COHR read-only tick probe. Only operational status, no raw market data."""
import logging
import sys
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
from ib_insync import IB, Stock
from ib_insync.objects import TickByTickAllLast, TickByTickBidAsk

logging.disable(logging.CRITICAL)

def report(message):
    print(datetime.now(ZoneInfo("Europe/London")).isoformat(timespec="seconds"),
          "PROBE |", message, flush=True)

def main():
    root=Path('/root/trading/ASJR_OrderFlow_runtime/live')
    if any((root/n).exists() for n in ('enable_shared_import_v2','shared_import_pilot_approval.json','shared_import_port_hold','shared_live_writer_unclean','shared_import_coverage_hold.json')):
        report('REFUSED | shared importer ownership or hold')
        return 1
    ib = IB()
    seen = set()
    errors = set()
    requested = []
    contract = None

    def ticks(tickers):
        for ticker in tickers:
            if ticker.contract.symbol == "COHR":
                for tick in ticker.tickByTicks:
                    if isinstance(tick, TickByTickBidAsk):
                        seen.add("BidAsk")
                    elif isinstance(tick, TickByTickAllLast):
                        seen.add("Last")

    def error(req, code, msg, instrument):
        if code in (2104, 2106, 2107, 2108, 2158, 2172):
            return
        errors.add(code)
        reason = ("COMPETING_SESSION" if code == 10197 or "different IP address" in msg
                  else "DATA_PERMISSION" if code in (10089, 354, 10186) else "OTHER")
        report(f"IBKR_CODE={code} reason={reason}")

    ib.pendingTickersEvent += ticks
    ib.errorEvent += error
    report("START COHR paper port=4002 client=182")
    try:
        ib.connect("127.0.0.1", 4002, clientId=182, timeout=20, readonly=True)
        report("API_CONNECTED")
        contract, = ib.qualifyContracts(Stock("COHR", "SMART", "USD"))
        report("CONTRACT_QUALIFIED")
        ib.reqMarketDataType(1)
        for kind, seconds in (("BidAsk", 16), ("Last", 30)):
            ib.reqTickByTickData(contract, kind, 0, False)
            requested.append(kind)
            report(kind.upper() + "_REQUESTED")
            ib.sleep(seconds)
            if not ib.isConnected():
                break
        report(f"BIDASK_RECEIVED={'BidAsk' in seen} LAST_RECEIVED={'Last' in seen}")
        passed = seen == {"BidAsk", "Last"} and not errors and ib.isConnected()
        report("RESULT=" + ("PASS" if passed else "NOT_VERIFIED"))
        return 0 if passed else 1
    except Exception as exc:
        report("RESULT=ERROR " + type(exc).__name__)
        return 1
    finally:
        if ib.isConnected() and contract:
            for kind in requested:
                try:
                    ib.cancelTickByTickData(contract, kind)
                except Exception:
                    pass
        ib.disconnect()

if __name__ == "__main__":
    sys.exit(main())
