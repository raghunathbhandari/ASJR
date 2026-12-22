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

## Run

```bash
python3 strategy.py
```

The output uses synthetic inputs and demonstrates the calculation only. No historical performance has been measured.

[Strategy index](../ASJR-Quant-README.md) · [Python starter](strategy.py)
