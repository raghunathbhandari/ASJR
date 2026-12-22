"""ASJR Quant: Trend Following. Research-only synthetic starter; no orders."""

from statistics import mean

def signal(closes, fast=10, slow=30):
    if not 0 < fast < slow or len(closes) < slow:
        raise ValueError("Need enough closes and 0 < fast < slow")
    short, long = mean(closes[-fast:]), mean(closes[-slow:])
    return "LONG_WATCH" if short > long else "SHORT_WATCH" if short < long else "WAIT"

if __name__ == "__main__":
    result = signal([100, 101, 102, 103, 104], fast=2, slow=5)
    assert result == "LONG_WATCH"
    print("Synthetic example:", result)
