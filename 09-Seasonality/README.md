# ASJR Quant — Seasonality

**Status:** V0.1 research scaffold; unvalidated; synthetic smoke example only.

## Objective

Test recurring monthly and weekly calendar effects without assuming they are guaranteed.

## Data requirements

Historical exchange-session dates and realised returns, plus market regime and calendar.

## Initial research rule

Group days 1–7, 8–14, 15–21, 22–28 and 29–31; calculate sample mean and positive-session frequency.

A WATCH flag is a research observation, not a trading order. No stop, target or execution model is implemented yet.

## Next backtest

Test the ASJR monthly hypothesis on independent periods, report sample sizes and account for holidays and multiple testing.

## Run

```bash
python3 strategy.py
```

The output uses synthetic inputs and demonstrates the calculation only. No historical performance has been measured.

[Strategy index](../ASJR-Quant-README.md) · [Python starter](strategy.py)
