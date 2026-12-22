# ASJR Quant — Seasonality

**Status:** V0.1 strategy scaffold; unvalidated. Historical descriptive research is available below (not an execution backtest).

## Objective

Test recurring monthly and weekly calendar effects without assuming they are guaranteed.

## Data requirements

Historical exchange-session dates and realised returns, plus market regime and calendar.

## Initial research rule

Group days 1–7, 8–14, 15–21, 22–28 and 29–31; calculate sample mean and positive-session frequency.

A WATCH flag is a research observation, not a trading order. No stop, target or execution model is implemented yet.

## Next backtest

Test the ASJR monthly hypothesis on independent periods, report sample sizes and account for holidays and multiple testing.

## Reference-based code preparation — 22 Dec 2026

The following is an ASJR implementation plan informed by the linked research and documentation. Examples are original, synthetic demonstrations (not copied author code, historical profits, or personalised expert recommendations). Author methods and our parameters are distinct. This section documents future research; it does not modify Python implementations or report new backtests.

### Research sources and expert principles

- Josef Lakonishok and Seymour Smidt, [Are Seasonal Anomalies Real? A Ninety-Year Perspective (1988)](https://academic.oup.com/rfs/article-abstract/1/4/403/1566965): long historical study of calendar effects near week, month, year and holiday transitions.
- John McConnell and Wei Xu, [Equity Returns at the Turn of the Month (2008)](https://rpc.cfainstitute.org/research/financial-analysts-journal/2008/equity-returns-at-the-turn-of-the-month): empirical turn-of-month return behaviour, not proof of deliberate market-maker coordination.
- Marcos López de Prado, [Advances in Financial Machine Learning (2018)](https://www.wiley.com/en-us/shop/general-finance-investments/advances-in-financial-machine-learning-p-9781119482086): protect against false discoveries when testing many calendar buckets or instruments.

### Suggested implementation

1. Aggregate verified regular-session OHLCV into daily closes using exchange-local dates and an official calendar. Define close-to-close or open-to-close returns in advance; these measure different effects. Control splits and missing sessions.
2. Test the ASJR five buckets: days 1–7, 8–14, 15–21, 22–28, 29–31. Separately test the academic turn-of-month grouping by trading-session offsets around month-end, not calendar dates. Store weekday, month, year and holiday labels.
3. Estimate sample count, mean, median, positive frequency and uncertainty by bucket. Predefine comparisons; use block or month-level resampling and account for multiple comparisons. Compare to unconditional daily returns and distinguish annual effects.
4. Test over many years and independent periods, with realistic next-session fills for any trading rule. Use seasonality as a contextual factor, not a standalone buy/sell guarantee.

**Synthetic example:** two W1 sessions return +1.0% and -0.2%; mean +0.4%, positive frequency 50%, n=2. Two samples are insufficient to establish an edge.

```python
from datetime import date
from statistics import mean
day = date(2026, 1, 5)
week = (day.day - 1) // 7 + 1
returns = [0.01, -0.002]
assert week == 1 and round(mean(returns)*100, 2) == 0.4
```

**Implementation examples:** [NYSE official calendar](https://www.nyse.com/trade/hours-calendars), [pandas return calculation](https://pandas.pydata.org/docs/reference/api/pandas.Series.pct_change.html).

**Research check:** bucket return and confidence intervals, sample counts (especially W5), time-period stability, after-cost return and comparison with market regime. One year of five-minute data is useful for workflow testing but too little to establish long-term seasonality.

## Run

```bash
python3 strategy.py
```

The output uses synthetic inputs and demonstrates the calculation only. No historical performance has been measured.

[Strategy index](../21-Documentation/ASJR-Quant-README.md) · [Python starter](strategy.py)

## Historical research — 22 December 2026

- [ASJR Seasonality Pattern Findings](ASJR_Seasonality_Pattern_Findings.md) — 3-month study of six Daily Top Watchlist stocks, SPY/QQQ and SMH/IGV/XLF.
- [Excel workbook](ASJR_Seasonality_Pattern_Findings.xlsx) — 662 daily OHLC observations, weekly candles, calendar effects, daily range and market/sector relationships.

The original Python starter remains synthetic; the new study uses public historical daily prices and does not establish a validated trading edge.
