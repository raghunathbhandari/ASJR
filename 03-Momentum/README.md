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

## Run

```bash
python3 strategy.py
```

The output uses synthetic inputs and demonstrates the calculation only. No historical performance has been measured.

[Strategy index](../ASJR-Quant-README.md) · [Python starter](strategy.py)
