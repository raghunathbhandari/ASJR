# 02 — Data collection, coverage and storage

## IBKR
Paper Gateway default 127.0.0.1:4002, live ID 182, recovery ID 184. Standalone historical preview ID 183 normally off. ib_insync 0.9.86. Real-time Level 1 entitlements needed; paper mode alone does not guarantee real-time data. Operator reported NYSE A/B, NASDAQ C and CME subscriptions plus IEX L2; actual entitlement must be checked if errors recur. Last + BidAsk, not full MBO or exchange-certified aggressor flags. Exchange and trade conditions preserved in raw ticks.

Official starting points: https://www.interactivebrokers.com/campus/ibkr-api-page/twsapi-doc/ and https://www.interactivebrokers.com/en/trading/us-overnight-trading.php .

## Stock recovery
D0 missing completed minutes: first captured day, beginning 09:30 ET or earlier if premarket live capture exists; until latest captured minute. Only missing minutes stored in candle_backfill. No guarantee of complete partial live minutes or edges. Regular OHLCV request serial, 1 D or 3600 S, retry five minutes. Reference schedule requests ten calendar days metadata only to find actual prior RTH session (D-1); no routine D-2 market-data download.
D-1 RTH, D-1 pre/post, D-1 true overnight, D0 true overnight and premarket supplied by referencefill. True overnight uses copy of qualified stock contract with exchange OVERNIGHT, nominal 20:00–03:50 ET (Sunday earlier request); SMART pre 04:00–09:30, RTH 09:30–16:00, post through 20:00. Ten-minute gap is not fabricated. D-1 RTH early close from broker schedule. Historical window nonempty response is not proof of completeness. OVH/OVL withheld until required windows returned. Regular reference and D0 candles merged, live bucket takes precedence in display.

## Futures recovery
MES/MNQ dated CME contract, 0.25 point tick, nearest unexpired quarterly contract, expiry/conId in private database. Last two broker-scheduled sessions of minute OHLCV (useRTH=False). Trade date rolls at 18 ET; broker schedule controls actual downloads, not assumed weekend sessions. Future windows advance to last returned minute; interior gaps may remain. Separate targeted RTH repair when 390 official minute bars not present. Equity OVERNIGHT route never used. CME full-session and equity-style RTH references are deliberately separate.

## Historical ticks (both instruments)
Only missing whole minutes with OHLCV are candidates, no synthetic delta; stock D0 gaps, futures latest available CME date, including before first live print if OHLCV exists. 5-minute windows, 1000 ticks per request, TRADES and BID_ASK, globally paced ≥25s, retry empty/error after 300s. Preserve identical real prints within same second; persist page/cursor atomically. Both streams must reach boundary before derived minute payload published. Strictly earlier quote within 2s; same-second order unknown. Recovered official candle OHLCV remains authoritative for those minutes; recovered tick quantities may differ because filtered data. Live minute takes precedence, no double count. Empty tail windows can remain pending, no promise of full-session reconstruction or ETA. Prior-day ticks not routinely fetched.

## Private paths and tables
Runtime /root/trading/ASJR_OrderFlow_runtime/live:
- ticks.sqlite (WAL): ticks, candle_backfill, reference_sessions, reference_bars, reference_windows, gap_tick_jobs, gap_ticks, gap_tick_minutes, gap_tick_built, future_contracts, future_bars, future_windows, future_fixed_levels.
- TodayWatchlist.csv: ticker,enabled,futures (0/1); old ticker-only or ticker,enabled formats migrated on edit. Seed from tracked CSV only if missing.
- Root runtime orderflow.log, gateway.log; isolated demo/ and history/ directories.
Raw ticks include run_id, symbol/storage key, API/receipt timestamps, price/size, bid/ask sizes, side, exchange/conditions. Restart replays current stored flow, disabled history view is best effort; not a general date browser. Expired futures rows retained under old conId but no expiry-history selector yet.

## Retention (agreed design, NOT implemented)
30 calendar days raw trades and quotes; permanent minute OHLCV, footprint rows, and daily VP/POC/VAH/VAL. Higher TF from minute. Prefer separate live/history DB plus compressed private archive. Weekend aggregate and verify, archive and verify restore, only then prune raw and reclaim safely. Monitor disk size first. Do not run deletes, VACUUM, uploads or cleanup against this database without explicit implementation/validation and authorization. The separate Git DataLake cleanup is not permission to prune this runtime.
