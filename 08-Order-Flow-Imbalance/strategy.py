"""ASJR Quant: Order Flow Imbalance. Research-only synthetic starter; no orders."""

def signal(buy_volume, sell_volume, threshold=0.25):
    if min(buy_volume, sell_volume) < 0 or not 0 < threshold <= 1:
        raise ValueError("Invalid volume or threshold")
    total = buy_volume + sell_volume
    if not total:
        return "WAIT", None
    imbalance = (buy_volume - sell_volume) / total
    return ("BUY_AGGRESSION_WATCH" if imbalance >= threshold else "SELL_AGGRESSION_WATCH" if imbalance <= -threshold else "WAIT"), imbalance

if __name__ == "__main__":
    result = signal(800, 200)
    assert result == ("BUY_AGGRESSION_WATCH", 0.6)
    print("Synthetic example:", result)
