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

## Session lessons (2026-12-05, through 20:50 UK)
- User approved the Full Chart MONK workspace after viewing the deployed MES 15m chart. Preserve the working layout; do not replace it with another mock. White/light up candles, blue down candles, matching wicks and actual volume histogram; transparent observed VP left, inferred signed delta right, no profile boxes or headers. Delta bars terminate at the native price-axis boundary. Numeric axis tags match their reference line; descriptive labels stay outside the default viewport and can be revealed by horizontal scrolling or menu shortcut.
- One high/low pair, one colour: PDH/PDL solid red (2px), OVH/OVL dashed purple, VAH/VAL dashed blue, RTH H/L dashed green, POC dashed yellow, LAST dotted grey-white. The full chart supersedes the previous full-view colour scheme, not the older comparison pages.
- Top toolbar: left ASJR hamburger (Manage Tickers, Settings, Open Orders, Test, Activity Logs, Show/Hide market labels), centre Charts/ticker/1m/5m/15m/1Hr/4Hr/Fit/Trade panel, right UK clock/status/gold brand. Keep order pane compact and logs below chart. Watchlist dialog must wrap text, show Enable/Disable/Add/Close without horizontal overflow. Disabling a stream preserves historical data and does not cancel orders. Adding does not broaden the paper execution pilot beyond MES/MNQ/COHR.
- D and D-1 are actual trading sessions, not calendar days. Recover available OHLCV, trade ticks and bid/ask quotes for both stock and dated futures charts; stock SMART and OVERNIGHT sources stay separate. Reuse stored minute/tick data for higher timeframes (60/240-minute UTC-aligned buckets), no extra broker downloads. A two-day chart is not long-term history; a partially recovered bar is not complete order flow.
- Observed sparse profile bands initially only near 7375–7425 on MES despite candles down to 7278.25. Recovery scope and availability, rather than profile scaling, caused the discrepancy. Later screenshots showed lower-price profile bars appearing as recovery progressed. Blank price bands may indicate missing ticks rather than a genuine LVN: verify coverage before calling them low-volume nodes or making an absorption/exhaustion inference.
- Backfill is resumable and paced; 25s historical request pacing and broker page/response limits mean full quote/trade history can take hours or days. User log: COHR TRADES 2026-12-04 window 20:15 UK started at 20:23:56 on Dec 5, TimeoutError at 20:24:41, subsequent 20:20 window started at 20:25:27. This confirms a running worker and a failed request, not a general IBKR outage. Check broker status, IBKR codes and actual successful recovery counts; do not blindly restart Gateway or fabricate data.
- Six log tabs: Trade (browser session), Backfill, IBKR Activity, Server, BOT Health, Application Health. Selected server tab only polls every 5s; no polling in Trade or hidden browser document. Bounded/sanitized logs, UK timestamps; Clear view is not deletion of server/journal. BOT connection status differs from app/database/API responsiveness.
- User-provided screenshot at 20:50 (display clock 20:49:42): MES 15m, LAST 7299.50, trades 47,475, inferred delta -7,951, unclassified 6.7%, Swing POC 7410.38, VAH 7423.50, VAL 7332.50. Lower profile now visible around 7280–7310; intermediate price coverage remains sparse. WAITING / STALE on Saturday, Flat, unresolved prior MES/unscoped request warning. User approved the view, not data completeness or broker readiness. Visible yellow native tag 7410.50 differs from displayed swing POC 7410.38; likely tick-format rounding, verify exact analytical level before interpreting as executable price.
- Default deployment instructions are Bash/SSH, not Discord unless user explicitly says using Discord. Static/docs changes need no restart; backend changes need tests then controlled BOT restart. Do not disturb Gateway, other bots, raw data or unresolved order journal.
- Yush-only ASJR VP Strategy research remains unchanged: validate market context, location, aggression, failure/defense, and entry confirmation. No automated signals, performance claim, or new live trading authority. Do not treat recovered-data gaps as genuine LVNs.


## Dec 5 — ASJR Health Check V1 (diagnose first, resolve second)
One read-only report shared by web Health Check (left menu and Activity Logs), SSH `bash bot.sh healthcheck`, and authorized Discord `!runSCommand orderflow-healthcheck`. Numbered PASS/WARN/FAIL/UNKNOWN/SKIP, first observed failure and recommended next action. Checks disk, RAM, CPU load, runtime, managed BOT/Gateway sessions, conflicting probe/BOT, Xvfb lock, port ownership/binding (4002/8765; optional 7497/8766/8767), Tailscale service, web API, collector task, existing readonly IBKR current-time response, SQLite read, watchlist, trade/quote freshness, historical worker and recent error events, paper connection, unresolved journal and latest chart request status. No additional broker client, no historical requests, no order operations, no service restart or database writes by diagnostic. Existing private access/Discord allowlist retained; web POST requires same origin. If web down, SSH/Discord still report host checks and explicitly mark inaccessible runtime unknown. Nominal market-hours check is not exchange-calendar confirmation; port/process evidence is not authentication; first failure is observed dependency, not guaranteed root cause. Bounded compact Discord output; no raw secrets, accounts or market prices. Diagnostics do not implement a repair button yet. Next stage: map specific verified failures to fixed safe actions, explicit confirmation and post-repair recheck; never kill unknown port owner, restart blindly, clear journal or resend orders. Backend and Discord module change require tests, BOT restart and separate discordbot.service reload; no Gateway restart. JS parsed, VPS tests pending.

## Dec 5 — Scheduled IBKR maintenance
Configured published North American paper-server reset schedule: Sun–Fri 00:15–01:45 ET; Sat 00:00–02:00 ET, timezone-aware UK display. Source https://www.interactivebrokers.com/en/software/systemStatus.php. This is a recurring schedule, not a live outage feed or confirmation that every failure is maintenance. Collector checks every 15s while waiting, avoids new connections/subscriptions during scheduled window, resumes normal reconnect afterwards. Historical worker defers new imports/pages, already in-flight requests may finish, existing ticks preserved. Maintenance transition logged in private log, BOT Health and IBKR Activity; Health Check shows scheduled window and skips affected broker probes. Real VPS/port conflict/journal warnings remain. Normal paper state polling is deferred and new order submissions blocked during maintenance (logged); no automatic order changes, protective orders remain untouched. Use broker directly for urgent existing position management. No Gateway restart or auto-upgrade. Tests added; deployment pending. Separate Resolve implementation remains pending.

## Dec 5 — Resolve & Recheck V1
Unified explicit `bash bot.sh resolve`, web Health Check → Resolve & Recheck (confirmation), authorized Discord `!runSCommand orderflow-resolve`. Host recovery lock and fresh before/after report. SSH/Discord may start missing Gateway/BOT only with verified absent ports, managed process prerequisites, no conflicting sessions, sufficient disk and no maintenance; web never starts/restarts host processes. Never kill or restart a running unknown/frozen process. R05 checks explicit firewalld zone port rules (not proof of exposure); R08/R11/R12/R19/R20 and unsafe storage/DB failures require operator action. Runtime uses existing collector reconnect/resubscription/checkpoint mechanisms, positive-evidence paper reconciliation under existing execution lock, fresh chart snapshot and SQLite read; no order submission/cancellation, journal clearing or retries that bypass pacing. Resource guard checks normalized 1m load (not actual CPU utilization), RAM and disk at 15s intervals, pauses historical imports at sustained >=85% normalized load for 5min, RAM >=85%, disk >=90%; resumes after 2min below lower thresholds. Existing in-flight request may finish. No automatic log deletion, cache purging, firewall changes, or OS upgrade. Recovery log private runtime/recovery.log and BOT Health for runtime actions. Fixed commands only. Scheduled maintenance takes precedence. 2172 upgrade verified in official IBKR error codes. Remaining independent 24/7 watchdog/boot recovery, log rotation and external monitoring not implemented in this release. Tests added; actual VPS/broker verification pending. Pull, test, restart BOT and discordbot.service; no Gateway restart.
