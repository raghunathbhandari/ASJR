# COHR + SPY Green + ASJR Square-of-9 Dynamic H Touch — 12-month backtest

**Status: FULL MATCHED 12-MONTH REPLAY VERIFIED (through Friday, November 27, 2026).** Researched November 30, 2026. No simulated entry for November 30, because the US market had not opened.

## Specification

Frozen reference strategy: [`Rudra-FirstGreenEntry`](README.md), first 09:30–09:35 ET regular-session five-minute COHR candle green (`Close > Open`); long from reference candle Close; 1% initial stop, on +2% arm 0.2% trailing from highest reached, flatten at actual regular-session close, including the Dec 24 2025 / Nov 27 2026 13:00 ET early closes.

Added filters examined independently and jointly:

1. **SPY first 09:30–09:35 ET 5-minute candle is green** (`SPY Close > SPY Open`). This is known at the COHR entry time. Do **not** substitute SPY's eventually green daily candle (look-ahead bias).
2. **COHR opening 5-minute candle low-to-high range touches any ASJR Square of 9 Dynamic H horizontal line.** Exact indicator source: [`Gann Ideas/ASJR_Gann_Ideas_V15.pine`](../27-Gann%20Ideas/ASJR_Gann_Ideas_V15.pine). Settings for this test: chart/source 5m, pivotLen=3, Dynamic H enabled, Auto angle spacing = 45°, 80 intervals per side, tick round $0.01.
3. Level formula is `(sqrt(last_confirmed_swing_high) + k * 0.25)^2` with positive root and integer k. The reference swing high uses `ta.pivothigh(high,3,3)` with a previous completed-source-bar offset `[1]`. To avoid historical hindsight, each entry is matched against the **last swing high confirmed before its 09:30–09:35 candle**, not the anchor of a later-rendered Gann line extending left across history.
4. Main case computes confirmed pivots from **regular-session-only** COHR 5m bars. A sensitivity check using COHR's extended-hours (04:00–20:00) high pivots gives different results; your TradingView extended-hours chart/source setting therefore matters. Pine `ta.pivothigh` tie handling is approximated for equal highs.

## Full 12-month result summary

| Filter conditions | Trades | Winning trades | Win rate | Gross summed price-return % |
|---|---:|---:|---:|---:|
| COHR first 5m green — original baseline | 115 | 40 | 34.8% | +21.29% to +35.74% |
| COHR first 5m green + SPY first 5m green | 69 | 25 | 36.2% | +18.09% to +24.26% |
| COHR first 5m green + Gann Dynamic H touch (RTH chart) | 96 | 35 | 36.5% | +21.16% to +35.61% |
| **COHR green + SPY green + Dynamic H touch (RTH chart)** | **60** | **22** | **36.7%** | **+15.41% to +21.58%** |
| COHR green + SPY green + Dynamic H touch (extended-hours chart) | 60 | 20 | 33.3% | +7.48% to +13.65% |

### Month-wise result for ALL THREE filters, RTH Gann anchor

| Month | COHR green days | SPY green of those | Gann touched of those | Trades (all 3) | Wins | Win rate | Gross trade return sum |
|---|---:|---:|---:|---:|---:|---:|---:|
| 2025-12 | 8 | 4 | 6 | 3 | 1 | 33.3% | +0.69% to +1.18% |
| 2026-01 | 12 | 10 | 9 | 8 | 2 | 25.0% | −1.54% to −1.54% |
| 2026-02 | 9 | 5 | 8 | 5 | 2 | 40.0% | +2.63% to +2.69% |
| 2026-03 | 13 | 6 | 9 | 4 | 0 | 0.0% | −4.00% to −4.00% |
| 2026-04 | 15 | 6 | 13 | 5 | 1 | 20.0% | −2.19% to −2.19% |
| 2026-05 | 9 | 5 | 9 | 5 | 2 | 40.0% | +1.62% to +2.03% |
| 2026-06 | 6 | 5 | 6 | 5 | 3 | 60.0% | +5.64% to +6.90% |
| 2026-07 | 11 | 11 | 10 | 10 | 4 | 40.0% | +3.48% to +4.43% |
| 2026-08 | 10 | 5 | 8 | 4 | 1 | 25.0% | −1.14% to +0.52% |
| 2026-09 | 11 | 3 | 8 | 2 | 0 | 0.0% | −2.00% to −2.00% |
| 2026-10 | 4 | 4 | 4 | 4 | 2 | 50.0% | +1.97% to +1.99% |
| 2026-11 (through 27th) | 7 | 5 | 6 | 5 | 4 | 80.0% | +10.26% to +11.56% |
| **Total** | **115** | **69** | **96** | **60** | **22** | **36.7%** | **+15.41% to +21.58%** |

## Interpretation

- The generic Gann touch is not selective: **96 of 115 (83.5%)** first-green opening candles already touched a Dynamic H price line. A wick crossing **any** 45-degree level need not indicate a supportive bounce or a sustained breakout.
- Adding SPY green improved historical win rate from 34.8% to **36.2%**; adding Gann touch on top of SPY improved it only from 36.2% to **36.7%** (0.4 percentage points). This difference is too small to support a reliable edge.
- The 9 SPY-green trades removed by the Gann touch filter included 3 winners. Gross summed returns dropped from **+18.09% to +24.26%** to **+15.41% to +21.58%** with fewer trades. A lower total alone isn't proof of lower risk; compare equal-size risk, account equity, drawdown, implementation costs and out-of-sample results.
- There are **4 profitable November 2026 trades out of 5 qualifying** (+10.26% to +11.56% summed gross), but November is a partial month and performance did not hold consistently in March, April, August or September.
- **Chart setting sensitivity:** RTH vs 04:00–20:00 confirmed swing highs produced 36.7% vs 33.3% win rate. A new test on 15m Dynamic H source levels, or touch *from below and close above* vs simple wick overlap, must be specified and evaluated separately.

## Data evidence and reproducibility

- COHR IBKR Gateway 5m monthly exports: [December 2025](../37-three_candle/data/ibkr_bridge/research-1796026023000/COHR_2025-12-01_2025-12-31_5min_UTC.csv) through [October 2026](../37-three_candle/data/ibkr_bridge/research-1796026023010/COHR_2026-10-01_2026-10-31_5min_UTC.csv), plus [November 2–27](../37-three_candle/data/ibkr_bridge/research-1795805412345/COHR_2026-11-01_2026-11-27_5min_UTC.csv).
- SPY historical 5m: [`Backtesting/BacktestData/IBKR/MarketData/5m/SPY_5m.csv`](../23-Backtesting/BacktestData/IBKR/MarketData/5m/SPY_5m.csv) plus successful IBKR bridge October job [`research-1796031730000`](../34-RudraScanner/ResearchBridge/results/research-1796031730000.json) and November job [`research-1796031730001`](../34-RudraScanner/ResearchBridge/results/research-1796031730001.json). All eligible COHR entry dates have a matching SPY 09:30 ET 5m candle: **0 unmatched**.
- [Reproducible read-only Python runner](spy_gann_dynamic_h_filter.py) and [original V1 replay engine](backtest.py). Script is committed for local or future VPS replay; calculations above were performed from the linked repository data in the research session, not from an independently audited tick-replay engine.

## Limitations

- No spread, commission, slippage, partial fills, borrow or market impact included. All returns are **un-compounded sums of unleveraged share-price percentages**, not account net P/L.
- A five-minute candle does not reveal whether an initial stop or a +2% trigger fired first on the exact intra-candle path; figures show the conservative/optimistic OHLC path envelope and are **not guaranteed mathematical bounds on real fills**.
- The study tests one stock, and rules were selected retrospectively. The small 36.2% vs 36.7% win-rate difference could be noise; test additional symbols and time periods without further retrospective tuning before attributing predictive value to the Gann touch.
- The report assumes SPY/COHR same 09:30 ET bar and RTH-only confirmed 5m source. An actual TradingView chart with extended hours, a 15-minute Gann source, or future-updated horizontal lines can differ materially.
