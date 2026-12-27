# Learning notes — 27 December 2026

## Where the pattern fits

Direction → Location → Aggression → Execution remains the ASJR DLA framework. The four-candle color sequence is a possible price-action trigger, not by itself evidence of direction or order-flow aggression.

- Direction: the video's buy-on-dip / sell-on-rise operator mode is not specified sufficiently to reproduce. EMA50 was only a proxy in variant C.
- Location: pullback relative to two EMA lines; any PDH/PDL, POC or support/resistance filter would be a new ASJR variant requiring data and separate testing.
- Aggression: directional candle reclaims both EMAs. Delta/CVD cannot be inferred from OHLCV.
- Execution: confirm at close; enter following open; retain hard stop and test adverse EMA crossover separately.

## What the initial test taught us

- Strict rules generate very few signals on daily candles; 19 completed trades in the early-exit variant in almost ten years.
- EMA early exit shortened average holding time from 34.6 to 14.1 sessions and reduced average losing trade magnitude from 1.15R to 0.86R in the two separate simulations. These are not matched trade samples and do not establish causation.
- Both strict long/short tests lost money in R after estimated costs.
- Long-only research is positive in this sample; shorts were weaker. The relaxed long-only variant only completed 13 trades. This is too small to establish a reliable edge or infer it will persist.
- Candle-only control is approximately flat after modeled costs and deteriorates after 2021. Do not confuse this with original strategy.
- A favorable variant selected from several historical runs is exploratory, not genuinely out-of-sample evidence.

## Next experiment (not yet performed)

1. Compare to buy-and-hold / time-in-market-matched control and a long-only random-entry baseline.
2. Lock rules before testing independent dates or instruments (QQQ, COHR, then MES with contract rolls handled).
3. Use the same logic on available 15m/5m candles with session cutoff and a defined intraday direction filter; do not carry daily holding assumptions into day trading.
4. Test 1R vs 2R, entry above/below confirmation candle vs next open, and limited EMA settings with predeclared ranges; keep holdout separate.
5. Report actual costs, gaps, sample sizes, trade log, regime split, and maximum portfolio drawdown before considering any real execution.

Do not add this to production scanner or replace existing DLA strategy on the basis of this result.
