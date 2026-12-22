"""ASJR Quant: Momentum & Relative Strength. Research-only synthetic starter; no orders."""

def signal(stock_closes, benchmark_closes, lookback=20):
    if lookback < 1 or len(stock_closes) != len(benchmark_closes) or len(stock_closes) <= lookback:
        raise ValueError("Need aligned closes covering the lookback")
    if min(stock_closes[-lookback-1:]) <= 0 or min(benchmark_closes[-lookback-1:]) <= 0:
        raise ValueError("Prices must be positive")
    stock_return = stock_closes[-1] / stock_closes[-lookback-1] - 1
    benchmark_return = benchmark_closes[-1] / benchmark_closes[-lookback-1] - 1
    relative = stock_return - benchmark_return
    bias = "LONG_WATCH" if stock_return > 0 and relative > 0 else "SHORT_WATCH" if stock_return < 0 and relative < 0 else "WAIT"
    return bias, stock_return, relative

if __name__ == "__main__":
    result = signal([100, 102, 108], [100, 101, 103], lookback=2)
    assert result[0] == "LONG_WATCH"
    print("Synthetic example:", result)
