# ASJR Quant — Momentum & Relative Strength

**Status:** V0.1 research scaffold; unvalidated; synthetic smoke example only.

## Objective

Test persistence of returns and identify stocks outperforming a benchmark or sector.

## Data requirements

Aligned adjusted stock and benchmark closes over a configurable lookback.

## Initial research rule

Calculate absolute return and relative performance; require both positive for a long watch, both negative for a short watch.

A WATCH flag is a research observation, not a trading order. No stop, target or execution model is implemented yet.

## Next backtest

Compare lookbacks, index/sector alignment and the ASJR overextension filter; avoid survivorship and look-ahead bias.

## Reference-based code preparation — 22 Dec 2026

The following is an ASJR implementation plan informed by the linked research and documentation. Examples are original, synthetic demonstrations (not copied author code, historical profits, or personalised expert recommendations). Author methods and our parameters are distinct. This section documents future research; it does not modify Python implementations or report new backtests.

### Research sources and expert principles

- Narasimhan Jegadeesh and Sheridan Titman, [Returns to Buying Winners and Selling Losers (1993)](https://onlinelibrary.wiley.com/doi/10.1111/j.1540-6261.1993.tb04702.x): rank past winners and losers across stocks; their studied formation/holding horizons are months, not five-minute bars.
- Tobias Moskowitz, Yao Hua Ooi and Lasse Pedersen, [Time Series Momentum (2012)](https://www.aqr.com/Insights/Research/Journal-Article/Time-Series-Momentum): distinguish absolute trend from cross-sectional ranking; past own-asset return predicts subsequent return in their historical futures/forward sample.
- Ernest P. Chan, [Algorithmic Trading (2013), Wiley](https://onlinelibrary.wiley.com/book/10.1002/9781118676998): test momentum across appropriate horizons and account for implementation and risk.

### Suggested implementation

1. Load aligned point-in-time adjusted closes for the universe, SPY and relevant sector ETFs. Define the lookback and observation time before testing.
2. Compute stock return and benchmark return; relative strength = stock return minus benchmark return. For a cross-sectional model, rank eligible names by momentum at the same timestamp. Keep the current dual positive/negative condition as its own ASJR baseline.
3. Compare 20-session and other predefined lookbacks in training; keep the academic 2–12 month formation example separate from short-horizon experiments. Take a snapshot at close and simulate fills no earlier than next open.
4. Apply independent market/sector and news-location checks, including the 25% monthly-extension warning near highs. Measure turnover, exposure and after-cost returns; test ranking-only versus filtered models.

**Synthetic example:** stock 100 to 108 = +8%; SPY 100 to 103 = +3%; relative strength +5 percentage points. Positive absolute and relative momentum creates a watch, not an automatic order.

```python
stock_return = 108 / 100 - 1
market_return = 103 / 100 - 1
relative = stock_return - market_return
assert round(relative * 100, 2) == 5.0
```

**Implementation examples:** [Kenneth French monthly momentum construction](https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/Data_Library/det_mom_factor.html), [pandas percentage-change examples](https://pandas.pydata.org/docs/reference/api/pandas.Series.pct_change.html).

**Research check:** rank performance, average holding return, turnover, benchmark-relative return, drawdown and sector crowding. Five-minute bars support short-horizon experiments after proper aggregation, not automatic validation of monthly research.

## Run

```bash
python3 strategy.py
```

The output uses synthetic inputs and demonstrates the calculation only. No historical performance has been measured.

[Strategy index](../21-Documentation/ASJR-Quant-README.md) · [Python starter](strategy.py)
