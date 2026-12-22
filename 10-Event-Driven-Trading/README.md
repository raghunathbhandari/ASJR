# ASJR Quant — Event-Driven Trading

**Status:** V0.1 research scaffold; unvalidated; synthetic smoke example only.

## Objective

Study price reaction to timestamped news and corporate events, not the headline alone.

## Data requirements

Timestamped event, rating and freshness, prior monthly return, pre-event market structure, post-event reaction.

## Initial research rule

Flag fresh positive news at a base as a long watch; flag positive news near the top after a 25% monthly expansion for distribution risk.

A WATCH flag is a research observation, not a trading order. No stop, target or execution model is implemented yet.

## Next backtest

Validate event timing, official session data, DLA and actual fills; use the 25% threshold as a research hypothesis, not an established edge.

## Reference-based code preparation — 22 Dec 2026

The following is an ASJR implementation plan informed by the linked research and documentation. Examples are original, synthetic demonstrations (not copied author code, historical profits, or personalised expert recommendations). Author methods and our parameters are distinct. This section documents future research; it does not modify Python implementations or report new backtests.

### Research sources and expert principles

- A. Craig MacKinlay, [Event Studies in Economics and Finance (1997)](https://www.bu.edu/econ/files/2011/01/MacKinlay-1996-Event-Studies-in-Economics-and-Finance.pdf): event windows, estimation windows, abnormal returns and inferential caveats, with a worked research example.
- Victor Bernard and Jacob Thomas, [Post-Earnings-Announcement Drift: Delayed Price Response or Risk Premium? (1989)](https://ideas.repec.org/a/bla/joares/v27y1989ip1-36.html): study of post-earnings return drift; news responses are empirical, not guaranteed.
- John Bollinger, [official Bollinger Band rules](https://www.bollingerbands.com/bollinger-band-rules): price location alone does not prove reversal; use context and distinguish continuation from reversal.

### Suggested implementation

1. Store event source, UTC publication/first-known timestamp, original headline ID, ticker, type, rating, freshness, expected vs realised information if available, and revision/deduplication identifiers. Do not use later article timestamps as earlier signals. Corporate disclosures can be sourced from SEC or verified company releases.
2. Define an estimation window strictly before the event and event windows after it. Compute expected returns from a market/sector model (or explicitly use a simple market-adjusted baseline), abnormal return and cumulative abnormal return.
3. Freeze pre-event features: trailing monthly return, location relative to historical base/top, sector/index regime, relative strength, valuation and prior reaction. ASJR rule: positive fresh news at a base creates a watch; positive news at the top after >=25% monthly expansion raises distribution risk. The threshold is our hypothesis, not the papers' conclusion.
4. Classify the first post-event observable reaction using only completed bars, then require DLA before a simulated next-executable entry. Use price alerts for review, not automatic broker actions. Handle after-hours, trading halts, earnings gaps and competing news.

**Synthetic example:** stock +3%, benchmark +1% in the event window = +2 percentage points market-adjusted abnormal return. Separately, a prior +30% monthly move at the top triggers an ASJR distribution warning despite positive news. The abnormal return is not evidence of a particular institution selling.

```python
stock, benchmark = 0.03, 0.01
abnormal = stock - benchmark
news_positive, prior_month, location = True, 0.30, "top"
flag = news_positive and prior_month >= 0.25 and location == "top"
assert round(abnormal, 2) == 0.02 and flag
```

**Implementation examples:** [SEC EDGAR APIs and filing data](https://www.sec.gov/search-filings/edgar-application-programming-interfaces), [MacKinlay worked event-study methodology](https://www.bu.edu/econ/files/2011/01/MacKinlay-1996-Event-Studies-in-Economics-and-Finance.pdf), [pandas backward as-of join](https://pandas.pydata.org/pandas-docs/stable/generated/pandas.merge_asof.html).

**Research check:** event counts by type/rating/location, abnormal returns by horizon, costs and hit rates of actual signal-based entries. OHLCV alone is insufficient without timestamped historical events; avoid assigning news labels retrospectively. ANT is the ASJR motivating example, not proof of the threshold.

## Run

```bash
python3 strategy.py
```

The output uses synthetic inputs and demonstrates the calculation only. No historical performance has been measured.

[Strategy index](../26-Documentation/ASJR-Quant-README.md) · [Python starter](strategy.py)
