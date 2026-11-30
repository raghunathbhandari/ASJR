# Rudra-FirstGreenEntry — 12-month COHR monthly backtest

**Status: partial results as of 30 November 2026.** December 2025, January 2026 and November 2026 have been calculated from historical IBKR 5-minute data. The other 10 months have queued data download jobs and are **not yet calculated**. Never treat missing data as zero trades.

**Frozen strategy:** first 09:30–09:35 ET 5-minute candle green → entry at reference close → initial -1% stop → when +2% hit activate 0.2% below-peak trailing stop → flatten by RTH close.

| Entry type (month) | Total possible trades | Win rate | Gain/Loss |
|---|---:|---:|---:|
| 2025-12: Green 5m, +2% activation, 0.2% trail, SL -1% | 8 | 25.0% | −1.40% to −0.90% |
| 2026-01: Green 5m, +2% activation, 0.2% trail, SL -1% | 12 | 41.7% | +6.17% to +7.69% |
| 2026-02: Green 5m, +2% activation, 0.2% trail, SL -1% | — | — | Awaiting COHR 5m download |
| 2026-03: Green 5m, +2% activation, 0.2% trail, SL -1% | — | — | Awaiting COHR 5m download |
| 2026-04: Green 5m, +2% activation, 0.2% trail, SL -1% | — | — | Awaiting COHR 5m download |
| 2026-05: Green 5m, +2% activation, 0.2% trail, SL -1% | — | — | Awaiting COHR 5m download |
| 2026-06: Green 5m, +2% activation, 0.2% trail, SL -1% | — | — | Awaiting COHR 5m download |
| 2026-07: Green 5m, +2% activation, 0.2% trail, SL -1% | — | — | Awaiting COHR 5m download |
| 2026-08: Green 5m, +2% activation, 0.2% trail, SL -1% | — | — | Awaiting COHR 5m download |
| 2026-09: Green 5m, +2% activation, 0.2% trail, SL -1% | — | — | Awaiting COHR 5m download |
| 2026-10: Green 5m, +2% activation, 0.2% trail, SL -1% | — | — | Awaiting COHR 5m download |
| 2026-11 (through Nov 27): Green 5m, +2% activation, 0.2% trail, SL -1% | 7 | 57.1% | +8.26% to +9.56% |

## Data provenance

- December 2025: [IBKR December COHR 5m](../three_candle/data/ibkr_bridge/research-1796026023000/COHR_2025-12-01_2025-12-31_5min_UTC.csv). 22 full NY RTH sessions (Christmas Eve 13:00 ET close); 8 green; 2 positive, 6 initial stop-outs; OHLC path range −1.3959 to −0.9016 percentage points.
- January 2026: [IBKR January COHR 5m](../three_candle/data/ibkr_bridge/research-1796026023001/COHR_2026-01-01_2026-01-31_5min_UTC.csv). 20 complete RTH sessions; 12 green entries; 5 winners and 7 stops; intrabar-path returns +6.1672 to +7.6941 percentage points.
- November 2026: [previous seven-trade ledger](NOVEMBER_2026_7_TRADES.csv); 19 complete RTH sessions Nov 2–27 including Black Friday early close; 7 green; 4 wins and 3 stops.
- February–October 2026: downloads queued; [request ID listing](12_MONTH_DATA_AUDIT.md). Exports must succeed and be checked for coverage before reporting outcomes.
- Run [monthly_report.py](monthly_report.py) after exports are available to reproduce a monthly four-column table.

Numbers are historical hypothetical gross **sums of percentage price returns across trades**, not compounded account performance. One- or five-minute OHLC cannot fully determine event ordering within a candle. The reference close may differ from an executable entry, and slippage, spreads and commissions are excluded.
