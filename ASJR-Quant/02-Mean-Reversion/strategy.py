"""ASJR Quant: Mean Reversion. Research-only synthetic starter; no orders."""

from statistics import mean, pstdev

def signal(price, prior_closes, threshold=2.0):
    if len(prior_closes) < 2:
        raise ValueError("Need at least two prior closes")
    sd = pstdev(prior_closes)
    if not sd:
        return "WAIT", None
    z = (price - mean(prior_closes)) / sd
    return ("LONG_WATCH" if z < -threshold else "SHORT_WATCH" if z > threshold else "WAIT"), z

if __name__ == "__main__":
    result = signal(94, [99, 100, 101, 100, 99])
    assert result[0] == "LONG_WATCH"
    print("Synthetic example:", result)
