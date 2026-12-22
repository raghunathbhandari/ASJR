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

## Reference-based code preparation — 22 Dec 2026

The following is an ASJR implementation plan informed by the linked research and documentation. Examples are original, synthetic demonstrations (not copied author code, historical profits, or personalised expert recommendations). Author methods and our parameters are distinct. This section documents future research; it does not modify Python implementations or report new backtests.

### Research sources and expert principles

- Rama Cont, Arseniy Kukanov and Sasha Stoikov, [The Price Impact of Order Book Events (2014; preprint)](https://arxiv.org/abs/1011.6402): order-flow imbalance at best bid/ask incorporates quote-size and price changes, not just signed traded volume; the study relates OFI to short-run price changes.
- Charles Lee and Mark Ready, [Inferring Trade Direction from Intraday Data (1991)](https://onlinelibrary.wiley.com/doi/full/10.1111/j.1540-6261.1991.tb02683.x): quote/trade sequencing and inside-spread trades complicate aggressor classification.
- Cartea, Jaimungal and Penalva, [Algorithmic and High-Frequency Trading (2015)](https://ora.ox.ac.uk/objects/uuid%3Acae8e4f6-7068-49d4-beac-ee06837a4282): microstructure and execution modeling.

### Suggested implementation

1. Collect timestamped quote/depth events and trades with sequence numbers when available; repair resets, reject stale quotes and preserve unknown/ambiguous trade direction. Use official aggressor fields when available, otherwise document the classifier and coverage.
2. Compute signed trade-volume proxy independently: (buy-volume - sell-volume)/(buy-volume + sell-volume). For full Cont-style OFI, accumulate best-bid additions/withdrawals minus best-ask additions/withdrawals, including price changes and cancellations. Do not equate the proxy with book-event OFI.
3. Aggregate into fixed event or time windows, normalise for depth/activity and use completed observations. Combine with ASJR market-created levels, DLA, absorption and price response in a separately backtested variant.
4. Predict a subsequent interval or executable return, never use a contemporaneous association as proof of prediction. Include spread, latency and execution constraints.

**Synthetic example:** classified buy volume 800, sell volume 200 gives proxy +0.60. If 100 additional volume is unknown, report 90.91% classified coverage (1,000/1,100); do not silently label it as buying.

```python
buy, sell, unknown = 800, 200, 100
proxy = (buy-sell)/(buy+sell)
coverage = (buy+sell)/(buy+sell+unknown)
assert proxy == 0.6
```

**Implementation examples:** [IBKR historical time & sales](https://www.interactivebrokers.com/docs/tws-api/doc/md/historical-ticks), [market depth API and reset handling](https://www.interactivebrokers.com/docs/tws-api/doc/md/market-depth), [pandas backward quote matching](https://pandas.pydata.org/pandas-docs/stable/generated/pandas.merge_asof.html).

**Data blocker:** five-minute OHLCV has no aggressor side, book sizes or event sequence. Do not fabricate footprint, delta or full OFI from these bars. Research requires actual tick/depth data.

## Run

```bash
python3 strategy.py
```

The output uses synthetic inputs and demonstrates the calculation only. No historical performance has been measured.

[Strategy index](../26-Documentation/ASJR-Quant-README.md) · [Python starter](strategy.py)
