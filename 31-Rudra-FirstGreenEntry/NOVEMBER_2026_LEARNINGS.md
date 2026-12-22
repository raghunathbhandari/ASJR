# Rudra-FirstGreenEntry — research decisions and November learnings

*Research notes as of 30 November 2026. COHR; IBKR historical trades OHLCV; not live results.*

## Why the opening-green approach was selected

1. **COHR's first 5-minute candle is very wide.** Among 19 November sessions, average opening 5-minute high–low range was **3.93% of opening price** (about $8.20/share); average absolute open–close body was **2.34%** (about $4.85/share). Largest range **6.80%**, on **12 Nov**. A tight 1% stop inside this opening volatility often exits before a recovery.
2. **Buying at a blind dip is risky.** A buy limit **4% below the 09:30 ET open** was touched **13/19 days**, but this was not enough to establish attractive **stop-protected** outcomes.
3. A preliminary dip strategy **BUY −4%, TP +2%, no SL, otherwise exit at regular-session close** produced **9 profitable trades out of 13** (**69.2%**) and **+7.20 percentage points sum**. This was **not** selected because it lacks a defined maximum intraday loss and can lose heavily.
4. The same dip entry with **TP +2%, initial SL −1%** produced **4/13 winners** (**30.8%**) and **−1.00 percentage-point sum** under conservative assumptions, before trading costs. A narrow stop used with blind falling-knife entries reduced success. This does **not** prove that no stops should be used.
5. A completed first **green** 5-minute bar supplies a simple directional confirmation. Entering at its **close at 09:35 ET** produced just **7 trades from 19 sessions**, but the selected **1% initial stop / +2% trail activation / 0.2% high-watermark trail** produced an indicative **+8.26% to +9.56% sum** and **4/7 win rate**.

### Non-selected opening-price observations

- **6/19 days** ended below the market open without ever touching +2% above the opening price.
- On those six days, the first 15-minute candle was red on **all six** (this is descriptive hindsight, not independently backtested predictive value).
- A **2%-below-open buy limit** was touched on **15/19 days**; the follow-on tight-stop trials contained many immediate stop-outs and ambiguous first-bar orderings.

## Frozen vs exploratory parameters

**Frozen V1, for forward/out-of-sample research:** one trade/day long-only, first 5-minute candle strictly green, close entry, initial stop −1%, +2% favorable excursion to activate **0.2% trailing stop**, session-end flatten. No separate fixed TP. All thresholds are measured from entry, except trailing distance measured from post-activation high.

**Exploratory only:** blind −2% / −4% opening dip limits; targets +1% / +2%; no-stop versus tight stop; different entry confirmations. Their results are in-sample observations and may be selection-biased.

### Same seven green-candle entries, four benchmarks

| Entry type | Total possible trades | Win rate | Gain/Loss |
|---|---:|---:|---:|
| Green first 5m, TP +1%, no SL | 7 | 85.7% | +0.81% |
| Green first 5m, TP +2%, no SL | 7 | 85.7% | +6.81% |
| Green first 5m, TP +1%, SL −1% | 7 | 57.1% | +1.00% |
| Green first 5m, TP +2%, SL −1% | 7 | 57.1% | +5.00% |
| **Green first 5m, +2% activates 0.2% trail, initial SL −1%** | **7** | **57.1%** | **+8.26% to +9.56%** |

**Green-candle dates:** 3, 9, 10, 12, 13, 19 and 27 November 2026.

- **4 winners and 3 losers** under the selected trailing setup.
- Indicative trailing 5m/1m path-envelope outcomes (percentage points, conservative to optimistic):
  - Nov 03: **+2.765% to +3.006%**
  - Nov 09: **+3.444% to +4.501%**
  - Nov 10: **+2.502%**
  - Nov 12: **+2.549%**
  - Nov 13: **−1.000%**
  - Nov 19: **−1.000%**
  - Nov 27: **−1.000%**
- Together: **+8.261% to +9.558%** (rounded headline +8.26% to +9.56%).
- The 19 Nov first minute after entry was checked against IBKR 1m data: initial −1% stop was touched **before** the later rebound, so the stop-first result is justified at one-minute resolution.
- The Nov 27 session closes early. For backtests, **use 13:00 ET rather than the extended-hours close**.

## Cautions before live trading

- **Seven trades is an extremely small sample**; selecting parameters after seeing this month creates **in-sample selection bias**.
- First-bar closing price is observable **only after the candle has finished**; placing the order at that exact historical price is a reference-price assumption, not a guaranteed executable fill.
- A **0.2% trailing stop is extremely tight** relative to COHR's opening intrabar ranges and spreads; it can trigger rapidly, and stop-market execution may slip.
- **5-minute OHLC cannot tell whether high or low came first**. Even 1-minute OHLC has ambiguous seconds/ticks. Report conservative/optimistic path sensitivity, not a fake exact result.
- No SL on a historically profitable backtest is not adequate risk management. Stops reduce nominal risk but **do not cap realised losses in gaps or fast markets**.
- Profit and loss here refer to stock-price percentage changes summed across trades, **not capital returns**. Position sizing, account buying power, exposure, brokerage restrictions, commissions, spread, fill quality and settlement rules need separate modelling.
- Regular vs extended hours must not be confused; convert US exchange-session time correctly across DST boundaries.

## Next tests — do not change V1 until a separate report

1. Collect Sept and Oct 2026 COHR 5m RTH and 1m for same-bar auditing where possible.
2. Replay exactly the frozen V1 rule set and the fixed exit benchmarks, with per-day ledger and both OHLC path assumptions.
3. Report four columns first: **Entry type | Total possible trades | Win rate | Gain/Loss**, then drawdown, average win/loss, biggest adverse excursion, max loss, and cases where finer data is essential.
4. Consider a small portfolio of liquid stocks, not just COHR; out-of-sample forward paper trading is more informative than further tuning on these 19 November sessions.
