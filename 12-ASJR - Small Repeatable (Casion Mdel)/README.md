# ASJR — Small Repeatable (Casino Model)

**Status:** Existing V1 implementation consolidated; research only. Folder uses the requested spelling `ASJR - Small Repeatable (Casion Mdel)`. No new historical backtest or live trading is performed by this reorganisation.

## Objective

Investigate a small repeatable, rules-based intraday edge: trade with the established EMA/VWAP direction, wait for a pullback and confirmation, then evaluate repeatable R-multiple outcomes over many observations. The Casino Model label refers to repeated observations and statistical expectancy, not guaranteed winnings or gambling advice.

## Existing strategy logic (copied from implementation)

| Component | V1 rule |
|---|---|
| Timeframe | 5-minute regular US-session bars |
| Long regime | Close > session VWAP and EMA9 > EMA20 |
| Short regime | Close < session VWAP and EMA9 < EMA20 |
| Regime confirmation | 3 consecutive qualifying bars |
| Pullback | Within last 4 same-session bars, low reaches EMA area for long; high reaches EMA area for short; 0.15% tolerance |
| Structure | Long pullback closes remain >= 99.7% of VWAP; short closes <= 100.3% |
| Confirmation | Bullish close above prior high for long; bearish close below prior low for short |
| Trigger | Later high strictly exceeds confirmation high (long) or low strictly falls below confirmation low (short), within 3 bars of the same day |
| Initial SL reference | Pullback low (long) or pullback high (short) |
| Frequency | 8-bar same-side cooldown from signal confirmation and maximum 2 signals per confirmed directional episode |
| Diagnostics | EMA slopes, range, body, VWAP distance, RVOL20, MFE/MAE over up to 40 following bars plus entry bar |
| RR evaluation | 1R, 1.5R, 2R targets; optional stop multiplier, cap, fixed risk percentage, stop enabled/disabled and holding period |
| Exit simulation | SL/TP or session/time exit; SL first if both are touched in same bar |

EMA values use consecutive supplied bars; VWAP resets by exchange-local session date. RVOL20 and slopes are diagnostics, not mandatory directional filters in this detector. A neutral raw regime resets the candidate count but does not itself create a new active episode.

## Synthetic example

After qualifying bullish VWAP/EMA regime and pullback, suppose confirmation high is $100 and pullback low is $99.50. A later same-session bar exceeding $100 qualifies as a modeled trigger (not a guaranteed fill). Reference risk is $0.50/share; illustrative 1.5R target is $100.75. Net expectancy in R must be measured after costs over repeated observations, not assumed from the example.

## Research references and next code preparation

- [Ernest Chan — Algorithmic Trading](https://onlinelibrary.wiley.com/book/10.1002/9781118676998): use testable systematic rules, robust validation, implementation and risk controls.
- [Moskowitz, Ooi and Pedersen — Time Series Momentum](https://www.aqr.com/Insights/Research/Journal-Article/Time-Series-Momentum): directional persistence as a research concept, not validation of our intraday EMA/VWAP setup.
- [Cartea, Jaimungal and Penalva — Algorithmic and High-Frequency Trading](https://ora.ox.ac.uk/objects/uuid%3Acae8e4f6-7068-49d4-beac-ee06837a4282): execution and microstructure modeling.
- [López de Prado — Advances in Financial Machine Learning](https://www.wiley.com/en-us/shop/general-finance-investments/advances-in-financial-machine-learning-p-9781119482086): avoid false discoveries during parameter comparisons.

These are relevant study references from our ASJR research library, not proof that the original code was derived from them or that the authors endorse the model.

Next: use verified cached [IBKR 5m data](../23-Backtesting/BacktestData/IBKR/MarketData/5m), preserve session timestamps, test chronological independent holdout periods and compare RR/SL/holding variants after execution costs. Correct known limitations before relying on performance: trigger-price fills may miss gap slippage; entry-bar OHLC does not prove post-trigger stop/target order; forward MFE/MAE can extend across sessions; trade overlap is not blocked by the evaluator; gross metrics exclude costs, and realised-R drawdown is not intraday portfolio drawdown. Existing rules and calculations have not been rewritten here.

## Files and usage

| File | Purpose |
|---|---|
| [asjr_small_repeatable_v1.py](asjr_small_repeatable_v1.py) | Byte-identical copy of original strategy engine |
| [test_small_repeatable.py](test_small_repeatable.py) | Manual runner (QQQ, 30 days); local module import and main guard |
| [test_small_repeatable.ipynb](test_small_repeatable.ipynb) | Relocated root notebook, adapted to load the local engine and run from project folder or root |

From the ASJR root, install the required packages (numpy, pandas, yfinance, matplotlib, mplfinance) in an appropriate environment, then:

```bash
python3 "ASJR - Small Repeatable (Casion Mdel)/test_small_repeatable.py"
```

The runner downloads market data and may plot charts; it does not execute trades. Notebook includes RR 1/1.5/2 and stop/holding-grid comparisons. The committed source notebook has no numerical result outputs to reproduce in this file. The original [utils implementation](../38-utils/asjr_small_repeatable_v1.py) remains available for compatibility; changes to the engine copies are not automatically synchronised. The former root notebook is consolidated in this folder as [test_small_repeatable.ipynb](test_small_repeatable.ipynb); its original revision remains in Git history.

[ASJR strategy index](../26-Documentation/ASJR-Quant-README.md)
