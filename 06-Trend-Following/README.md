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

## Run

```bash
python3 strategy.py
```

The output uses synthetic inputs and demonstrates the calculation only. No historical performance has been measured.

[Strategy index](../ASJR-Quant-README.md) · [Python starter](strategy.py)
