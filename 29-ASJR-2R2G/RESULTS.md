# SPY daily 10-year backtest — V0.1

**Data period:** 2016-10-03 to 2026-10-02 · 2,514 daily candles aggregated from 5,867 committed 4h bars.

Source: [SPY_4h.csv](../Backtesting/BacktestData/IBKR/MarketData/4h/SPY_4h.csv); Git blob `23dad8cee2461a6cf37cc4161ab519db17b3e7ab`, SHA-256 `83e638a146689f5ded4b194fecfdf8ef3c41881c633415b2723983ba09d0fb96`.

50 daily candles used for EMA warmup; 0.02% each side estimated execution cost. Results exclude outstanding trades. Raw OHLC only, no dividends or borrow costs. See [strategy assumptions](STRATEGY.md).

| Variant | Trades | Wins | Win % | Net R | Profit factor | Avg hold | Open at end |
|---|---:|---:|---:|---:|---:|---:|---:|
| A_fixed_2R | 14 | 4 | 28.57 | -3.52 | 0.69 | 34.57 | 0 |
| B_EMA_early_exit | 19 | 5 | 26.32 | -3.34 | 0.72 | 14.05 | 0 |
| C_EMA_early_plus_trend | 3 | 1 | 33.33 | -0.71 | 0.55 | 15.67 | 0 |
| D_pattern_only_control | 112 | 40 | 35.71 | 1.22 | 1.02 | 15.21 | 1 |
| E_last_close_beyond_EMAs | 24 | 8 | 33.33 | -0.80 | 0.94 | 14.29 | 1 |
| F_long_only_strict | 8 | 3 | 37.50 | 1.79 | 1.61 | 21.12 | 0 |
| G_long_only_relaxed | 13 | 6 | 46.15 | 4.75 | 2.11 | 19.54 | 0 |

## Direction split (within B / E combined simulations)

| Variant | Direction | Closed | Win % | Net R | Profit factor |
|---|---|---:|---:|---:|---:|
| B_EMA_early_exit | long | 8 | 37.50 | 1.79 | 1.61 |
| B_EMA_early_exit | short | 11 | 18.18 | -5.13 | 0.44 |
| E_last_close_beyond_EMAs | long | 13 | 46.15 | 4.75 | 2.11 |
| E_last_close_beyond_EMAs | short | 11 | 18.18 | -5.54 | 0.42 |

## Time split (by entry date, not a true holdout)

| Variant | Before 2022 trades | Net R | From 2022 trades | Net R |
|---|---:|---:|---:|---:|
| A_fixed_2R | 3 | -3.98 | 11 | 0.46 |
| B_EMA_early_exit | 6 | -2.88 | 13 | -0.46 |
| C_EMA_early_plus_trend | 1 | -0.54 | 2 | -0.16 |
| D_pattern_only_control | 55 | 13.45 | 57 | -12.23 |
| E_last_close_beyond_EMAs | 8 | -1.93 | 16 | 1.13 |
| F_long_only_strict | 2 | -1.35 | 6 | 3.15 |
| G_long_only_relaxed | 3 | 0.61 | 10 | 4.13 |

## Interpretation

The original-style strict daily adaptation did not demonstrate an edge. Relaxed long-only was profitable in this exploratory sample, but had just 13 completed trades. The result is not a validated strategy. The exact proprietary EMA settings/direction filter are unknown.

See [learning notes](LEARNING.md), [summary JSON](results/summary.json), and [all trade records](results/trades.csv). Four deterministic unit tests passed locally; this is a simulation rather than live/paper execution.
