# ASJR Quant — Order Flow Imbalance

**Status:** V0.1 research scaffold; unvalidated; synthetic smoke example only.

## Objective

Measure aggressive buyer- vs seller-initiated traded volume.

## Data requirements

Timestamped trades with verified aggressor classification; later add order-book changes, footprint and delta.

## Initial research rule

Compute signed trade volume divided by total classified volume; this is a simple trade-flow proxy, not full book-event OFI.

A WATCH flag is a research observation, not a trading order. No stop, target or execution model is implemented yet.

## Next backtest

Test at market-created levels with ASJR DLA; handle unknown side, sequencing, latency and incomplete feeds.

## Run

```bash
python3 strategy.py
```

The output uses synthetic inputs and demonstrates the calculation only. No historical performance has been measured.

[Strategy index](../ASJR-Quant-README.md) · [Python starter](strategy.py)
