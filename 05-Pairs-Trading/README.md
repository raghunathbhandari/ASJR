# ASJR Quant — Pairs Trading

**Status:** V0.1 research scaffold; unvalidated; synthetic smoke example only.

## Objective

Study convergence of a hedge-ratio-adjusted spread between two related instruments.

## Data requirements

Aligned adjusted prices, hedge ratio estimated from earlier data, prior spreads; borrow data for short legs.

## Initial research rule

Compute spread z-score; watch long or short spread when it diverges from its prior distribution.

A WATCH flag is a research observation, not a trading order. No stop, target or execution model is implemented yet.

## Next backtest

Validate cointegration/stability out of sample, leg execution, short availability, exposure and costs.

## Reference-based code preparation — 22 Dec 2026

The following is an ASJR implementation plan informed by the linked research and documentation. Examples are original, synthetic demonstrations (not copied author code, historical profits, or personalised expert recommendations). Author methods and our parameters are distinct. This section documents future research; it does not modify Python implementations or report new backtests.

### Research sources and expert principles

- Evan Gatev, William Goetzmann and K. Geert Rouwenhorst, [Pairs Trading: Performance of a Relative-Value Arbitrage Rule (2006)](https://academic.oup.com/rfs/article-abstract/19/3/797/1646694) ([working paper and research method](https://www.nber.org/papers/w7032)): select pairs by historical normalised price distance, then study relative-value divergence and subsequent convergence in separate trading windows.
- Robert Engle and Clive Granger, [Co-integration and Error Correction: Representation, Estimation, and Testing (1987)](https://users.ssc.wisc.edu/~behansen/718/EngleGranger1987.pdf): test whether a linear relation of nonstationary series is stationary; correlation alone cannot establish cointegration.
- Andrew Pole, [Statistical Arbitrage (2007), Wiley](https://www.wiley.com/en-us/statistical-arbitrage-algorithmic-trading-insights-and-techniques-p-9781119197072): practitioner modeling and risk perspective.

### Suggested implementation

1. Build candidates from related, liquid securities, with aligned split-adjusted prices. Test a distance-based selection and a cointegration-based selection separately using training only.
2. Fit hedge ratio in a stated price or log-price model; if using price levels, include any fitted intercept. Verify residual stability, hedge-ratio stability, expected reversion speed and short availability. Reject pairs where the relation breaks.
3. Standardise spreads against prior training or rolling past-only data; test entry at |z| > 2 and convergence near zero as illustrative ASJR parameters. Use max holding, stop rules and hedge sizing defined before the holdout.
4. Enter and exit both legs using next executable prices, include borrow, commissions, slippage, financing and legging risk. Limit overlapping exposure to highly correlated pairs.

**Synthetic example:** A=94, B=100, hedge ratio 1, prior spread mean 0 and standard deviation 2. Spread -6, z=-3: a long-spread watch (long A, short B). Sizing and costs remain separate.

```python
a, b, beta, mu, sigma = 94, 100, 1, 0, 2
z = (a - beta * b - mu) / sigma
assert z == -3
```

**Implementation examples:** [statsmodels Engle–Granger cointegration API](https://www.statsmodels.org/stable/generated/statsmodels.tsa.stattools.coint.html), [NumPy least squares](https://numpy.org/doc/stable/reference/generated/numpy.linalg.lstsq.html).

**Research check:** compare distance versus cointegration selection and no-hedge baseline; report turnover, profit factor, borrow/cost sensitivity, peak gross exposure and drawdown. A good in-sample p-value does not ensure future convergence.

## Run

```bash
python3 strategy.py
```

The output uses synthetic inputs and demonstrates the calculation only. No historical performance has been measured.

[Strategy index](../21-Documentation/ASJR-Quant-README.md) · [Python starter](strategy.py)
