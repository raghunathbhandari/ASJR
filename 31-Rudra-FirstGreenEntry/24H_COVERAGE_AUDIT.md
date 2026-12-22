# COHR 12-month 5-minute data audit: 24-hour vs extended-hours

**Completed 30 November 2026 before the regular US session.** This is a repo-data coverage audit, not a claim that 24-hour historical bars have been acquired.

### What was checked

- The 11 monthly COHR 5-minute exports fetched with IBKR Gateway 4002 `Stock('COHR','SMART','USD')`, `whatToShow='TRADES'`, `useRTH=False`, plus November 2–27 already stored.
- Convert UTC bar timestamps to **America/New_York**, check first 09:30 ET RTH candle and all subsequent five-minute intervals to 16:00 ET (early-close exceptions on 24 Dec 2025 and 27 Nov 2026: 13:00 ET).
- Inspect 04:00–09:30 premarket, 16:00–20:00 postmarket, and 20:00–04:00 directed overnight separately. Calendar coverage includes trading days; exchange holidays have no RTH candle.

| Month | Checked RTH sessions | 5-minute RTH bars | Ordinary extended hours | 20:00–04:00 ET overnight bars in SMART export |
|---|---:|---|---|---:|
| 2025-12 | 22 | Complete | Partial early premarket | 0 |
| 2026-01 | 20 | Complete | Partial early premarket | 0 |
| 2026-02 | 19 | Complete | Partial early premarket | 0 |
| 2026-03 | 22 | Complete | Small early premarket gaps | 0 |
| 2026-04 | 21 | Complete | Complete 04:00–20:00 ET | 0 |
| 2026-05 | 20 | Complete | Complete 04:00–20:00 ET | 0 |
| 2026-06 | 21 | Complete | Complete 04:00–20:00 ET | 0 |
| 2026-07 | 22 | Complete | Complete 04:00–20:00 ET | 0 |
| 2026-08 | 21 | Complete | Complete 04:00–20:00 ET | 0 |
| 2026-09 | 21 | Complete | Complete 04:00–20:00 ET | 0 |
| 2026-10 | 22 | Complete | Complete 04:00–20:00 ET | 0 |
| 2026-11 | 19 | Complete through 27 Nov | 04:00 onward, early-close 27 Nov | 0 |

**Totals: 250 complete regular-session trading days, no missing RTH five-minute intervals detected.** The SMART-source monthly exports include available bars from approximately 04:00 to 20:00 ET. Some earlier premarket slots are absent in December–March, possibly because no qualifying trades occurred or the feed did not supply bars; absence does **not** prove that trades happened and were lost.

**Overnight remains missing in all 12 source months.** The existing gateway downloader's `useRTH=False` requests return outside-RTH **SMART** data but not the separate IBKR overnight directed venue's history. This is not a complete 24h US equities dataset. A 24h continuous timeline is not necessarily valid across weekends/market holidays or minutes with no trades.

### Overnight collection diagnostic

- IBKR describes a separate `OVERNIGHT` directed stock venue. Market overnight session is normally 20:00–03:50 ET on Sunday through Friday (not a full 24 hours of continuously available trades).
- To determine whether five-minute **historical** COHR bars can actually be retrieved on the user's Gateway/account, an isolated [read-only probe](overnight_data_probe.py) has been committed. It does not alter the working bridge, place orders, or modify existing datasets.
- Run on the VPS after pulling the repository: `python Rudra-FirstGreenEntry/overnight_data_probe.py --date 2026-11-25`. Optionally retry with `--venue IBEOS` only if the directed contract is supported.
- **Probe was not executed from this chat.** The GitHub connector can write repository code and queue approved research jobs, but the current VPS ResearchBridge does not allow this new operation and there is no direct VPS-shell tool. A successful `ibkr_range_download` on SMART would only duplicate 04:00–20:00 and cannot fill the overnight gap.
- If historical directed-overnight data is available, export to a separate timestamped source and audit actual returned timestamps/volume before merging; do not synthesize missing five-minute candles. If not available, a specialised historical overnight provider is required.

### Strategy consequence

Frozen [Rudra-FirstGreenEntry](README.md) enters at the **regular-session 09:35 ET first-green candle close**, and closes by the **regular-session close**. Its [12-month backtest](12_MONTH_RESULTS.md) only consumes complete RTH bars, so adding overnight price history does not alter the existing entry/exit results **unless the strategy rules are intentionally changed**.

Under no circumstances should the absence of overnight candles be treated as a 0% return, a flat-price candle, or an execution fill. Past 12-month results use gross hypothetical share-price returns, not an account-equity backtest.

### References

- IBKR historical outside-RTH API: https://www.interactivebrokers.com/support/faq/content/download-historical-data-outside-regular-71888963
- IBKR Overnight trading venue, hours and directed market data: https://www.interactivebrokers.com/support/faq/content/overnight-trading-session-455082053
