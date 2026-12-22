# ASJR Quant 02 — Mean Reversion

**Status:** Existing ASJR research consolidated (22 Dec 2026). Original strategies remain independently available in their existing locations. Copies are byte-identical to the source snapshot; this is not a new backtest or a change to strategy logic.

## Objective

Research price deviations from a reference mean or prior close, followed by possible reversion. Bollinger Band strategies, the 4% shock variants, and the 1H reversal scanner have different entry/exit rules and must be evaluated separately.

## Research foundations — books, indicators and expert guidance

Added 22 Dec 2026 as a documented literature review. The books and public guidance below establish the origin of relevant methods and inform future ASJR research. We do not have a historical reading log proving which works were consulted before the legacy code was written, and none of these authors endorses the ASJR rules.

| Author / expert | Book or reference | Relevance to ASJR |
|---|---|---|
| John Bollinger, CFA, CMT | [Bollinger on Bollinger Bands (2001), McGraw Hill](https://www.mheducation.com/highered/mhp/product/bollinger-on-bollinger-bands.html); [official book page](https://www.bollingerbands.com/bollinger-band-book); [official Bollinger Band rules](https://www.bollingerbands.com/bollinger-band-rules) | Origin of volatility-adaptive trading bands, the default 20-period average and two-standard-deviation width, and the need to interpret bands with market context. |
| J. Welles Wilder Jr. | [New Concepts in Technical Trading Systems (1978), Windsor Books](https://windsorpublishing.com/product/new-concepts-in-technical-trading-systems/) | Original directional-movement framework behind ADX and other indicators. The 02B ADX filter is an ASJR application. |
| Ernest P. Chan | [Algorithmic Trading: Winning Strategies and Their Rationale (2013), Wiley](https://onlinelibrary.wiley.com/book/10.1002/9781118676998) | Chapters 2–5 explore mean-reversion theory and implementation across equities, ETFs and other instruments; use testing rather than assume that a price extreme must reverse. |
| Marcos López de Prado | [Advances in Financial Machine Learning (2018), Wiley](https://www.wiley.com/en-us/shop/general-finance-investments/advances-in-financial-machine-learning-p-9781119482086) | Research design and avoiding false positives when comparing multiple parameters and strategy variants. |
| Fidelity educational research | [ADX: How strong is the current trend in stocks?](https://www.fidelity.com/viewpoints/active-investor/average-directional-index-ADX) | ADX measures trend strength rather than bullish/bearish direction; readings below 20 and above 25 are common interpretive ranges, not guarantees. |

### Expert principles mapped to ASJR (interpretation, not quotations)

- **Bollinger's caution:** band touches are not self-sufficient reversal signals. Prices can track a band during a persistent trend, and an initial close outside a band may indicate continuation. This directly challenges 02A and 02B's long entries on a lower-band closing breach. These are ASJR hypotheses, not Bollinger's recommended entry rules. Compare re-entry into the bands, market structure, and independently confirmed reaction in a separate research version.
- **Wilder's trend-strength method:** the existing 02B filter uses ADX(14) < 25 to screen stronger trends; lower ADX does not prove reversal or guarantee a range. Compare against plain BB on a fresh holdout.
- **Chan's quantitative mean-reversion approach:** assess whether a deviation actually tends to converge and whether the edge survives costs. The 4% shock, +3.5%/+4% targets and -1% stop are ASJR parameters, not rules attributed to Chan or Wilder.
- **ASJR market context:** a location near the lower band is not sufficient to buy. Assess base versus breakdown, index/sector direction, news freshness, relative strength and DLA separately. A stock can remain extended or oversold during a strong trend.
- **Backtest discipline:** validate each variant independently, include the effects of costs, gaps, open/unresolved trades and realistically timed execution. Keep existing code and original results intact; do not retroactively rewrite expert rules into the legacy models.

## Reference-based code preparation — 22 Dec 2026

The following is an ASJR implementation plan informed by the linked research and documentation. Examples are original, synthetic demonstrations (not copied author code, historical profits, or personalised expert recommendations). Author methods and our parameters are distinct. This section documents future research; it does not modify Python implementations or report new backtests.

Use the books and advisory notes above, particularly the [original Bollinger rules](https://www.bollingerbands.com/bollinger-band-rules) and the [pandas rolling-window examples](https://pandas.pydata.org/pandas-docs/stable/generated/pandas.DataFrame.rolling.html).

### Suggested implementation

1. Construct exchange-session 4H-style bars without crossing overnight boundaries, and validate warmup completeness. Keep 4H plain, ADX, 4% shock, and 1H approaches independent.
2. Calculate SMA(20), population standard deviation (ddof=0), and upper/lower bands. Calculate ADX separately from true range and directional movement for 02B; do not equate low ADX with an actual reversal.
3. Freeze each original rule as a baseline. Test a separate variant that waits for reclaim/confirmation, rather than rewriting the plain lower-band-close rule. Compare with ASJR index/sector direction, news location and volume evidence.
4. Use next-executable-price entries, include unresolved positions and costs, account for gaps through stops, validate bar-order ambiguity, and test on an untouched period.

**Synthetic example:** prior SMA 100, standard deviation 3; lower band 94, upper 106. A close of 93 satisfies the legacy lower-band entry condition; a subsequent close of 95 reclaims a fixed reference lower band. In live rolling calculations recalculate the band at each bar. Neither event alone proves reversal.

```python
mean, std, close = 100, 3, 93
lower, upper = mean - 2 * std, mean + 2 * std
assert close < lower and upper == 106
```

**Research check:** compare plain vs ADX vs shock vs reclaim on the same sessions and costs. Report closed and open trades, losing streaks, maximum adverse excursion and drawdown. The copied code and missing historic outputs are not new validated results.

## Existing strategy library

| ID | Strategy | Entry / trigger | Exit / risk | Code copied here |
|---|---|---|---|---|
| 02A | Plain Bollinger Band (4H) | Completed candle closes below lower BB(20,2), long only; wick alone is not sufficient | Later completed close above upper band; no fixed SL or TP | [Python](bb_mean_reversal_backtest.py) |
| 02B | Bollinger Band + ADX (4H) | Same lower-band close with ADX(14) < 25 by default | Later close above upper band; no fixed SL or TP | [Python](bb_mean_reversal_adx_backtest.py) |
| 02C | Daily -4% shock + Bollinger Band | Daily close-to-close shock <= -4%, a 4H close at/below lower band on shock day, then first 4H close reclaiming lower band after shock close (within six 4H bars by default) | SL -1%, TP +3.5%; if both touched in one later bar, stop first by default | [Python](mean_reversal_bb_backtest.py) |
| 02D | 4% Mean Reversal alert | First completed 5m candle closing at least 4% below previous completed daily close | Watch levels SL -1%, TP +4%; alert only | [Archived Python](legacy_alerts/MeanReversal4Pct/mean_reversal.py) · [Rules](legacy_alerts/MeanReversal4Pct/README.md) |
| 02E | Rudra Reversal 1H | Current and at least two of last three 1H candles touch/near lower BB(20,2); 0.15% tolerance, 150-bar range depth >=20%; max two reconstructed entries | Later upper-band touch/near touch (0.15%); no new entry on exit candle; alert/scanner | [Archived Python](legacy_alerts/RudraReversal1H/rudra_reversal.py) |
| 02F | Basic Z-score starter | Current price deviates beyond +/-2 standard deviations from prior closes | WATCH diagnostic only; no execution model | [Original starter](strategy.py) |

The A–F labels are a documentation index introduced for this folder, not prior strategy names or performance rankings.

## Previous research and results status

- [Historical Bollinger notebook](BB_MeanReversal_Test.ipynb) includes code for a 14-ticker plain-vs-ADX comparison, seven index/sector ETF tests, and INTC and semiconductor batch tests for 2 Oct 2025–2 Oct 2026.
- The recorded notebook outputs in the committed snapshot contain historical market-data download logs, but no numerical strategy-comparison result table. No win rate, profit, or trade count is asserted from missing outputs. This consolidation does not repeat historical backtests.
- The notebook's existing import paths reference the original Backtesting package, which remains intact. It also contains broker data-download cells (localhost IB gateway); it is an archive, not a run-all notebook for unattended execution.
- Plain BB currently accepts stop_pct/target_pct arguments for compatibility but does not apply fixed stops/targets. The fixed SL/TP belongs to 02C, not 02A.
- Plain and ADX models use signal-close reference fills and separately identify unfinished end-of-data trades. Their existing summaries exclude those unfinished positions from closed-trade performance. The shock model assumes stop/target fills at their specified prices and uses conservative same-bar ordering by default. These legacy models have not been re-audited for costs, gaps, next-bar fills, or an untouched holdout in this consolidation.
- Compilation and import smoke checks passed for the copied three backtest modules and package. No live alert module or broker connection was activated.

## Data and original locations (preserved)

- [Original Bollinger Band backtests](../23-Backtesting/MeanReversal/)
- [Bollinger research notebook (relocated from root)](BB_MeanReversal_Test.ipynb)
- [Original 4% Mean Reversal alert](../11-ASJR_Analyst/Strategies/MeanReversal4Pct/)
- [Original Rudra Reversal 1H alert](../11-ASJR_Analyst/Strategies/RudraReversal1H/)
- [Shared IBKR market data](../23-Backtesting/BacktestData/IBKR/MarketData/)
- [Shared data loaders](../23-Backtesting/DataLoader/)

The backtests use Yahoo Finance 60m data aggregated into regular-session 4H-style candles (the last session candle is shorter); the plain BB module also supports cached 60m CSVs through the shared loader. The alert versions retain their historical production dependencies in the archived files. Do not run or deploy copies in legacy_alerts: their state/cache paths and imports were designed for the original directories. No production files or live state were changed.

## Usage

From repository root, import the copied package dynamically (the folder starts with a number and includes a hyphen). For a cached historical plain BB test:

```python
import importlib

mr = importlib.import_module("02-Mean-Reversion")
result = mr.run_backtest_from_csv(
    ticker="INTC",
    start="2025-10-02",
    end="2026-10-02",
    bb_window=20,
    bb_std=2.0,
    plot=False,
)
print(result["summary"])
```

This requires the repository's compatible cached 60m data and data-loader dependencies. The copied ADX module can be imported via the same package; its comparison method downloads historical Yahoo data, not broker orders. See the source modules for the unchanged API. For independent production alerts, use the original maintained locations only.

[ASJR Quant strategy index](../26-Documentation/ASJR-Quant-README.md)
