# ASJR Quant Strategy Lab

A research-only workspace for ten quantitative strategy families. Each root strategy folder contains a README and research Python code. Strategy 01 has a completed, unsuccessful after-cost baseline; Strategy 02 consolidates earlier research; 03–10 remain starter implementations. Some modules require third-party Python packages and historical data; no live trading is enabled by this research lab.

## Strategy index

| Strategy | Research focus | Details | Python |
|---|---|---|---|
| Statistical Arbitrage | Research temporary mispricing of a stock relative to a fitted basket of related instruments. | [README](../01-Statistical-Arbitrage/README.md) | [strategy.py](../01-Statistical-Arbitrage/strategy.py) |
| Mean Reversion | Test whether a price unusually far from its recent mean subsequently reverts. | [README](../02-Mean-Reversion/README.md) | [strategy.py](../02-Mean-Reversion/strategy.py) |
| Momentum & Relative Strength | Test persistence of returns and identify stocks outperforming a benchmark or sector. | [README](../03-Momentum/README.md) | [strategy.py](../03-Momentum/strategy.py) |
| Market Making | Study quoting both sides of a market and adjusting inventory exposure. | [README](../04-Market-Making/README.md) | [strategy.py](../04-Market-Making/strategy.py) |
| Pairs Trading | Study convergence of a hedge-ratio-adjusted spread between two related instruments. | [README](../05-Pairs-Trading/README.md) | [strategy.py](../05-Pairs-Trading/strategy.py) |
| Trend Following | Test continuation of sustained directional price trends. | [README](../06-Trend-Following/README.md) | [strategy.py](../06-Trend-Following/strategy.py) |
| Multi-Factor Investing | Combine independent indicators such as value, quality, momentum, and volatility into a ranking. | [README](../07-Multi-Factor-Investing/README.md) | [strategy.py](../07-Multi-Factor-Investing/strategy.py) |
| Order Flow Imbalance | Measure aggressive buyer- vs seller-initiated traded volume. | [README](../08-Order-Flow-Imbalance/README.md) | [strategy.py](../08-Order-Flow-Imbalance/strategy.py) |
| Seasonality | Test recurring monthly and weekly calendar effects without assuming they are guaranteed. | [README](../09-Seasonality/README.md) | [strategy.py](../09-Seasonality/strategy.py) |
| Event-Driven Trading | Study price reaction to timestamped news and corporate events, not the headline alone. | [README](../10-Event-Driven-Trading/README.md) | [strategy.py](../10-Event-Driven-Trading/strategy.py) |

## ASJR Top Daily Watch

ANT, ALAB, CRDO, MRVL, COHR, HOOD. These are user-selected research candidates; data availability, liquidity and the 5% daily range criterion must be verified separately. Other instruments and benchmarks can be added as required.

## Research workflow

1. Start with a written hypothesis and define inputs, timestamps, trade rules and risk.
2. Run the synthetic smoke example. Replace synthetic inputs with verified historical data.
3. Use chronological training, validation and holdout sets; avoid look-ahead and survivorship bias.
4. Use next-executable-price fills, trading costs, slippage and realistic stop/target sequencing.
5. Record sample size, win rate, net return, drawdown, expectancy and benchmark comparison.
6. Paper-test before considering live use. Keep each strategy isolated from production code.

ASJR context: seasonality, index and sector strength, whale moves, options flow, dark pool activity, stock strength, valuation, market location, expansion, news and DLA. Missing or unverified inputs must not be invented. Positive news after >=25% monthly expansion near the top is a distribution warning, not an automatic sell. All starter parameters are illustrative, not validated.

Run from the repository root, e.g. `python3 01-Statistical-Arbitrage/strategy.py`.

## Research reference and implementation standard (22 Dec 2026)

All ten strategy READMEs now link published books/papers and implementation documentation, describe a proposed data-to-signal-to-execution research pipeline, include synthetic Python calculations and numeric examples, and identify validation requirements and missing data. The literature is not a claim of author endorsement or proof of profitability. Preserve existing code and historical results; future implementations require versioned tests and fresh holdouts.

| Strategy | Data readiness |
|---|---|
| 01 Statistical Arbitrage | Existing 5m data; V0.2 completed, failed after modeled costs |
| 02 Mean Reversion | Existing 60m/5m sources and legacy code; historical numeric outputs not recovered |
| 03 Momentum, 05 Pairs, 06 Trend | OHLCV can support initial research, with suitable adjusted prices and alignment |
| 04 Market Making, 08 OFI | Need tick, quote or book-event data; OHLCV insufficient |
| 07 Multi-Factor | Price-only prototype possible; full model needs point-in-time non-price data |
| 09 Seasonality | Need long daily/session history for reliable calendar comparison |
| 10 Event-Driven | Need timestamped historical event dataset plus price history |

## Standalone ASJR strategies

- [ASJR-MDB — Momentum Burst Day V0.1](../15-ASJR-MDB/README.md): confirmed regular-session opening gap >=4%; standalone research scaffold, not a historical backtest or a replacement for the ARK Whale strategy. [Python starter](../15-ASJR-MDB/strategy.py).

- [ASJR Small Repeatable (Casino Model)](../11-ASJR%20-%20Small%20Repeatable%20%28Casion%20Mdel%29/README.md): existing 5m EMA/VWAP direction, pullback and confirmation strategy; historical V1 source, runner and notebook consolidated.
