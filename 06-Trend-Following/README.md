# ASJR Quant — Trend Following

**Status:** V0.1 research scaffold; unvalidated; synthetic smoke example only.

## Objective

Test continuation of sustained directional price trends.

## Data requirements

Chronological adjusted closes; later add ATR and stop rules.

## Initial research rule

Compare fast and slow moving averages; watch the direction of the trend.

A WATCH flag is a research observation, not a trading order. No stop, target or execution model is implemented yet.

## Next backtest

Test next-session fills, volatility-adjusted sizing, whipsaws and drawdown across regimes.

## Reference-based code preparation — 22 Dec 2026

The following is an ASJR implementation plan informed by the linked research and documentation. Examples are original, synthetic demonstrations (not copied author code, historical profits, or personalised expert recommendations). Author methods and our parameters are distinct. This section documents future research; it does not modify Python implementations or report new backtests.

### Research sources and expert principles

- Tobias Moskowitz, Yao Hua Ooi and Lasse Pedersen, [Time Series Momentum (2012)](https://www.aqr.com/Insights/Research/Journal-Article/Time-Series-Momentum): use an instrument's own past return to determine trend, rather than selecting winners solely relative to others.
- Brian Hurst, Yao Hua Ooi and Lasse Pedersen, [A Century of Evidence on Trend-Following Investing (2017)](https://www.aqr.com/Insights/Research/Journal-Article/A-Century-of-Evidence-on-Trend-Following-Investing): historical multi-asset evidence, diversification and long-horizon trend persistence.
- J. Welles Wilder Jr., [New Concepts in Technical Trading Systems (1978)](https://windsorpublishing.com/product/new-concepts-in-technical-trading-systems/): true-range and directional movement tools for research into volatility and trend strength.

### Suggested implementation

1. Define the interval and roll/adjustment methodology for historical prices. Test own-return sign, fast/slow moving average regime, and breakout as separate families. Example fast=10, slow=30 bars is ASJR's starter, not the cited papers' rule.
2. Compute trailing indicators using completed data only; emit a position-change signal when the fast/slow regime changes. Enter next bar, not on the same unobservable close.
3. Test a fixed time exit, reverse crossover and ATR-based trailing stop independently. Specify gaps, whipsaws and stop fill mechanics. Use volatility scaling and exposure caps in research to compare securities fairly.
4. Compare across market regimes and independent dates; test index/sector confirmation separately. Trend following complements rather than replaces mean reversion.

**Synthetic example:** fast SMA 103, slow SMA 100 gives a positive regime. If next completed fast SMA drops to 99 with slow at 100, the regime flips negative.

```python
from statistics import mean
closes = [100, 101, 102, 103, 104]
fast, slow = mean(closes[-2:]), mean(closes[-5:])
assert fast > slow
```

**Implementation examples:** [pandas rolling-window API](https://pandas.pydata.org/pandas-docs/stable/generated/pandas.DataFrame.rolling.html), [pandas fractional-return API](https://pandas.pydata.org/docs/reference/api/pandas.Series.pct_change.html).

**Research check:** net returns, downside volatility, whipsaw trades, holding periods, max drawdown and robustness across lookbacks. Historical multi-month trend evidence does not validate an intraday crossover.

## Run

```bash
python3 strategy.py
```

The output uses synthetic inputs and demonstrates the calculation only. No historical performance has been measured.

[Strategy index](../26-Documentation/ASJR-Quant-README.md) · [Python starter](strategy.py)
