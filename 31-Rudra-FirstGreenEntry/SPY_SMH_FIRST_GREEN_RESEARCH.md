# COHR + SPY + SMH first 5-minute Green — NO GANN

**Research date:** 30 November 2026 UK, research-only. **Data through 27 November 2026**.

## Exact entry/exit rules

1. The first completed US regular-session **09:30–09:35 ET 5-minute candle** of **COHR** must be green (`close > open`).
2. **SPY's same 5-minute opening candle** must be green. A daily green bar is *not* known at 09:35 and would cause forward-looking bias.
3. **SMH's same 5-minute opening candle** must be green. SMH = VanEck Semiconductor ETF, used as the semiconductor-sector proxy (NOT XLK).
4. **No Gann lines, no EMA, no other filters.**
5. Reference long entry at COHR first candle's close at 09:35 ET; initial stop -1% of price; at +2% favorable move activate a 0.2% peak-trailing stop; no fixed TP; flatten by regular-session close, accounting for early closing.
6. First three candles are determined simultaneously at 09:35 ET. Actual entry occurs afterward, so backtest close-price fills are optimistic compared with live fills.

## Verified November 2026 — 2nd through 27th

| Date | COHR 5m | SPY 5m | SMH 5m | Eligible? | Gross outcome (V1 exit) |
|---|---|---|---|---|---|
| Nov 03 | Green | Green | Green | YES | +2.7652% to +3.0058% |
| Nov 09 | Green | Green | Green | YES | +3.4444% to +4.5009% |
| Nov 10 | Green | Green | Green | YES | +2.5020% |
| Nov 12 | Green | Green | Green | YES | +2.5490% |
| Nov 13 | Green | Red | Red | NO | Skipped |
| Nov 19 | Green | Green | Green | YES | -1.0000% |
| Nov 27 | Green | Red | Red | NO | Skipped |

**November three-green result:** 5 qualifying trades, 4 winners, **80.0% win rate**, **+10.26% to +11.56%** summed gross per-trade price returns. No November 30 backtest yet.

**Original November COHR-only V1 comparison:** 7 trades, 4 winners, 57.1% win rate, +8.26% to +9.56%.

**November COHR + SPY comparison:** also 5 trades and 4 winners. The SMH filter **did not eliminate any additional days over the SPY filter in this month**.

## 12-month research status

Original COHR-only 12-month baseline through Nov 27: **115 trades, 40 wins, 34.8%**, gross simulated price-return sum +21.29% to +35.74%.

COHR+SPY-green (first 5m candle) 12-month confirmed from previous cross-check: **69 trades, 25 wins, 36.2%**, gross +18.09% to +24.26%.

The **COHR+SPY+SMH 12-month** filtered outcome cannot be stated until every monthly SMH five-minute export is available. The previous GitHub repository did not have historic SMH five-minute bars. Read-only IBKR ResearchBridge exports are queued separately for Dec 2025 through Nov 27 2026; Nov 2026 has returned SUCCESS. NEVER assume missing SMH candles mean red.

[Read-only, reproducible historical backtest](spy_smh_green_filter.py) computes COHR+SPY+SMH by month once monthly SMH exports are available. Data is IBKR 5-minute OHLC; selected COHR 1-minute audits reduce intrabar sequencing ambiguity on some sessions.

Data: [COHR November 5m](../37-three_candle/data/ibkr_bridge/research-1795805412345/COHR_2026-11-01_2026-11-27_5min_UTC.csv) · [SPY November 5m](../37-three_candle/data/ibkr_bridge/research-1796031730001/SPY_2026-11-01_2026-11-27_5min_UTC.csv) · [SMH November 5m](../37-three_candle/data/ibkr_bridge/research-1796032600000/SMH_2026-11-01_2026-11-27_5min_UTC.csv).

## Limitations

- Returns are **uncompounded sums of stock percentage returns**, not account returns; spread, slippage, commission and fees omitted.
- OHLC path uncertainty can materially change results with tight stops and 0.2% trailing.
- Study is COHR only, selected retrospective rules and November sample is very small. Five trades do **not** establish an 80% forward win probability.
- With only 25% capital allocated, a +2% COHR price move corresponds to about +0.5% account value before costs, not a 2% daily account gain.
