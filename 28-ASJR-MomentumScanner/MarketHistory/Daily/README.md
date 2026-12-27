# Shared daily market history

The Market View worker creates one reusable UTF-8 CSV per ticker in the local ASJR settings directory:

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
