# ASJR Quant — Market Making

**Status:** V0.1 research scaffold; unvalidated; synthetic smoke example only.

## Objective

Study quoting both sides of a market and adjusting inventory exposure.

## Data requirements

Timestamped bid, ask, tick size, inventory; later add depth, fees, queue priority and fills.

## Initial research rule

Generate illustrative inventory-skewed quotes around the midpoint; no order submission.

A WATCH flag is a research observation, not a trading order. No stop, target or execution model is implemented yet.

## Next backtest

Model adverse selection, latency, queue position, inventory caps and exchange tick rules before testing. The starter does not round quotes or estimate fills.

## Run

```bash
python3 strategy.py
```

The output uses synthetic inputs and demonstrates the calculation only. No historical performance has been measured.

[Strategy index](../ASJR-Quant-README.md) · [Python starter](strategy.py)
