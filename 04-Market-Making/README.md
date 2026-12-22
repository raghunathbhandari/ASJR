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

## Reference-based code preparation — 22 Dec 2026

The following is an ASJR implementation plan informed by the linked research and documentation. Examples are original, synthetic demonstrations (not copied author code, historical profits, or personalised expert recommendations). Author methods and our parameters are distinct. This section documents future research; it does not modify Python implementations or report new backtests.

### Research sources and expert principles

- Marco Avellaneda and Sasha Stoikov, [High-frequency trading in a limit order book (2008)](https://math.nyu.edu/~avellane/HighFrequencyTrading.pdf): inventory-sensitive reservation prices and bid/ask quote optimisation using a stylised stochastic model.
- Álvaro Cartea, Sebastian Jaimungal and José Penalva, [Algorithmic and High-Frequency Trading (2015), Cambridge University Press](https://ora.ox.ac.uk/objects/uuid%3Acae8e4f6-7068-49d4-beac-ee06837a4282): mathematical framework for order execution, market making, and risk.

### Suggested implementation

1. Acquire timestamped quotes, trades, depth events, tick rules and fee schedules. Reconstruct the order book sequentially; reject stale, crossed or reset books. Build a historical event-driven simulator before exposing any broker interface.
2. Compute midprice, inventory and volatility; in the Avellaneda–Stoikov model the reservation price shifts away from the direction of accumulated inventory. The current linear skew is a simplified ASJR diagnostic, not the paper's optimal quote formula.
3. Round bids down and asks up to valid ticks; enforce maximum inventory, maximum order size and cancellation controls. Model queue position, partial fills, post-only constraints, exchange fees/rebates, latency, adverse selection and forced flattening.
4. Evaluate mark-to-market P/L after liquidation costs, inventory and quote-to-fill ratio. Do not assume a candle crossing a price means an order at that level traded.

**Synthetic example:** bid 99.95, ask 100.05, +10 shares held; illustrative shift 0.001 per share gives proposed bid 99.94 and ask 100.04. Both shift down by one cent. This is not a fill prediction.

```python
bid, ask, inventory, skew = 99.95, 100.05, 10, 0.001
research_bid, research_ask = bid - inventory*skew, ask - inventory*skew
assert (round(research_bid, 2), round(research_ask, 2)) == (99.94, 100.04)
```

**Implementation examples:** [IBKR market depth API](https://www.interactivebrokers.com/docs/tws-api/doc/md/market-depth), [IBKR historical time & sales](https://www.interactivebrokers.com/docs/tws-api/doc/md/historical-ticks). Market depth subscriptions and historic depth-event archive are separate requirements.

**Data blocker:** the existing five-minute OHLCV cannot establish queue priority, cancellation events, or market-making fills. This remains a simulator-only project until appropriate event data is captured.

## Run

```bash
python3 strategy.py
```

The output uses synthetic inputs and demonstrates the calculation only. No historical performance has been measured.

[Strategy index](../26-Documentation/ASJR-Quant-README.md) · [Python starter](strategy.py)
