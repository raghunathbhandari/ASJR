# Live scan history — permanent research data

**Temporary scanner-only mode (1 December 2026):** Sector ETF and historical OHLCV calls have been disabled in `live_scan_collector.py`. The existing DDB cycle requests only the eight IBKR market scanner codes, and archives per-code statuses **even when every code returns zero rows**. This does not alter previously committed sector candles or historical files.

Collector: [live_scan_collector.py](../../live_scan_collector.py). Uses the existing Chakra five-minute DDB cycle and connected IBKR app. No orders or new scheduler. Historical files in `data/` remain untouched. Permanent retention; manual deletion only.

Each ET calendar date contains one immutable folder per attempted scanner interval, e.g. `2026-12-01/1130_ET/`. New files:

- `ibkr_scan_results.csv` — one row per returned ticker, including native rank, conId, exchange, scan code, actual request/response time, and status. Empty file (header only) if there are no tickers.
- `scan_rounds.jsonl` — the scanner catalogue status and **individual SUCCESS / EMPTY / ERROR / TIMEOUT / SKIPPED_BUDGET_OR_LATE** details for all eight codes, including row counts and any IBKR error messages.
- `errors.log` — each non-success status and detailed errors.
- `scanner_parameters.xml` — IBKR's live scanner-code catalogue, when available; stored once per session.

**No new `sector_5m.csv` files** are produced in scanner-only mode. Older folders retain their previously archived sector files unchanged.

Scanner codes: `MOST_ACTIVE`, `HOT_BY_VOLUME`, `TOP_PERC_GAIN`, `TOP_PERC_LOSE`, `HIGH_OPEN_GAP`, `LOW_OPEN_GAP`, `TOP_OPEN_PERC_GAIN`, `TOP_OPEN_PERC_LOSE`. Up to 50 unfiltered IBKR-native rows per code; requests are batched in groups of three.

Scanner collection is attempted every DDB cycle, including premarket, regular, after-hours, overnight, weekends and holidays. Results outside regular trading hours can be empty or stale. Interval folder names use the DDB cycle-start time, **not necessarily the actual scanner request time**. Request and receipt timestamps in the CSV and JSONL establish the true times. All operational timestamps include UK and/or UTC offsets; session folder names use ET.

Each completed collection now prints a compact `HOTSECTOR ARCHIVE | ... | scans=N | issues=M | codes=MOST_ACTIVE=SUCCESS:50,...` line to bot stdout. When no scanner tickers arrive, the code-status log is still archived (instead of only printing `NO_DATA`). Failed pushes are queued for retry.

Local spool: `/root/trading/ASJR_research_logs/hot_sector/live_scan_history/rounds/`. Git publication uses a separate bare repository and attempts a fast-forward-only push. Old research bundles are immutable. Actual VPS deployment requires syncing the changed code **and restarting/reloading the running process safely**, because the Python import is cached. A GitHub commit alone does not update an already-running bot. Validate callback results and Git publication before relying on the archive.
