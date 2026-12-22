# ASJR-MDB — Momentum Burst Day V0.1

**Status:** New research scaffold; no historical test yet. This is a standalone ASJR strategy, not a modification of the ARK Whale GapMomentum strategy.

## Objective

Identify stocks which begin a regular US trading session at least 4% above their previous completed regular-session close, then investigate whether the opening burst continues.

## Core signal

```text
Opening gap (%) = (official regular-session open / previous regular-session close - 1) × 100
MDB_WATCH if opening gap >= 4%
SKIP_GAP if opening gap < 4%
WAIT_OPEN if official opening price is unavailable
```

The inclusive threshold is an initial interpretation of the user's 4% rule. Premarket or after-hours prices are not an official opening gap. A stock which crosses +4% only after the open does not satisfy this version. An official opening price is not automatically an executable entry price.

| Prior close | Official open | Gap | Result |
|---:|---:|---:|---|
| $100 | $103.99 | +3.99% | SKIP_GAP |
| $100 | $104.00 | +4.00% | MDB_WATCH |
| $100 | $105.00 | +5.00% | MDB_WATCH |
| $100 | unavailable | N/A | WAIT_OPEN |

These are synthetic examples.

## ASJR watchlist and confirmation research

Potential filters for later separate tests, not currently mandatory in the starter:

- Liquidity, tradable spread and no penny stocks.
- Previous-day range and relative volume measured against time-matched historic volume, not future full-day volume.
- Monthly seasonality; index and sector alignment, whale activity, options flow, dark pool and stock relative strength, when independently verified.
- News quality and freshness, price location and prior monthly expansion. Near a top after >=25% expansion, positive news flags possible distribution rather than automatic continuation.
- Direction, Location and Aggression (DLA); test a completed first 5-minute or 15-minute candle, opening-range breakout, and gap-fill failure independently.

## Entry / exit research

No execution rule, stop or target is locked yet. Candidate comparisons for a future historical test: next executable price after the confirmed opening/confirmation; fixed target/stop versus opening-range or trailing exits; same-day close versus defined multi-session holding. No same-opening-print fill assumption after observing it. Record net P/L, win rate, drawdown, MFE/MAE, gap-fill rate and results per ticker. Use separate training and untouched test sessions. Do not choose parameters based on the observed holdout.

## Books, research and expert guidance

- Pradeep Bonde (Stockbee), [Swing trading using momentum burst](https://stockbee.blogspot.com/2014/01/swing-trading-using-momentum-burst.html): short-term momentum and range expansion, including a 4% price-move scan with volume criteria. The published approach compares daily prices and volume; ASJR-MDB instead starts with a confirmed 4% **opening gap**, a distinct hypothesis.
- Ernest P. Chan, [Algorithmic Trading: Winning Strategies and Their Rationale](https://onlinelibrary.wiley.com/book/10.1002/9781118676998): momentum strategy research and execution/risk considerations.
- Jegadeesh and Titman, [Returns to Buying Winners and Selling Losers](https://onlinelibrary.wiley.com/doi/10.1111/j.1540-6261.1993.tb04702.x): historical momentum at longer horizons, not validation of this intraday gap threshold.
- [NYSE trading hours](https://www.nyse.com/trade/trading-information) and [exchange calendar](https://www.nyse.com/trade/hours-calendars): verify regular sessions, holidays and early closes.

The references inform research; none of these authors endorses this ASJR implementation or its results.

## Data and next code step

Use [existing IBKR 5m bars](../Backtesting/BacktestData/IBKR/MarketData/5m) for preliminary regular-session OHLC research. The 09:30 bar open is a historical proxy, not automatically verified exchange official opening price. Check timestamps, calendar, last regular-session close, splits/corporate actions, late openings and missing bars. No forward information may be used to qualify an entry.

## Run

```bash
python3 15-ASJR-MDB/strategy.py
python3 15-ASJR-MDB/strategy.py --prior-close 100 --regular-open 104
```

The starter only classifies gaps and runs synthetic assertions. It connects to no broker, submits no orders, and makes no performance claims.

[ASJR Quant index](../21-Documentation/ASJR-Quant-README.md) · [Python starter](strategy.py)
