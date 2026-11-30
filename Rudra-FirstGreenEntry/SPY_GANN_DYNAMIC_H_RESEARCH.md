# Rudra-FirstGreenEntry: SPY green + ASJR Gann Dynamic H touch — initial research

**Research date:** 30 November 2026 (UK). **Status:** PRELIMINARY matched-data comparison; missing SPY October/November 2026 exports are being retrieved via read-only VPS bridge. **No live trading.**

## Specification, fixed before evaluation

- Stock: COHR, 5-minute regular US session.
- Entry: first 09:30–09:35 ET candle GREEN (Close > Open), buy at its reference Close at 09:35 ET.
- SPY filter: *same 09:30–09:35 ET 5-minute bar* GREEN. Never use the closing outcome of the whole session at 09:35.
- Gann filter: the COHR **first 5-minute candle's wick/range** encompasses at least one level of **Gann Ideas/ASJR_Gann_Ideas_V15.pine**: *Square of 9 Dynamic H*. Settings: Chart=5-minute, pivotLen=3 confirmed left/right bars, automatic angle density=45 degrees, source=5-minute.
- Pine formula: `swingHigh = request.security(..., f_lastSwingHigh(3), lookahead=barmerge.lookahead_on)`; `f_lastSwingHigh(3)` uses `ta.valuewhen(not na(ta.pivothigh(high,3,3)), ph,0)[1]`, so historical simulation uses the last **previously confirmed** high, not a later hindsight swing high.
- Levels: `(sqrt(swingHigh) + k * 0.25)^2`, integers k between -80 and +80, positive root only, rounded to the assumed $0.01 tick. Touch: candle Low ≤ level ≤ candle High.
- The indicator's historical drawn lines extend left from the **latest** anchor; touching a line visible on an old candle is **not necessarily a level known at that historical time**. This replay uses time-causal anchors, approximating TradingView pivot equal-high tie behaviour.
- Historical chart session assumption: Regular trading hours only (RTH) when calculating the 5m confirmed swing high. A sensitivity case includes 04:00–20:00 extended-hours bars; it produces **materially different** results.
- Exits unchanged: initial price stop -1%; on reaching +2% activate 0.2% trailing stop; no fixed TP; end-of-RTH flatten. Two possible continuous OHLC intrabar sequences; no trading costs.
- Early session close in simulation: 2025-12-24 and 2026-11-27 at 13:00 ET.

## Preliminary *like-for-like* results — SPY source only through 2 Oct 2026

The local existing full-year SPY 5m CSV `Backtesting/BacktestData/IBKR/MarketData/5m/SPY_5m.csv` ends **2 October 2026**, so 10 otherwise eligible COHR green-signal dates between 8 Oct and 27 Nov have no matching SPY first bar in the existing repository dataset. Do not score these as SPY red and do not claim full 12-month filtered coverage yet.

| Conditions | Trades | Winners | Win rate | Sum gross trade returns (not account P/L) |
|---|---:|---:|---:|---:|
| COHR first 5m green, **all COHR dates** | 115 | 40 | 34.8% | +21.29% to +35.74% |
| COHR first 5m green, **only SPY-covered dates** | 105 | 35 | 33.3% | +13.10% to +26.25% |
| + SPY first 5m green | 61 | 20 | 32.8% | +7.90% to +12.77% |
| + Dynamic H **RTH** line touch (SPY data available; regardless of SPY direction) | 87 | 30 | 34.5% | +11.97% to +25.12% |
| **All three: COHR green + SPY green + Dynamic H RTH touch** | **52** | **17** | **32.7%** | **+5.22% to +10.09%** |
| **All three, extended-hours Gann pivot anchor (sensitivity)** | **54** | **16** | **29.6%** | **−1.78% to +3.09%** |

Gann Dynamic H (RTH variant) touches 87/105 = **82.9%** of first-green candles in the matched sample. A generic “any level touched” test therefore acts as a broad filter; it does **not** show a winning edge beyond the baseline. The win-rate comparison must be made with the **same 105 SPY-covered days** (33.3% vs 32.7%), not against 115 all-history days.

Results represent a 5m OHLC path envelope, not exact tick-by-tick execution; a trailing stop activated intrabar is especially path-sensitive. Position sizing, spread, latency, commissions, and slippage are not modelled.

## Pending source exports for completing the 12-month comparison

- SPY October: `RudraScanner/ResearchBridge/requests/research-1796031730000.json` — already returned SUCCESS and uploaded `three_candle/data/ibkr_bridge/research-1796031730000/SPY_2026-10-01_2026-10-31_5min_UTC.csv`.
- SPY November 1–27: `RudraScanner/ResearchBridge/requests/research-1796031730001.json` — awaiting completion at this report snapshot.
- [Read-only reproducible Python study](spy_gann_dynamic_h_filter.py) merges these exports once available, checks complete COHR RTH sessions, and reports both RTH and extended-hours Gann pivot interpretations.
- [Original selected backtest](backtest.py), [12-month baseline](12_MONTH_RESULTS.md), [Gann V15 code](../Gann%20Ideas/ASJR_Gann_Ideas_V15.pine).

**Assessment:** The preliminary data do not support adding the naive “any Gann Dynamic H line touched” + SPY first-green filter as an edge enhancer. A more selective test (e.g. *support bounce* vs *resistance touch*) must be separately specified before comparing performance to avoid retrospective optimisation.
