# Strategy specification V0.1

## Original learning

Source: [Upsurge Club – Backfoot strategy](https://www.youtube.com/watch?v=-02ZRGQ-YNE), Hindi auto-generated transcript reviewed 27 December 2026.

| Video | Concept |
|---|---|
| [04:26](https://www.youtube.com/watch?v=-02ZRGQ-YNE&t=266s) | Two consecutive red then two green (long); reverse for short |
| [05:08](https://www.youtube.com/watch?v=-02ZRGQ-YNE&t=308s) | Pullback on far side of two EMAs, then price crosses back |
| [06:35](https://www.youtube.com/watch?v=-02ZRGQ-YNE&t=395s) | Early exit on adverse EMA crossover |
| [07:36](https://www.youtube.com/watch?v=-02ZRGQ-YNE&t=456s) | Entry confirmation and target around 2R or a major level |
| [09:30](https://www.youtube.com/watch?v=-02ZRGQ-YNE&t=570s) | Long example; stop below four-candle low |
| [11:40](https://www.youtube.com/watch?v=-02ZRGQ-YNE&t=700s) | Short example with directional mode |

The video's "no stop loss" is marketing terminology, not an instruction to trade without protection. The presenter explicitly says an initial stop is needed and an adverse crossover may allow earlier exit. The claimed accuracy is not independently established.

## Mechanical daily adaptation

Common model: red = close below open; green = close above open; doji breaks a sequence. EMA 7 and 14 are **research assumptions**, not verified proprietary settings. First 50 sessions are warmup (EMA seed = first close). No lookahead; all signal checks use completed daily candles.

| Stage | LONG | SHORT |
|---|---|---|
| Pattern | R R G G | G G R R |
| Strict location | Every pattern candle closes below both EMAs | Every pattern candle closes above both EMAs |
| Relaxed location | Only fourth close below both | Only fourth close above both |
| Confirmation | Within next five sessions: green candle closes above both; previous close not above both | Within next five sessions: red candle closes below both; previous close not below both |
| Invalidation | A post-pattern session touches pattern low before entry, or confirmation expires | Touches pattern high, or confirmation expires |
| Entry | Following session's open; reject if already at/below stop | Following session's open; reject if already at/above stop |
| Hard SL | Four-candle low | Four-candle high |
| TP | Entry + 2 x initial risk | Entry - 2 x initial risk |
| Optional early exit | EMA7 crosses below EMA14: tighten stop to that completed bar's low | EMA7 crosses above EMA14: tighten stop to that completed bar's high |

Stop changes effective only from the following open; never loosen a stop. A new qualifying four-candle setup supersedes an older pending setup. One position at a time per variant; ignore signals while in a position. No forced holding timeout; report open trade separately at end. A reverse signal alone does not close a position.

## Compared variants

- A: strict location, fixed 2R and hard stop.
- B: strict location, plus adverse EMA crossover early exit.
- C: B plus illustrative EMA50 price/slope trend proxy (five-session slope); not the video's proprietary operator mode.
- D: control, four-candle color pattern only, no EMA, following open, fixed 2R.
- E: B with relaxed location (only fourth close on far side of both EMAs).
- F: B long-only.
- G: E long-only.

## Execution model and limitations

OHLC from committed SPY 4h regular-session bars aggregated by UTC date (US regular session lies within a single UTC date). Daily open = first bar open; daily high/low = extrema; close = final close; volume = sum. There is no authoritative exchange-calendar completeness validation nor independent vendor cross-check. No adjusted-close information, dividends, borrow fees, financing or explicit gap slippage beyond open-through-stop rule.

Round-trip cost assumption = two basis points of actual entry and exit notional per side (roughly 4 bps total), not measured broker costs. If open gaps through stop, fill open; if open gaps beyond target, conservatively fill target. If both stop and target touched inside daily candle, use stop first. R is price initial risk per share. Net R subtracts modeled costs. Metrics omit an open trade at end (its marked-to-market record is retained in trade log). Drawdown is closed-trade cumulative R peak-to-trough, not a mark-to-market account drawdown.

No original Dishayantra direction/major-level algorithm is reproduced; no order flow, VWAP, session-level aggression or additional DLA filter is inferred from daily data. Fixed 2R substitutes for discretionary support/resistance exits. Testing intraday candles is a separate study; daily trades may last many sessions.
