"""ASJR MDB V0.1 — confirmed regular-session opening gap research only."""
from decimal import Decimal, InvalidOperation
import argparse


def classify_gap(prior_close, regular_open=None, threshold_pct="4"):
    """Return (status, gap percent); both inputs must be regular-session prints.

    A missing official opening print is WAIT, not a premarket substitute.
    Use Decimal so the exact 4% boundary is inclusive.
    """
    try:
        prior = Decimal(str(prior_close))
        threshold = Decimal(str(threshold_pct))
        if not prior.is_finite() or prior <= 0 or not threshold.is_finite() or threshold <= 0:
            raise ValueError("Prior close and threshold must be positive finite numbers")
        if regular_open is None:
            return "WAIT_OPEN", None
        opening = Decimal(str(regular_open))
        if not opening.is_finite() or opening <= 0:
            raise ValueError("Opening price must be positive and finite")
    except InvalidOperation as exc:
        raise ValueError("Invalid decimal input") from exc
    gap = (opening / prior - 1) * 100
    qualifies = opening * 100 >= prior * (100 + threshold)
    return ("MDB_WATCH" if qualifies else "SKIP_GAP"), gap


def smoke_test():
    assert classify_gap("100", "104") == ("MDB_WATCH", Decimal("4"))
    assert classify_gap("100", "103.99") == ("SKIP_GAP", Decimal("3.99"))
    assert classify_gap("100", "105") == ("MDB_WATCH", Decimal("5"))
    assert classify_gap("100") == ("WAIT_OPEN", None)
    assert classify_gap("100", "96") == ("SKIP_GAP", Decimal("-4"))
    for bad in ("0", "-1", "NaN", "Infinity", "abc"):
        try:
            classify_gap(bad, "104")
        except ValueError:
            continue
        raise AssertionError(f"Invalid price accepted: {bad}")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--prior-close", help="Previous regular-session close in USD")
    p.add_argument("--regular-open", help="Confirmed official regular-session opening print in USD")
    args = p.parse_args()
    if args.prior_close is None:
        if args.regular_open is not None:
            p.error("--prior-close is required for an opening price")
        smoke_test()
        print("Synthetic smoke tests passed.")
        for opening in ("103.99", "104", "105", None):
            print("Synthetic prior close 100, open", opening, ":", classify_gap("100", opening))
        return
    status, gap = classify_gap(args.prior_close, args.regular_open)
    print(status, "N/A" if gap is None else f"{gap:.4f}%")


if __name__ == "__main__":
    main()
