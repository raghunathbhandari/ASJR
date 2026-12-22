# ASJR Quant — Statistical Arbitrage

**Status:** V0.1 research scaffold; unvalidated; synthetic smoke example only.

## Objective

Research temporary mispricing of a stock relative to a fitted basket of related instruments.

## Data requirements

Timestamp-aligned adjusted stock and benchmark returns; coefficients fitted on training data only.

## Initial research rule

Compute a residual and standardise against the historical residual distribution; watch unusually negative residuals for convergence.

A WATCH flag is a research observation, not a trading order. No stop, target or execution model is implemented yet.

## Next backtest

Test next-bar execution, basket hedge exposure, residual stationarity and transaction costs. This starter is a residual diagnostic, not a fitted arbitrage system.

## Run

```bash
python3 strategy.py
```

The output uses synthetic inputs and demonstrates the calculation only. No historical performance has been measured.

[Strategy index](../ASJR-Quant-README.md) · [Python starter](strategy.py)
