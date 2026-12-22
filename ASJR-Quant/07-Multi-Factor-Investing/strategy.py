"""ASJR Quant: Multi-Factor Investing. Research-only synthetic starter; no orders."""

def score(factors, weights):
    if not factors or factors.keys() != weights.keys():
        raise ValueError("Factors and weights must match")
    if any(not 0 <= v <= 1 for v in factors.values()) or any(w < 0 for w in weights.values()) or sum(weights.values()) <= 0:
        raise ValueError("Use normalised factors and nonnegative weights")
    return sum(factors[k] * weights[k] for k in factors) / sum(weights.values())

if __name__ == "__main__":
    result = score({"value": 0.6, "quality": 0.9, "momentum": 0.7}, {"value": 1, "quality": 1, "momentum": 1})
    assert 0.73 < result < 0.74
    print("Synthetic example:", result)
