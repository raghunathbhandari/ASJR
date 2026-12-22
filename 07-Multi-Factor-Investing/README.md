# ASJR Quant — Multi-Factor Investing

**Status:** V0.1 research scaffold; unvalidated; synthetic smoke example only.

## Objective

Combine independent indicators such as value, quality, momentum, and volatility into a ranking.

## Data requirements

Point-in-time normalised factor scores, universe membership and sector classifications.

## Initial research rule

Calculate a weighted composite of comparable 0–1 scores; higher values must already mean more favourable.

A WATCH flag is a research observation, not a trading order. No stop, target or execution model is implemented yet.

## Next backtest

Test factor weights, neutralisation, missing data, rebalancing and out-of-sample ranking. ASJR daily filters can later be integrated without rewriting their locked rules.

## Run

```bash
python3 strategy.py
```

The output uses synthetic inputs and demonstrates the calculation only. No historical performance has been measured.

[Strategy index](../ASJR-Quant-README.md) · [Python starter](strategy.py)
