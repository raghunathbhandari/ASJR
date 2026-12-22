# ASJR VP Strategy — Yush trade setup

User-approved methodology, 2026-12-04.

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

### Quick review

- LBF = Look Below and Fail; LAF = Look Above and Fail.
- Balance → failed auction → reversal. Imbalance → LVN retest → continuation.
- Public strategy breakdown describes at least two area-of-interest confirmations, with three to four for stronger setups; the five study steps above are a sequence, not five independent confluences.
- Both absorption-based early entry and structure-confirmation entry are described in the public material; study them separately.
