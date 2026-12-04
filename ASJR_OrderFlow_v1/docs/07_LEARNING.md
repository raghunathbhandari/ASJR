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

## ASJR VP Strategy — Yush-only methodology (user approved 2026-12-04)

ASJR OrderFlow V1.2 is the observation platform; the strategy research will follow Yush's two published order-flow models only. Do not mix in unrelated EMA, RSI, Gann, fixed-percentage targets, or independent level-touch entry rules. The earlier Pine touch labels are not entry confirmations.

### Five-step setup checklist

This is a five-step study summary of Yush's publicly described models, not a verified verbatim reproduction of his paid course checklist.

| Step | LBF / LAF — balanced market | LVN — imbalanced market |
|---|---|---|
| 1. Market context | Use volume profile to identify rotational value. | Identify directional auction and migrating value. |
| 2. Area of interest | Locate VAH/VAL and relevant market-generated extremes; wait for a sweep. | Locate the thin-volume area created by a directional move out of balance. |
| 3. Aggression | Read big prints and delta: buying above the high or selling below the low. | Wait for a pullback to the LVN; observe opposing aggression and/or renewed trend-side pressure. |
| 4. Failure / defense | Aggression fails to advance price; absorption and trapped breakout participants are the hypothesis. | Pullback fails to reverse the prevailing auction; the LVN is defended. |
| 5. Entry confirmation | Re-entry into value after a failed sweep: LBF long, LAF short. | Confirm a resumption of the original direction after the LVN retest. |

### Trade management in the published examples

- Balance: invalidation beyond the failed extreme; first objective around range midpoint, second near opposite value edge.
- Imbalance: invalidation beyond the defended zone/structure; prior swing and continuation are potential objectives.
- Stand aside if no suitable location or confirmation, or the expected failure/defense does not occur. Do not chase the initial breakout.
- This checklist uses the confirmation-entry variant described publicly, not a claim that Yush never uses an earlier absorption entry.

### V1.2 implementation and limits

The four observation tools are volume profile, delta profile, big trades and market-generated levels. Read the profiles with actual price response. Large prints are individual received executions, not confirmed institutional orders. Delta is inferred from available quotes and trades; missing coverage can distort the read. Swing POC/VAH/VAL are two-session OHLCV estimates, not equivalent to an independently anchored session tick profile. LVNs can be inspected visually but automatic LVN marking is not implemented. Verify appropriate session/profile anchor and coverage before comparing with Yush's futures charts; applying this method to individual stocks or micro contracts is research, not a proven equivalent. The platform remains read-only; no new strategy signals or orders are implemented.

Paper-test without look-ahead using known-at-the-time levels, costs and slippage. No validated performance claim.

### References (checked 2026-12-04)

- [Yush Capital — official course outline, levels 1–5 and LBF/LAF/LVN models](https://yushcapital.co/)
- [Chart Fanatics — published Yush strategy breakdown and trade examples](https://www.chartfanatics.com/strategies/order-flow-strategy)
