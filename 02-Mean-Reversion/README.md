# ASJR Quant — Mean Reversion

**Status:** V0.1 research scaffold; unvalidated; synthetic smoke example only.

## Objective

Test whether a price unusually far from its recent mean subsequently reverts.

## Data requirements

Chronological adjusted closes; later add ATR, volatility regime, volume and market structure.

## Initial research rule

Calculate a z-score against prior closes; watch below -2 or above +2 standard deviations.

A WATCH flag is a research observation, not a trading order. No stop, target or execution model is implemented yet.

## Next backtest

Compare exits at the mean versus time stops; reject persistent trends and test realistic gaps and costs.

## Run

```bash
python3 strategy.py
```

The output uses synthetic inputs and demonstrates the calculation only. No historical performance has been measured.

[Strategy index](../ASJR-Quant-README.md) · [Python starter](strategy.py)
