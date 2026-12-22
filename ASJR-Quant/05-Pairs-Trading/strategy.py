"""ASJR Quant: Pairs Trading. Research-only synthetic starter; no orders."""

from statistics import mean, pstdev

def signal(price_a, price_b, fitted_hedge_ratio, prior_spreads, threshold=2.0):
    if min(price_a, price_b) <= 0 or len(prior_spreads) < 2:
        raise ValueError("Need positive prices and prior spreads")
    sd = pstdev(prior_spreads)
    if not sd:
        return "WAIT", None
    spread = price_a - fitted_hedge_ratio * price_b
    z = (spread - mean(prior_spreads)) / sd
    return ("LONG_SPREAD_WATCH" if z < -threshold else "SHORT_SPREAD_WATCH" if z > threshold else "WAIT"), z

if __name__ == "__main__":
    result = signal(94, 100, 1.0, [-1, 0, 1, 0])
    assert result[0] == "LONG_SPREAD_WATCH"
    print("Synthetic example:", result)
