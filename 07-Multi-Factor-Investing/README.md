# ASJR Quant — Multi-Factor Investing

**Status:** V0.1 research scaffold; unvalidated; synthetic smoke example only.

## Objective

Combine independent indicators such as value, quality, momentum, and volatility into a ranking.

## Data requirements

Point-in-time normalised factor scores, universe membership and sector classifications.

## Initial research rule

Calculate a weighted composite of comparable 0–1 scores; higher values must already mean more favourable.

A WATCH flag is a research observation, not a trading order. No stop, target or execution model is implemented yet.

## Next backtest

Test factor weights, neutralisation, missing data, rebalancing and out-of-sample ranking. ASJR daily filters can later be integrated without rewriting their locked rules.

## Reference-based code preparation — 22 Dec 2026

The following is an ASJR implementation plan informed by the linked research and documentation. Examples are original, synthetic demonstrations (not copied author code, historical profits, or personalised expert recommendations). Author methods and our parameters are distinct. This section documents future research; it does not modify Python implementations or report new backtests.

### Research sources and expert principles

- Eugene Fama and Kenneth French, [A five-factor asset pricing model (2015)](https://www.sciencedirect.com/science/article/pii/S0304405X14002323): equity-return exposures to market, size, value, profitability and investment. It is an explanatory factor model, not a universal stock ranking rule.
- Cliff Asness, Tobias Moskowitz and Lasse Pedersen, [Value and Momentum Everywhere (2013)](https://www.aqr.com/insights/research/journal-article/value-and-momentum-everywhere): investigate value and momentum jointly across markets; separate factor exposures and possible diversification.
- Marcos López de Prado, [Advances in Financial Machine Learning (2018)](https://www.wiley.com/en-us/shop/general-finance-investments/advances-in-financial-machine-learning-p-9781119482086): guard against selection bias in multi-feature research.

### Suggested implementation

1. Create a point-in-time universe and factor table keyed by availability timestamp. Use valuation, quality, growth, relative momentum and volatility as candidate dimensions; financial report values are available only when actually released.
2. Winsorise and rank within the eligible universe or sector using only data available at the snapshot. Define direction for each factor (higher score = more favourable). Flag missing or stale inputs; do not substitute invented values.
3. Start with transparent predefined weights, compare to equal weighting and single-factor baselines. Later test ASJR index, sector, whale, options, dark pool, stock strength, news/location and DLA as separate evidence channels, not interchangeable financial values.
4. Rebalance using next executable prices; evaluate turnover, costs, sector concentration, risk, and independent factor contribution. Freeze weights before holdout.

**Synthetic example:** value 0.60, quality 0.90, momentum 0.70 with equal weights gives 0.7333 composite score.

```python
scores = {"value": 0.6, "quality": 0.9, "momentum": 0.7}
composite = sum(scores.values()) / len(scores)
assert round(composite, 4) == 0.7333
```

**Implementation examples:** [SEC EDGAR APIs](https://www.sec.gov/search-filings/edgar-application-programming-interfaces) for dated disclosures; [Kenneth French factor construction example](https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/Data_Library/det_mom_factor.html); [pandas time-aware merge examples](https://pandas.pydata.org/pandas-docs/stable/generated/pandas.merge_asof.html) (backward match only for available features).

**Data blocker:** OHLCV alone cannot test fundamental, institutional, options or dark-pool factors. Test price-only features first and add independently verified point-in-time data; do not infer trade-side ownership from dark-pool prints.

## Run

```bash
python3 strategy.py
```

The output uses synthetic inputs and demonstrates the calculation only. No historical performance has been measured.

[Strategy index](../26-Documentation/ASJR-Quant-README.md) · [Python starter](strategy.py)
