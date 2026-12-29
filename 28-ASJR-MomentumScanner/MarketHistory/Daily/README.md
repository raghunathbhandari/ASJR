# Shared daily market history

The Market View worker creates one reusable UTF-8 CSV per ticker in the local ASJR settings directory (SPY, QQQ, DIA, IWM, 11 SPDR sector ETFs and SMH/IGV):

`%LOCALAPPDATA%/ASJR/MomentumScanner/MarketHistory/Daily/SPY.csv`
`%LOCALAPPDATA%/ASJR/MomentumScanner/MarketHistory/Daily/QQQ.csv`

Schema:

```csv
Date,Open,High,Low,Close,AdjClose,Volume,Dividends,StockSplits
```

Date uses YYYY-MM-DD (US exchange session date). Prices are daily USD OHLC from Yahoo Finance, AdjClose is the provider's adjusted close, and Volume is the provider's reported volume. Corporate-action fields may be blank when unavailable. No fabricated rows are included. Calculations only use completed sessions and exclude the current US date.

Initial data covers approximately 10 years. The worker refreshes with a ten-day overlap; adjustment restatements or new corporate actions trigger a full-window refresh to avoid mixing adjustment bases. Cache writes use a temporary file and replacement. Data is not automatically committed or uploaded.

Set `ASJR_MARKET_HISTORY_DIR` before starting the scanner to share a different directory across applications or use an authorized Git-backed data directory. The data source's redistribution rights must be verified before committing third-party data to this public repository. The repository contains this documented schema and the loader; no real historical price rows have been published by this change.

Run `python market_overview.py --self-test` from the scanner project for offline CSV, calendar and streak checks.

## Reuse outside Momentum Scanner

For Windows, select the same permitted shared location before launching any consuming application:

```powershell
$env:ASJR_MARKET_HISTORY_DIR = "D:\\ASJR-Data\\MarketHistory\\Daily"
```

This setting applies to the scanner's Market View worker. Other ASJR applications may read the same CSV schema, but must explicitly use that directory; there is no automatic integration with ASJR_SharedData or the VPS. For analysis from Python, import the local `market_overview.py` loader/functions, or read CSV using a standard reader. The CLI can refresh and emit JSON for a specified US as-of date: `python market_overview.py --as-of YYYY-MM-DD --history-dir <directory>`. It may make Yahoo requests; use `--self-test` for offline checks. Earlier as-of dates with later cached rows are served without truncating the CSV. Use one writer at a time and keep immutable authorized snapshots for repeatable studies.

Use Close for raw close-to-close price changes and AdjClose for the existing total-return-like historical seasonality/streak calculations; do not assume unadjusted OHLC is on the same basis as AdjClose. The dataset does not guarantee ten complete years or every market session, and the provider may revise adjustments. Record the source, retrieval date, covered interval and missing sessions in derived results; do not infer intraday trades or order flow from daily candles. SPY and QQQ are maintained as long-history CSVs; all other Market View tickers also persist daily OHLCV in the same schema (initially about 20 calendar days, then accumulated).

See [AI handover](../../AI_HANDOVER.md) and [Learning](../../LEARNING.md) for implementation status and statistical limitations. Windows/live retrieval is pending owner validation; [offline CI](https://github.com/raghunathbhandari/ASJR/actions/runs/52089235164) passed at the last tested application-source commit.

A covered recent cache can skip provider retrieval. Missing recent dates are fetched with overlap; known internal session gaps are checked against available SPY/QQQ dates and repaired in a bounded window when the adjustment basis agrees. The first fetch of other market/sector ETFs is approximately 20 calendar days; accumulated rows remain available. Corporate-action or adjustment changes may still require a full refresh. No actual vendor candles are bundled.

Latest cache-first application-source commit `71ca0496b89ab2a7457b0bc09a7869cefe38ea25`: [Windows CI run 52095921596](https://github.com/raghunathbhandari/ASJR/actions/runs/52095921596) passed Release build (0 warnings/errors), C# cache/restart/gap tests and offline Python incremental CSV tests. Live data and scan timing are still pending paper/Windows validation.
