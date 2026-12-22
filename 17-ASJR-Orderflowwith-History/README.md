# ASJR - Orderflowwith History

Standalone TradingView Pine Script v6 indicator for US equity charts. This folder is independent of the ASJR_OrderFlow_v1/v2 production services.

**Current release: V1.7 (19 December 2026, UK).**

- [V1.7 source](ASJR%20-%20Orderflowwith%20History%20V1.7.pine)
- [V1.6 source](ASJR%20-%20Orderflowwith%20History%20V1.6.pine)
- [V1.5 archive](ASJR%20-%20Orderflowwith%20History%20V1.5.pine)
- [Changelog](CHANGELOG.md)
- [Usage and validation guide](docs/V1.7.md)

## Install

1. Open a standard US equity 5-minute or 15-minute TradingView chart.
2. Enable Extended Hours if overnight levels are required.
3. Paste the full versioned source into a new Pine Editor indicator, save, and add to the chart. Remove the older indicator from the chart to avoid duplicate lines.
4. Validate the indicator on historical data and Bar Replay before using alerts.

## Release policy

Each functional correction or feature release gets a new version number in its filename, indicator title, short title, and legend. Create a separate source file and update the changelog and corresponding usage/validation documentation. Preserve older releases. Do not overwrite an older source to publish a new release, force-push main, or modify the live trading service as part of this standalone indicator release.

## Limitations

This is a chart-analysis indicator, not an executable strategy or verified order-flow feed. Chart bars are evaluated on close; BUY/SELL markers identify the first eligible RTH level touches, not trade fills or confirmed DLA entries. Volume profile and directional-volume split use one-minute OHLCV estimates, not exchange trade-by-trade data. Available history depends on the data feed and chart settings. No profitability claims are made.
