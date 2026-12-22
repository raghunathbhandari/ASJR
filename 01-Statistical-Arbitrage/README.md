# ASJR Quant 01 — Statistical Arbitrage

**Status:** V0.2 historical research baseline — FAILED after assumed transaction costs. No live orders or deployment.

## Hypothesis

An unusually large five-minute stock return relative to contemporaneous market and peer returns may subsequently converge, independently of the broader market direction.

## Research foundations — books, papers and expert guidance

Added 22 Dec 2026 as a documented literature review. These sources explain methods relevant to the ASJR design and guide future research; the original V0.2 development did not record which publications were consulted beforehand. None of the authors endorses ASJR, its specific parameters, or its results.

| Author / expert | Book or research | Relevance to ASJR |
|---|---|---|
| Marco Avellaneda and Jeong-Hyun Lee | [Statistical arbitrage in the US equities market (2010), Quantitative Finance](https://traders.berkeley.edu/papers/Statistical%20arbitrage%20in%20the%20US%20equities%20market.pdf) | Factor-regression and PCA residuals, market-neutral portfolios, mean reversion and changing market regimes. Closest published analogue to our market/peer residual model; their model and calibration are not our five-minute fixed-hold implementation. |
| Ernest P. Chan | [Algorithmic Trading: Winning Strategies and Their Rationale (2013), Wiley](https://onlinelibrary.wiley.com/book/10.1002/9781118676998) | Mean-reversion modeling, testing, implementation and risk management (chapters 1–5, 8). |
| Andrew Pole | [Statistical Arbitrage: Algorithmic Trading Insights and Techniques (2007), Wiley](https://www.wiley.com/en-us/statistical-arbitrage-algorithmic-trading-insights-and-techniques-p-9781119197072) | Practitioner perspective on modeling, execution and risk, including the origins of pairs trading. |
| Evan Gatev, William Goetzmann and K. Geert Rouwenhorst | [Pairs Trading: Performance of a Relative-Value Arbitrage Rule (2006)](https://academic.oup.com/rfs/article-abstract/19/3/797/1646694); [1999 NBER working paper](https://www.nber.org/papers/w7032) | Historical relative-value pair selection and convergence; costs and microstructure matter. Their daily pairs approach differs from our peer/ETF hedge model. |
| Marcos López de Prado | [Advances in Financial Machine Learning (2018), Wiley](https://www.wiley.com/en-us/shop/general-finance-investments/advances-in-financial-machine-learning-p-9781119482086) | Research discipline: control false discoveries and account for strategy-selection bias when testing financial data. |

### Expert principles mapped to ASJR (interpretation, not quotations)

| Principle | Existing V0.2 / future research |
|---|---|
| Remove shared market exposures before testing residual convergence | Implemented using train-only OLS on SPY and peer baskets. PCA or sector-ETF models are candidates, not implemented. |
| A large residual is a hypothesis, not proof of reversion | V0.2 uses a fixed z-score threshold. Test stationarity of the actual modeled spread and estimate reversion speed before exploring dynamic exits. |
| Evaluate performance after trading frictions | Implemented illustrative per-leg turnover costs. The baseline's low gross edge is overwhelmed by costs; future studies should include spread, fees, slippage, borrow and liquidity. |
| Market regimes and correlations change | V0.2 freezes training parameters. Walk-forward stability, regime filters and hedge exposure checks are future research. |
| Avoid fitting the observed holdout | Chronological split is implemented; the reported holdout is now observed. Test changed rules on an independent future holdout and record all variants. |

The z-score of 2, 30-minute hold, factor basket choices and 5 bps cost assumption are ASJR research choices, not expert-prescribed rules. The present baseline failed after costs.

## Reference-based code preparation — 22 Dec 2026

The following is an ASJR implementation plan informed by the linked research and documentation. Examples are original, synthetic demonstrations (not copied author code, historical profits, or personalised expert recommendations). Author methods and our parameters are distinct. This section documents future research; it does not modify Python implementations or report new backtests.

The literature review above provides the main papers and books. For implementation, use the [NumPy least-squares API and examples](https://numpy.org/doc/stable/reference/generated/numpy.linalg.lstsq.html) and [statsmodels cointegration tests](https://www.statsmodels.org/stable/generated/statsmodels.tsa.stattools.coint.html) where appropriate.

### Suggested implementation

1. Align timestamps and split by session before model fitting. Build returns without overnight leakage. Construct an ETF or peer factor excluding the target stock.
2. Fit regression coefficients on training observations only. Use residual returns to form a cumulative spread if testing a spread-reversion model; verify stability and estimate reversion speed on training data. A single residual shock is not a stationary spread.
3. Calculate the held-out deviation with the frozen training location/scale; record hedge weights and gross/net exposure. Enter only at an executable subsequent quote/bar.
4. Test predefined convergence exits, timeouts and loss limits separately. Do not search for the best rule on the observed V0.2 holdout. Simulate both legs' costs, order synchronisation, available borrow, and limit gross portfolio exposure.

**Synthetic example:** target return -1.00%, fitted expected return -0.20%, training residual mean 0%, standard deviation 0.30%: residual -0.80%, z = -2.67. This would create a long-residual watch under V0.2, not a confirmed arbitrage.

```python
actual, expected, mu, sigma = -0.010, -0.002, 0.0, 0.003
z = (actual - expected - mu) / sigma
assert round(z, 2) == -2.67
```

**Research check:** compare gross and after-cost expectancy, turnover, hedge exposure, residual half-life and net drawdown. V0.2's realised failed baseline is retained below; further experiments require new unseen data.

## Data and reproducibility

- Source: [IBKR 5m data](../23-Backtesting/BacktestData/IBKR/MarketData/5m), existing repository files. All ten downloaded files matched their Git blob SHA.
- Symbols: AMAT, GOOG, INTC, LRCX, META, MU, NVDA, PLTR, SPY and XOM. SPY is a hedge factor, not a standalone target.
- Source coverage: 2 Oct 2025 through 2 Oct 2026, inclusive. 252 source dates; 250 complete common regular sessions after two scheduled early-close days were excluded (28 Nov and 24 Dec 2025).
- Exchange clock: America/New_York, 09:30–15:55 bar starts, 78 bars per full session. No overnight positions or overnight return signals. The input's timestamp is interpreted as a bar start.
- Calendar reference: [NYSE 2024–2026 holiday and early closing announcement](https://ir.theice.com/press/news-details/2023/NYSE-Group-Announces-2024-2025-and-2026-Holiday-and-Early-Closings-Calendar/default.aspx).
- The test uses supplied prices as-is; adjustment/feed completeness beyond the stated checks was not verified. The fixed early-close exclusions are for this particular date range, not a general exchange calendar.

## V0.2 rules (chosen as an initial, unoptimised baseline)

1. Fit OLS to five-minute close-to-close returns on the first 60% of chronological sessions; freeze coefficients and residual mean/standard deviation.
2. Factors: SPY for every target; equal-weight returns of the other AMAT/INTC/LRCX/MU/NVDA names for semiconductor targets and other GOOG/META/PLTR names for broad tech targets. XOM uses SPY only.
3. On a completed bar, compute residual z-score. Long the target if z < -2; short the target if z > +2. Hedge with opposite fitted factor exposures. No hedge leg contains the target.
4. Enter at the next bar open; exit all legs 30 minutes later at bar open. No overlapping baskets for a single target; all exits intraday. No TP/SL (fixed-time research exit only).
5. $1,000 gross notional per basket, scaled across both target and hedge legs using fractional simulated shares. Fixed noncompounding allocation of $1,000 per target ($9,000 across nine independent target streams); concurrent baskets may share hedge instruments. This is not the user's separate $1,000 one-ticker trial.
6. Charge 5 bps (0.05%) per side on each leg's dollar turnover (illustrative combined execution cost, not an IBKR quote). No financing, borrow fees, locates, taxes or real fill guarantees. Gross and net P/L both reported.
7. Training 150 sessions; holdout 100 sessions. No parameter sweep or tuning on this holdout.

## Actual holdout results — run 22 Dec 2026

Aligned full sessions: 250; bars per ticker: 19500
Training: 2025-10-02 to 2026-05-11 (150 sessions)
Holdout: 2026-05-12 to 2026-10-02 (100 sessions)
z>2 in absolute value; hold 30 min; cost 5 bps/side; gross $1,000/basket
| Ticker | Trades | Wins | Net win % | Gross P/L | Net P/L | Net % on allocation |
|---|---:|---:|---:|---:|---:|---:|
| AMAT | 297 | 106 | 35.69% | $-28.53 | $-325.51 | -32.55% |
| GOOG | 229 | 69 | 30.13% | $14.13 | $-214.89 | -21.49% |
| INTC | 227 | 92 | 40.53% | $83.70 | $-143.25 | -14.33% |
| LRCX | 229 | 78 | 34.06% | $-20.21 | $-249.23 | -24.92% |
| META | 351 | 135 | 38.46% | $130.25 | $-220.81 | -22.08% |
| MU | 224 | 89 | 39.73% | $30.28 | $-193.76 | -19.38% |
| NVDA | 211 | 53 | 25.12% | $-42.45 | $-253.44 | -25.34% |
| PLTR | 248 | 82 | 33.06% | $-27.55 | $-275.61 | -27.56% |
| XOM | 213 | 90 | 42.25% | $-3.36 | $-216.39 | -21.64% |
| TOTAL | 2229 | 794 | 35.62% | $136.27 | $-2,092.89 | -23.25% |
Total assumed costs: $2,229.16; daily realised-equity drawdown: 23.25%
Gross-positive trades: 1122/2229; gross P/L per basket: $0.0611; net P/L per basket: $-0.9389
Direction counts: {'LONG_TARGET': 1134, 'SHORT_TARGET': 1095}

Break-even modelled execution cost is only **0.306 bps per side** (about 0.00306%), calculated from gross profit divided by observed turnover. At the assumed 5 bps, all nine targets lose money. Before costs the aggregate result was +1.51% on the fixed $9,000 research allocation; after costs it was -23.25%. Gross win rate 50.34%; net win rate 35.62%. Mean net trade -$0.9389.

Direction breakdown: long target 1,134 trades, $175.23 gross, -$958.87 net; short target 1,095 trades, -$38.96 gross, -$1,134.02 net.

Percentages are cumulative P/L divided by allocated capital, not the average per-trade percentage or an annualised return. Daily realised-equity drawdown does not capture intraday mark-to-market losses; concurrent baskets and market correlations limit diversification. No statistical significance or executable arbitrage is established.

### Fitted model diagnostics (training only)

```text
ticker  market_beta  peer_beta  train_residual_sd  train_observations
  AMAT     0.413292   0.639642           0.001668               11550
  GOOG     1.172154   0.071631           0.001363               11550
  INTC     0.926788   0.615790           0.002739               11550
  LRCX     0.445424   0.793647           0.001902               11550
  META     0.982955   0.158518           0.001347               11550
    MU     0.477021   1.062309           0.002689               11550
  NVDA     1.360937   0.209088           0.001428               11550
  PLTR     2.103433   0.183408           0.002316               11550
   XOM     0.144344        NaN           0.001458               11550
```

## Validation

- Python compilation passed and the historical script completed successfully.
- Independently checked all 2,229 ledger rows: entry exactly one bar after signal, exit 30 minutes later, all within the same session, |z| > 2, no overlapping trades per target, gross minus costs equals net.
- The original V0.1 diagnostic function is retained in strategy.py; the CLI now runs the historical test.
- Potential next research: restrict signals by liquidity/regime, use a stationary spread or rolling training model, and test signal quality and lower turnover on training/validation data. This holdout is now observed; any changed strategy needs a new untouched test period. Do not treat these failed results as a reason to trade live.

## Run

From the repository root (Python 3, pandas and numpy):

```bash
python3 01-Statistical-Arbitrage/strategy.py
python3 01-Statistical-Arbitrage/strategy.py --trades-out /tmp/asjr_stat_arb_trades.csv
```

Optional CLI parameters: --data-dir, --train-fraction, --z, --hold-bars, --cost-bps, --notional. Defaults reproduce this report on the same input snapshot. These are configurable for subsequent research, not optimised settings.

[Strategy index](../26-Documentation/ASJR-Quant-README.md) · [Python backtest](strategy.py)
