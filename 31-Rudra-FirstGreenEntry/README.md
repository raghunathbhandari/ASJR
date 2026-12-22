# Rudra-FirstGreenEntry

**Status: historical research / V1, created 30 November 2026. No live orders or running bot.**

> **Current selected strategy:** On the first completed **green US regular-session 5-minute candle**, **BUY at its close**, use **initial stop −1%**, **arm a 0.2% high-watermark trailing stop after price reaches +2%**. The +2% level is a *trailing activation threshold*, **not a fixed take-profit or an automatic sale**.

## Frozen V1 rules — LONG only

| Step | Definition |
|---|---|
| Market | US listed shares; initially COHR |
| Session | NYSE/Nasdaq regular hours, **09:30–16:00 America/New_York** (13:00 ET on known early-close dates) |
| Signal | The first complete 09:30–09:35 ET **5-minute** candle must be green: **Close > Open**, strictly |
| No signal | Red (Close < Open) or doji (Close = Open): **skip the day** |
| Entry | **One long trade/day**, reference entry = first candle **close at 09:35 ET**, normally **14:35 UK** (but DST mismatch weeks can differ) |
| Initial risk | Stop at **entry × 0.99** (−1% of share-price entry, not automatically 1% of portfolio) |
| Activation | On post-entry trading at **entry × 1.02** (+2%), do **not** exit; activate the trail |
| Trail | **Highest price achieved since activation × 0.998** (0.2% behind high-water mark); the stop ratchets **up only** |
| End of session | Flat at the final regular-session bar **if neither initial stop nor trailing exit has executed** |
| Pending orders | No pending orders after the day; no re-entry, no pyramiding, no short |
| Price execution | Backtest assumes entry at exact 5-minute closing price; real order would be sent after confirmation and may fill differently |
| Alternative research | Fixed TP +1% or +2%, with and without initial −1% stop, is retained for comparison; not the current V1 exit |

### Exit example (entry $100)

- Initial protective stop **$99**.
- At **$102**, trailing becomes active; with $102 as the highest post-activation traded price the theoretical stop is **$101.796**.
- If the price rises to **$105**, trailing stop ratchets to **$104.79**.
- A subsequent decline may trigger the stop, potentially with slippage. Trailing orders **do not guarantee** that fill.
- **No fixed TP at +2%** in the selected strategy.

## Twelve-month test (December 2025–November 2026)

- [Monthly results and pending-data status](12_MONTH_RESULTS.md)
- [Data coverage audit and bridge download job IDs](12_MONTH_DATA_AUDIT.md)
- [24-hour coverage audit: regular/extended/overnight](24H_COVERAGE_AUDIT.md)
- [Read-only IBKR directed overnight 5m data availability probe](overnight_data_probe.py)
- [SPY green + Gann Dynamic H touch: matched-sample test and caveats](SPY_GANN_DYNAMIC_H_RESEARCH.md)
- [Read-only SPY/Gann opening filter backtest script](spy_gann_dynamic_h_filter.py)
- [SPY + semiconductor SMH + COHR first-green backtest (NO GANN)](SPY_SMH_FIRST_GREEN_RESEARCH.md)
- [Read-only no-Gann sector confirmation backtest script](spy_smh_green_filter.py)
- [Repeatable monthly backtest runner](monthly_report.py)

11 missing-month COHR 5-minute exports were requested from IBKR on 30 November 2026. **Do not treat queued data as completed.** November's result currently ends 27 November; December 2025 has been analysed separately.

## November 2026: latest COHR comparison

Period **2–27 November 2026**, **19 US trading sessions** (26 Nov Thanksgiving closure). First-candle test has **7 qualifying green days** and **12 skipped red/non-green days**. The early close on **27 Nov** ends at **13:00 ET**.

| Entry type | Total possible trades | Win rate | Gain/Loss |
|---|---:|---:|---:|
| First green 5m, TP +1%, no SL | 7 | 85.7% | +0.81% |
| First green 5m, TP +2%, no SL | 7 | 85.7% | +6.81% |
| First green 5m, TP +1%, SL −1% | 7 | 57.1% | +1.00% |
| First green 5m, TP +2%, SL −1% | 7 | 57.1% | +5.00% |
| **First green 5m, +2% trail activation, 0.2% trailing, initial SL −1%** | **7** | **57.1%** | **+8.26% to +9.56%*** |

**\*** The selected trailing result is an **intrabar path-sensitivity estimate**, not a broker-verified backtest or a guaranteed profit. Conservative/optimistic path choices within available 5-minute candles give a range; 1-minute candles disambiguate 13 and 19 Nov. Tick-level order flow can produce different fills. **All gains/losses shown are sums of trade percentage returns, not account-equity returns or compounded performance.** No fees, spreads, commissions, borrow, market impact, latency, or stop-order slippage have been charged. A hypothetical 1%-of-price stop may lose more than 1% on gaps/slippage.

### Source data

- [IBKR COHR 5m, older export](../37-three_candle/data/ibkr_bridge/research-1795805412345/COHR_2026-11-01_2026-11-27_5min_UTC.csv)
- [IBKR COHR 5m Nov 27 supplementation](../37-three_candle/data/ibkr_bridge/research-1796022608127/COHR_2026-11-27_2026-11-30_5min_UTC.csv)
- [IBKR COHR 1m 13 Nov](../37-three_candle/data/ibkr_bridge/research-1796023603113/COHR_2026-11-13_2026-11-13_1min_UTC.csv)
- [IBKR COHR 1m 19 Nov, from 18–20 Nov batch](../37-three_candle/data/ibkr_bridge/research-1796023881018/COHR_2026-11-18_2026-11-20_1min_UTC.csv)
- Other 1m audits exist for 5, 6, 11 and 24 Nov in the IBKR bridge archive.

See [November research and learning log](NOVEMBER_2026_LEARNINGS.md) for alternative entry experiments, individual trial explanations and risk lessons. [Seven-trade machine-readable results](NOVEMBER_2026_7_TRADES.csv) preserve the per-day entries and exit estimates.

## Reproduce and extend

A research-only [Python backtest](backtest.py) reads the **existing IBKR bridge CSV exports**; no data download, broker connection, write orders, bot restart, or VPS change. Run in the ASJR repository root:

~~~bash
python Rudra-FirstGreenEntry/backtest.py --ticker COHR --start 2026-11-02 --end 2026-11-27
~~~

The script models the exit price path under conservative and optimistic OHLC assumptions and prints the four-column comparison. It uses 1-minute history when a complete regular-session one-minute export exists for that day, otherwise 5-minute candles. Include **full-session 1-minute data for all qualifying green days** before making stronger claims. The reproducible engine and the earlier manually analysed headline ranges should be compared during validation; they are not proof of real execution.

**Next research:** run the frozen entry/exit rules unchanged on **September and October 2026** and other liquid stocks, then examine max drawdown, execution costs, and out-of-sample robustness. Do not optimize settings on the same 19-day sample and then claim independent validation.
