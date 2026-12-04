# 07 — Learning journal and ASJR VP research

## Session lessons (2026-12-04)
- Chart completeness ≠ tick completeness. First restore OHLCV, then actual trade/quote pages. Do not fabricate order-flow for historical candles.
- A stock SMART contract did not supply the full overnight session. Direct OVERNIGHT historical request supplied missing candles; COHR OVH improved from 272.83 toward TV 275.62 (ASJR 275.49).
- Clustered PDH/OVH/VAH/POC were not primarily a visual problem. D-1 RTH-only WAP estimate (COHR POC 275.20) was incompatible with Pine full swing (TV 251.06); port same 100-row, 70%, minute-range algorithm. Connector labels solve overlap, not calculations.
- Futures root MES/MNQ differs from TradingView continuous MES1!/MNQ1!. Live API needs dated contract, separate conId history and session logic. CME full-session PD vs equity-style RTH are distinct. At close TV's Pine PDL re-latches to completed RTH; ASJR must keep PDH/PDL fixed intraday and add separate gold RTH H/L. Observed MES rejection near 7278.25; not evidence of guaranteed support. Pine after-close label is retrospective: cannot use completed RTH low for an entry earlier that day without look-ahead.
- A 500-share threshold carried into futures meant no 500-contract prints. MES 20/MNQ 10 configurable defaults restored useful bubbles. Zoomed out 0 visible vs detected count is intentional collision/size protection. User approved 23/24 zoomed.
- Real-time IBKR appeared ahead of indicative/delayed TradingView; not proof rendering benchmark. Unknown % measures classification coverage, not accuracy.
- Live mobile login conflict resolved after logout; avoid competing sessions. Keep the isolated BOT, paper feed and private runtime.

## Volume delta example library (illustrative quantities, not actual MES prints)
| Type | Buy | Sell | Delta | Price response | Interpretation |
|---|---:|---:|---:|---|---|
| Bullish confirmation | 850 | 300 | +550 | up | buyers moving price |
| Bearish confirmation | 250 | 900 | -650 | down | sellers moving price |
| Buying absorption | 950 | 350 | +600 | stalls/down | possible passive selling |
| Selling absorption | 300 | 950 | -650 | holds/up | possible passive buying |
| Buying exhaustion | 320 | 290 | +30 | new high | only if pressure weaker than prior comparable candles |
| Selling exhaustion | 280 | 310 | -30 | new low | only if pressure weaker than prior comparable candles |

Key locations: PDL/OVL/VAL or RTH L plus selling absorption (watch for bullish rejection); PDH/OVH/VAH or RTH H plus buying absorption (watch bearish rejection); LVN retest and aligned delta (continuation hypothesis); POC acceptance/mixed flow. Require context, price response and retest. Positive delta alone not bullish; negative alone not bearish. Large print is not necessarily institutional intent or parent order. These are research interpretations, not validated buy/sell triggers.

## ASJR VP Strategy
Keep the user's existing strategy framework separate from the data platform. Prior Pine logic contains level-touch markers, not proven entries. Study location/structure, retest/rejection, volume, price-level delta/absorption and confirmation; exact five-step canonical checklist should be confirmed from the strategy source rather than invented. No new trading logic or orders implemented. Compare same timeframe, closed candles, fixed references known at the time, avoid look-ahead. Test multiple sessions, transaction costs, slippage and out-of-sample robustness.
