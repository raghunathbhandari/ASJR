"""ASJR Quant: Statistical Arbitrage. Research-only synthetic starter; no orders."""

from statistics import mean, pstdev

def signal(actual_return, factor_returns, fitted_weights, training_residuals, intercept=0.0, threshold=2.0):
    if len(factor_returns) != len(fitted_weights) or not factor_returns:
        raise ValueError("Factor returns and fitted weights must match")
    if len(training_residuals) < 2:
        raise ValueError("Need at least two prior residuals")
    sd = pstdev(training_residuals)
    if not sd:
        return "WAIT", None
    expected = intercept + sum(r*w for r,w in zip(factor_returns,fitted_weights))
    z = (actual_return - expected - mean(training_residuals)) / sd
    return ("LONG_RESIDUAL_WATCH" if z < -threshold else "SHORT_RESIDUAL_WATCH" if z > threshold else "WAIT"), z

if __name__ == "__main__":
    result = signal(-0.05, [-0.01, 0.0], [1.0, 0.5], [-0.01, 0.0, 0.01])
    assert result[0] == "LONG_RESIDUAL_WATCH"
    print("Synthetic example:", result)
