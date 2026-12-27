# ASJR – 2 Red / 2 Green (2R2G)

**Research V0.1 — 27 December 2026. Not validated for live execution.**

A standalone daily-candle backtest of the Backfoot concept presented by Shaikh Mursid Ali in the [Upsurge Club video](https://www.youtube.com/watch?v=-02ZRGQ-YNE). This is an independent research implementation, not the proprietary Dishayantra indicator.

- [Strategy rules and assumptions](STRATEGY.md)
- [Learning and next research](LEARNING.md)
- [SPY ten-year backtest results](RESULTS.md)
- [Machine-readable summary](results/summary.json)
- [Per-trade audit log](results/trades.csv)
- [Backtest engine](backtest.py) and [unit tests](test_backtest.py)

## Run from ASJR root

```bash
python 29-ASJR-2R2G/backtest.py
cd 29-ASJR-2R2G
python -m unittest -v
```

The default input is the existing Git file [SPY 4H IBKR data](../Backtesting/BacktestData/IBKR/MarketData/4h/SPY_4h.csv). It contains a decade of regular-session bars, aggregated into daily OHLCV by date. No new vendor data is downloaded or copied into the project. The script also accepts a local scanner daily CSV:

```powershell
python 29-ASJR-2R2G/backtest.py --source "$env:LOCALAPPDATA/ASJR/MomentumScanner/MarketHistory/Daily/SPY.csv" --output "29-ASJR-2R2G/results-local"
```

The scanner's ten-year Yahoo daily history is intentionally local and is not bundled in Git. This test uses committed IBKR history instead. All results are historical research, not orders or forecasts. No scanner, broker, or VPS files are modified.

## Intraday research

- [COHR October 2026 5-minute backtest](results/cohr_2026_10_5m/README.md) — 22 sessions, 1,716 candles, eight research variants.
- Run from ASJR root: `python 29-ASJR-2R2G/backtest_intraday.py`; tests: `python -m unittest discover -s 29-ASJR-2R2G -v`.
