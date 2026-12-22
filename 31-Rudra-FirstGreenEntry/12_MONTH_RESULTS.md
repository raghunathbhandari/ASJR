# Rudra-FirstGreenEntry — 12-month COHR backtest results

**Complete 12-calendar-month replay (December 2025 through November 2026, with Nov 30 not yet included).** Verified source data: IBKR COHR 5-minute candle exports, Nov 2026 augmented by selective 1-minute audits. Every monthly export returned `status: SUCCESS` through the GitHub ResearchBridge. All month-level RTH-session day counts matched the expected full-session bar counts; early closes were accounted for in December 2025 and November 2026.

### Frozen strategy

1. NY regular-session first 09:30–09:35 ET 5-minute candle green (`close > open`); otherwise no trade.
2. One long entry per qualifying day at the 09:35 closing-price **reference** (actual fill may differ).
3. Initial protective stop at entry × 0.99 (−1%).
4. When favorable traded price first touches entry × 1.02 (+2%), **activate** a high-watermark stop 0.2% below the highest achieved price; there is **no fixed +2% take-profit**.
5. Flatten any open trade at the end of the actual regular session.
6. Simulate two continuous OHLC path orderings, O–H–L–C and O–L–H–C; report lowest and highest estimated outcomes.

| Month | Total possible trades | Win rate | Gain/Loss |
|---|---:|---:|---:|
| 2025-12 | 8 | 25.0% | −1.40% to −0.90% |
| 2026-01 | 12 | 41.7% | +6.17% to +7.69% |
| 2026-02 | 9 | 33.3% | +1.56% to +6.72% |
| 2026-03 | 13 | 30.8% | −0.21% |
| 2026-04 | 15 | 26.7% | −2.76% |
| 2026-05 | 9 | 33.3% | +0.94% to +1.36% |
| 2026-06 | 6 | 50.0% | +4.64% to +5.90% |
| 2026-07 | 11 | 36.4% | +2.48% to +3.43% |
| 2026-08 | 10 | 20.0% | −3.78% to −1.96% |
| 2026-09 | 11 | 36.4% | +3.40% to +4.90% |
| 2026-10 | 4 | 50.0% | +1.97% to +1.99% |
| 2026-11 (through Nov 27) | 7 | 57.1% | +8.26% to +9.56% |
| **Total** | **115** | **34.8%** | **+21.29% to +35.74%** |

**Year summary:** 115 qualifying trades, 40 positive trades, 75 negative trades, 8 positive months, 4 negative months. 250 complete trading sessions counted (December 2025–November 27, 2026).

### Data sources

- 2025-12: [IBKR five-minute COHR export](../37-three_candle/data/ibkr_bridge/research-1796026023000/COHR_2025-12-01_2025-12-31_5min_UTC.csv)
- 2026-01: [IBKR five-minute COHR export](../37-three_candle/data/ibkr_bridge/research-1796026023001/COHR_2026-01-01_2026-01-31_5min_UTC.csv)
- 2026-02: [IBKR five-minute COHR export](../37-three_candle/data/ibkr_bridge/research-1796026023002/COHR_2026-02-01_2026-02-28_5min_UTC.csv)
- 2026-03: [IBKR five-minute COHR export](../37-three_candle/data/ibkr_bridge/research-1796026023003/COHR_2026-03-01_2026-03-31_5min_UTC.csv)
- 2026-04: [IBKR five-minute COHR export](../37-three_candle/data/ibkr_bridge/research-1796026023004/COHR_2026-04-01_2026-04-30_5min_UTC.csv)
- 2026-05: [IBKR five-minute COHR export](../37-three_candle/data/ibkr_bridge/research-1796026023005/COHR_2026-05-01_2026-05-31_5min_UTC.csv)
- 2026-06: [IBKR five-minute COHR export](../37-three_candle/data/ibkr_bridge/research-1796026023006/COHR_2026-06-01_2026-06-30_5min_UTC.csv)
- 2026-07: [IBKR five-minute COHR export](../37-three_candle/data/ibkr_bridge/research-1796026023007/COHR_2026-07-01_2026-07-31_5min_UTC.csv)
- 2026-08: [IBKR five-minute COHR export](../37-three_candle/data/ibkr_bridge/research-1796026023008/COHR_2026-08-01_2026-08-31_5min_UTC.csv)
- 2026-09: [IBKR five-minute COHR export](../37-three_candle/data/ibkr_bridge/research-1796026023009/COHR_2026-09-01_2026-09-30_5min_UTC.csv)
- 2026-10: [IBKR five-minute COHR export](../37-three_candle/data/ibkr_bridge/research-1796026023010/COHR_2026-10-01_2026-10-31_5min_UTC.csv)
- Nov 2026: [7-trade results ledger](NOVEMBER_2026_7_TRADES.csv), [original 5-minute export](../37-three_candle/data/ibkr_bridge/research-1795805412345/COHR_2026-11-01_2026-11-27_5min_UTC.csv) and [Nov 27 supplement](../37-three_candle/data/ibkr_bridge/research-1796022608127/COHR_2026-11-27_2026-11-30_5min_UTC.csv).

### Interpretation and limitations

- Each cell in Gain/Loss is the **arithmetic sum of simulated price-percentage returns across qualifying trades**, not compounded account equity return; account risk depends on actual allocation and position sizing.
- Entries are modelled at the fully completed five-minute **close**, which is only observable after the candle ends; fill latency, bid–ask spreads, commissions, exchange fees, market impact and overnight gaps are not modelled.
- A 0.2% trail is particularly sensitive to within-candle high/low ordering. The reported envelope relies on two plausible OHLC paths and **is not a mathematically guaranteed bound on real tick-level execution or stop-loss slippage**.
- The rules were chosen after the November 2026 exploration, so the sample includes in-sample selection and retrospective research bias. Historical consistency is not evidence of a durable live edge.
- November 2026 is **partial** through Nov 27. November 30 must be added after the US RTH session is complete.
- No live trading or order placement was performed. [Monthly report script](monthly_report.py), [strategy rules](README.md), [coverage audit](12_MONTH_DATA_AUDIT.md).
