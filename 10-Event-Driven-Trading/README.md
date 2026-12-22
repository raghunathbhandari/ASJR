# ASJR Quant — Event-Driven Trading

**Status:** V0.1 research scaffold; unvalidated; synthetic smoke example only.

## Objective

Study price reaction to timestamped news and corporate events, not the headline alone.

## Data requirements

Timestamped event, rating and freshness, prior monthly return, pre-event market structure, post-event reaction.

## Initial research rule

Flag fresh positive news at a base as a long watch; flag positive news near the top after a 25% monthly expansion for distribution risk.

A WATCH flag is a research observation, not a trading order. No stop, target or execution model is implemented yet.

## Next backtest

Validate event timing, official session data, DLA and actual fills; use the 25% threshold as a research hypothesis, not an established edge.

## Run

```bash
python3 strategy.py
```

The output uses synthetic inputs and demonstrates the calculation only. No historical performance has been measured.

[Strategy index](../ASJR-Quant-README.md) · [Python starter](strategy.py)
