# COHR — October 2026, 5-minute backtest

**Data:** 1–30 October 2026, 22 complete regular trading sessions, 1,716 RTH candles (78 per session). 4,224 source bars include extended hours, excluded from this run.

Source: [COHR 5-minute IBKR CSV](../../../three_candle/data/ibkr_bridge/research-1796026023010/COHR_2026-10-01_2026-10-31_5min_UTC.csv), Git blob `d8caa3e50e4bdc2b0c4d72e4c970802c749b2678`, SHA-256 `09cb872f53c745ed63a6aac1007c627612dd7ce9cef402085f4dee5ceb133ac0`.

## Rules

Same A–G configurations as the daily backtest (EMA7/14, five-candle confirmation, 2R, hard pattern stop, 0.02% cost per side). Intraday adaptation: EMA continuous over RTH bars only; first 50 bars warmup; no pattern across session boundaries; no pending orders or open positions overnight; exit at last regular-session candle close if neither target nor stop is reached. Signals use completed candles, enter next open. EOD exits may be positive or negative. Hold in 5-minute bars. H repeats B but entries must be at or after 16:00 UK (timezone-aware); pattern can have formed earlier. All trades simulated, no order placement.

| Variant | Trades | Wins | Win % | Net R | PF | TP / SL / trail / EOD |
|---|---:|---:|---:|---:|---:|---|
| A_fixed_2R | 7 | 4 | 57.14 | -0.84 | 0.73 | 0 / 3 / 0 / 4 |
| B_EMA_early_exit | 9 | 3 | 33.33 | -2.17 | 0.43 | 0 / 2 / 5 / 2 |
| C_EMA_early_plus_trend | 1 | 1 | 100.00 | 1.85 | N/A | 1 / 0 / 0 / 0 |
| D_pattern_only_control | 69 | 24 | 34.78 | -10.90 | 0.76 | 15 / 42 / 0 / 12 |
| E_last_close_beyond_EMAs | 9 | 3 | 33.33 | -2.17 | 0.43 | 0 / 2 / 5 / 2 |
| F_long_only_strict | 3 | 2 | 66.67 | 1.65 | 8.25 | 1 / 0 / 2 / 0 |
| G_long_only_relaxed | 3 | 2 | 66.67 | 1.65 | 8.25 | 1 / 0 / 2 / 0 |
| H_EMA_early_after_16UK | 8 | 2 | 25.00 | -2.82 | 0.26 | 0 / 2 / 5 / 1 |

## Learning

- Strict fixed model won 4 of 7 trades, but no trade hit the full 2R target; positive EOD exits were smaller than losses in total.
- Early-exit combined model lost 2.17R after modeled costs. Relaxed location generated the same trades this month.
- EMA50 trend proxy had one winner; no robust inference is possible.
- Long-only strict/relaxed completed three trades, +1.65R; this is too sparse to establish an edge. Long-only is a separate simulation, not just the long subset of mixed trades.
- After-16:00 UK combined model lost 2.82R across eight trades. Time filter chosen for user's usual trading window, not optimized.
- Do not infer a 60–70% win rate or apply an intraday model to live trading from one month. Run additional predeclared months and instruments; compare to trend and price-only controls.

All seven deterministic unit tests (four daily + three intraday) passed locally. Existing OHLC only, no tick sequence, spread, borrow fees, market impact, or proprietary Dishayantra mode. Same-day stop/target ambiguity resolved conservatively by stop first. Average hold is measured in bars.

See [summary JSON](summary.json) and [trade audit CSV](trades.csv).
