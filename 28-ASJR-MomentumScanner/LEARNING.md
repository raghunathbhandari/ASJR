# ASJR Momentum Scanner V2 — Learning and research notes

## Release 2.0.11 — continuous cached chart navigation

- Removed the chart-only date dropdown. Load all complete cached minute sessions up to the effective scanner cutoff (04:00–20:00 ET, or RTH-only). Open on the latest available session for the selected timeframe; explicitly identify it if earlier than the cutoff date. Drag horizontally, use the bottom scrollbar or Shift+wheel to move across cached sessions. Wheel zoom retains the cursor anchor; Latest restores the newest session; Fit all displays the entire cached range. Reload and timeframe/RTH changes preserve a historical time anchor when scrolled back, or open the latest session when already at the right edge.
- Compress overnight, holiday and uncached-day gaps, with dashed boundaries and UK date/time labels; retain actual elapsed time within sessions and never fabricate candles. Higher timeframes aggregate complete buckets separately by session. Per-date reference lines and estimated VWAP are clipped to that date, VWAP resets each session, labels identify the rightmost visible session only to avoid overlap. Existing Monk colors, signal date, crosshair, volume, eye and links are preserved.
- Backdate mode still ends at the selected cutoff; the viewer cannot scroll into future candles or change the scanner date. No additional IBKR/Yahoo requests, cache retention changes, or strategy changes. Added deterministic multi-session, cutoff, gap, aggregation, VWAP and scroll-boundary tests. Actual Windows chart interaction requires local review.

## Release 2.0.10 — high-contrast chart reference lines

- User verified the V2.0.9 chart opens and renders; reference lines were too similar to the green/purple candle theme. Reuses the actual ASJR_OrderFlow_v2/web/chart-core.js Monk and dark reference palette: PDH/PDL Monk red solid (#DB4B51); PMH/PML web blue dashed (#619BF1); ORH/ORL Monk gold dotted (#E8C64D); HOD/LOD web pale gold dash-dot (#FDE68A); estimated VWAP web warm gold solid (#D1B879); confirmed signal white dash-dot; last price web light grey dotted. Reference lines are thicker, with bold dark-backed labels and leaders to the actual level, including closely spaced levels near the bottom. Grid and crosshair remain neutral; candle and volume colors unchanged.
- Rendering only: no changes to scanner logic, cache, requests, timeframes, calculations or trading functionality. Deterministic palette contrast and level mapping checks added. Windows build/CI and actual PC appearance to be verified.

## Release 2.0.9 — local ASJR Candle Viewer

- Eye icon before the ticker in each V2 detail table opens a separate non-modal, read-only WinForms candle chart. Raw discovery, chart double-click (TradingView Web), Yahoo links, copy ticker/row and priority sorting remain unchanged; Ctrl+C excludes the action column. Keyboard Enter/Space on the eye and right-click menu also open the viewer. One viewer per scanner/ticker/date/mode; no extra IBKR or Yahoo requests. Reload cache is explicit, and is rejected if the scanner context changed.
- Design reference: our own `ASJR_OrderFlow_v2/web/chart-core.js`, `chart-panel.js`, `index.html`, `app.js`, `README.md` and `docs/16_FEATURE_PARITY.md` at 8cf6d106a6b2df9425d15a8123c5b370b54b3889. Adapted compact timeframe toolbar, selected candle OHLC/volume/change line, previous/next/latest navigation, fit, crosshair, price/time axes and dark green/purple colour scheme to a native GDI+ WinForms control. Hollow green/purple bodies follow the user's DeepChart visual preference, distinct from the external proprietary interface.
- Timeframes 1m / 5m / 15m / 30m / 1H from already collected minutes only; do not fabricate missing or incomplete buckets, align separately at 04:00, 09:30 and 16:00 ET. RTH-only toggle, date selector for retained cached sessions, wheel zoom, drag pan. First view uses current effective scanner date; no silent substitution when no bars exist; historical cutoff applies to all bars and dates. UK timestamps, ET session definitions. 4H/1D/1W chart modes not included in this session-focused viewer. Existing daily cache supplies dated prior daily H/L.
- Optional Levels/Labels/VWAP switches: prior daily PDH/PDL (date shown); observed premarket PMH/PML and RTH HOD/LOD marked * (not verified complete); ORH/ORL only after complete configured opening-range minute coverage. Strategy signal marker/level is the row's existing confirmed signal, shown only on its date. VWAP ~ uses RTH observed 1m typical price × volume, not exchange/tick VWAP; gaps break the plotted line. No POC/VAH/VAL, footprint, CVD, tick imbalance or order functionality inferred from OHLCV.
- Fix clipped headers on all scanner tabs: priority indicators on a separate line, measured minimum width using current font; Volume Spike (x), Today Vol and Breakout % fully spelled out. Horizontal scrolling may be necessary. No scanner logic, pacing, cache retention or enrichment changes.
- Tests: deterministic cutoff, full bucket aggregation, missing bars, prior daily / opening range levels, VWAP point count, eye column order and header labels. Windows CI and actual visual acceptance tracked on the release branch; no claim of visual validation until tested on PC.

## Release 2.0.8 — breakout / reversal decision-first scan

- Fast mode defaults to one extended-hours 1-minute snapshot (cold 1 D) plus daily history (45 calendar days cold, incremental/cache on later runs). Existing 5-day minute and all daily/5m disk cache data are retained; fast mode does not fetch extra prior minute sessions just to satisfy an unused window. Daily history supplies prior close, 14-day ATR and average daily volume. Price/momentum/volume use completed RTH minutes; cumulative volume requires a contiguous opening prefix. No intrabar execution/quotes or order requests.
- No 2-month 5-minute history or separate streaming quote is requested by default. Exact same-time RVOL remains N/A (not a proxy); enable Setup > Volume > LegacyRvolHistory=True to restore the original V1/V2 calculation and subscriptions. An enabled MinRVOL filter in any scanned tab automatically selects legacy mode for that cycle. Existing cache is never deleted. Fast default sorting replaces RVOL with today volume (Most Active: today volume, ATR, gain); custom saved priorities remain intact. Signal volume spike still uses preceding 20 one-minute bars.
- Fast full cycle prioritises ORB, RTH breakout, extreme reversal, volume breakout, HOD/LOD and VWAP candidates before other tabs, deduplicating contracts. Individual tab refresh remains independent. Rows publish in completed analysis batches; not gated on Yahoo, which receives the same priority order and continues asynchronously. Historical replay prepares RTH minutes once rather than sorting/filtering repeatedly at each minute.
- Paper port 4002 fast scan default 500 ms dispatch and at most five initial in flight; other ports or legacy mode retain at least 1000 ms and legacy cap three. Explicit IBKR pacing errors pause fresh history dispatch for 15 seconds; no immediate retry. Users' nondefault saved pacing survives migration. Global auto refresh remains five minutes. Performance logs reflect the two required timeframes and first calculated batch. No guarantee of timing or signal freshness: market data entitlement, sparse prints, holidays, and broker load apply.
- Reference: https://www.interactivebrokers.com/campus/ibkr-quant-news/ibkr-api-historical-data-how-to-download-bars-without-pacing-violations/ — one contract per request, cache/gap repair and small concurrency; soft throttling still applies to one-minute bars. Estimate 30 cold tickers: 60 requests instead of 90, ~30 seconds nominal dispatch at 500 ms plus response/analysis overhead. Must measure on paper gateway (4002).

## Release 2.0.7 — paced async requests and measured performance
Set General RequestIntervalMs=1000 (one-time migration of old shipped 1500 default; custom values retained, minimum 1000). Keep asynchronous IBKR requests and cap initial historical requests in flight at three; no new threads per ticker, no new scan subscriptions, no strategy, cache or refresh changes. Paper Gateway test required; increase interval in Setup General if provider throttles or trading application responsiveness deteriorates. Scan performance lines appear as each tab completes its selected data analysis, plus full cycle summary: selected date, discovery latency, discovered and over-limit tickers, fully reused/cold/existing with request counts, cache hits, reused streams, actual attempted and failed/empty history requests, cache planning wall time, history dispatch-to-last-response span, average finished request time, shared analysis batch compute time, data-ready elapsed. Shared timing/counters can appear in multiple tabs; do not sum per-tab durations. Yahoo remains independent. No current-data speed guarantee from CI.

## Release 2.0.6 — RTH Session Breakout diagnostics
Only RTH Session Breakout changed. Premarket high/low remain raw observed 04:00–09:30 Eastern range. PMH Distance % is the latest completed regular-session one-minute close versus PMH, signed, even when no qualified signal. PMH Break Level is shown whenever PMH available. Volume spike shows the confirmed signal volume, otherwise the latest attempted crossing volume or latest closed-minute volume (tooltip identifies basis). Signal Break %, Side and Signal UK remain unfilled without a confirmed signal; Qualification explains missing premarket, minimum move not reached, opening above trigger, missing adjacent candle, inadequate volume, or earlier live signal. The same thresholds (default 0.1% above PMH and 2x prior 20 observed minutes) are preserved. Confirm on an adjacent close crossing the configured threshold, so a shallow PMH crossing can qualify on the next candle when it reaches the threshold, while an already-above opening is not a fresh crossing. An unrelated missing minute earlier in the session no longer vetoes a later adjacent cross; do not infer a cross through a missing adjacent minute. Historical mode retains latest confirmed signal for the selected session; live retains five-minute recency. No changes to other tabs, cache, date mode, Yahoo or scanning. Actual screen data must be retested; no fabricated signals.

## Release 2.0.5 — latest Yahoo enrichment on every scan date
Date only controls candle-based calculations (including Market View's historical daily data); current IBKR discovery and current Yahoo news, revenue YoY and earnings operate identically on default and selected historical dates. Use the shared enrichment cache, real current time, provider refresh intervals and existing links/headline viewer. A manual scan, including a fast cache-only scan, queues enrichment at completion if needed; no extra IBKR automatic scans in Backdate Mode. The tab summary and historical archive explicitly identify Yahoo as latest available, not point-in-time historical data. The same freshness/missing-value rules apply in both modes. No changes to candle cache, strategy qualification, sort priorities or thresholds. Historical comparisons involving Yahoo data are mixed-time observations, not unbiased point-in-time backtests.

## Release 2.0.4 — shared candle cache / date-only change
Live and backdated scans use the same existing CandleCacheV2 folder and the same contract/timeframe OHLCV files (minute, daily, legacy RTH five-minute). Merge completed candles by timestamp; the selected cutoff only changes which candles are read, not the candle identity. Keep all previously fetched candles on disk to avoid discarding older backtest sessions; live processing still uses its original five observed sessions, 30 daily bars and 75-calendar-day 5m window. The small minute coverage metadata contains timestamps only, not candle data; sparse successful historical requests can be reused. Existing 2.0.3 date-specific candle files are migrated lazily per contract/timeframe and retired only after a successful shared write. Historical scan-result archives stay separate from live results. No scanner thresholds, qualification, discovery, UI, timing or backdate selection changes. Disk usage can grow as additional dates are fetched.

## Release 2.0.3
- Single folder, title version 2.0.3. Market View plus eleven scanners: added Gap Up/Down (IBKR HIGH_OPEN_GAP / LOW_OPEN_GAP; opening gap from RTH open vs previous completed close, defaults ±2%) and RTH Session Breakout (TOP_PERC_GAIN, 3% gain filter, premarket 04:00–09:30 Eastern, RTH completed 1m close crossing premarket high by 0.1%, volume ≥2x previous 20 observed minutes; at least 20 premarket bars and contiguous RTH prefix). PMH/PML columns; Gap % only visible on gap tabs. All existing 5/15/30m momentum columns retained. Verify codes with actual Gateway scanner parameters; provider permission/coverage can prevent results.
- Date menu: Enable Backdate + past US weekday, session cutoff automatic 16:00 Eastern (scheduled common early closes 13:00; holiday/unexpected closure data may be unavailable). Date 23 Dec uses 23 Dec premarket/RTH, never current quotes. Current IBKR raw discovery retained when available, otherwise current scan; not a historical universe/backtest. Backdate scans manual only; historical technical tables show latest qualified signal from entire selected session (live remains latest 5 minutes). Historical candles separate date-keyed files under CandleCacheV2, reuse compatible live cache before fetching; date-specific minute/daily/5m snapshots with IBKR explicit UTC end. Daily prior dates only; historical volume baseline uses completed 5m, price from 1m where available. Missing evidence N/A; historical news, earnings and fundamentals intentionally N/A, current links remain current. Market View uses selected as-of date with completed prior periods, and adjusted history is retrospective, not point-in-time vendor data. Backdate archive separate *.backdate.jsonl; no live archive contamination. No live orders.
- Logs wrap long lines; Follow latest can be disabled to inspect older text without auto-scroll. Current daily raw log file unchanged.
- Windows CI tests deterministic opening-range/premarket/date rules plus existing checks; real Gateway availability, historical candles, and UI need local validation.


Last updated: 27 December 2026 (UK). Read alongside [AI handover](AI_HANDOVER.md) and [README](README.md). These notes capture the design lessons and research definitions, not validated profitable trading strategies.

## Trading workflow

Market → Sector → Leaders → Direction → Location → Aggression. Market View gives context before scanning; the stock scanners generate candidates, not orders. A raw IBKR ranking is a discovery input; technical qualification is a separate completed-candle check. This supports the owner's later US-session trading schedule and research into afternoon reversals without assuming a reversal must occur.

## Scanner research

| Scanner | What the rule looks for | Limitation |
| --- | --- | --- |
| Top Gainers / Losers | Broker-ranked positive / negative movers and configurable threshold | Ranking can be stale outside market hours; a gap is not the same as current gain |
| Most Active | Broker-ranked activity | Volume alone gives no direction |
| ORB | Close crossing completed opening range; default 5 min | Requires contiguous RTH history and enough completed bars |
| VWAP | Close crossing session typical-price × minute-volume VWAP | Bar approximation, not tick-level VWAP |
| HOD / LOD | Close breaks earlier same-session high/low | Not the prior trading day's high/low |
| Extreme Reversal | ≥30 prior minutes, default 3% expansion from open, 0.5% pullback, close through previous bar's countertrend extreme | A reversal candidate, not proof of distribution or a tested afternoon fade |
| Volume Breakout | Close breaks prior 20-minute extreme, last minute volume ≥2× their average | Volume baseline is short and not time-of-day adjusted |

For breakout-style rules the default minimum move is 0.1% where applicable. Thresholds are configurable; ORB permits 1/5/15/30-minute opening range. Technical matches use the latest five-minute window of completed 1m signal times. ATR uses 14 true ranges from 15 completed daily bars. Missing settings/data must not be treated as passed. Candidate universe is the configured broker scanner pool, not every US stock.

## Historical calendar seasonality

Adjusted SPY and QQQ close-to-close returns, approximately 10 years:

- Month: adjacent completed calendar month ends, grouped by month number.
- Week: adjacent completed Monday-based week ends, grouped by a Monday's week-of-month.
- Day: previous-session close to current-session close grouped by weekday; not open-to-close or intraday direction.
- Report N, positive/negative/flat frequency and mean. Exclude incomplete periods and distinguish missing data. No expert score or external opinion is currently incorporated. More up/More down/Mixed is a historical description, not a forecast.

## Historical streak outlook

For each session t, compute its return from the prior adjusted close. Define consecutive up/down runs by sign; flat and missing observations interrupt runs. Take exact length 1, 2, 3, 4, 5, or 6+ as of t **before** viewing the next return. Use the compound move across those sessions (last six for 6+). At each historical position, record the next completed session's return if observable; do not select only runs that ended. Both continuation and reversal outcomes count.

For each direction/length:
- All: every eligible historical position.
- Strong: magnitude at least historical 75th percentile of the compound moves for the same bucket.
- Compare positive/negative next-session frequencies with unconditional all-session baseline for the same index; require ≥30 observations and ≥5 percentage-point directional uplift for a watch label.
- After an up streak: Sell-off watch or Uptrend continuation watch. After a down streak: Rebound watch or Downtrend continuation watch. Otherwise Low sample or No clear edge.

Example (illustrative only, **not actual SPY/QQQ data**): if a four-day strong-up subset has 40 observations and 24 next-day declines (60%), while usual down frequency is 46%, then 14 percentage points exceeds the watch threshold. That is a caution flag, not a 60% calibrated trading forecast. Magnitude of a daily decline is not implied. The current unresolved outcome is never used as a historical outcome.

### Research discipline / future validation

- The 75th percentile and 5pp/30 thresholds are developer-chosen research heuristics. A strong subset can be tiny and overlapping six-plus runs are dependent.
- The full historical table is descriptive. For an honest out-of-sample backtest, fit the percentile and threshold rules only on prior training data; evaluate later dates with expanding/rolling walk-forward windows, not today's fitted distribution on old trades.
- Compare against unconditional and simple buy/hold/continuation baselines; include confidence intervals, non-independent events, multiple-testing correction, regime changes and corporate-action/missing-session effects. SPY/QQQ are correlated, not two independent confirmations.
- Separate close-to-close outcomes from gaps and open-to-close outcomes; intraday trading requires its own entry/exit data, fees, slippage and risk validation. No daily streak statistic proves intraday profitability.
- Potential next research: stratify by return magnitude, volatility/range and proximity to levels, compare exact vs at-least streaks, and test weekly/monthly consecutive runs separately. These are proposed only, not implemented. Don't add execution logic based on this table.

## Reusable data and engineering lessons

- Use shared daily CSVs ([schema](MarketHistory/Daily/README.md)) across future ASJR research: calendar, streaks, gaps, daily volatility/ATR, trend and cross-index relationships. Store data provenance, exact sample dates, adjustment method and retrieval/as-of time for reproducible research. Do not mix price and adjusted-close units.
- Daily OHLCV cannot reconstruct real intraday candles or order flow. Shared daily cache (Yahoo SPY/QQQ) is distinct from IBKR contract cache (5 session dates of minute bars and 30 completed daily sessions).
- Do not publish vendor data into public Git without verified redistribution permission. Version the loader, data schema, research scripts and permitted artifacts; use a shared local or authorized source directory for data.
- "Bulk" is batched independent per-contract requests, not a broker multi-symbol history API. Group equivalent discovery queries and reuse cached history/enrichment; avoid escalating concurrency until actual measurements.
- Raw discovery appears early; missing history/enrichment should not hide the candidate or become a zero. Preserve timestamp and actual outcome in archive, including incomplete/failed states; never apply later enrichment retroactively.
- On this user's Gateway, `usdMarketCapAbove` was previously disabled (error 162); keep it optional and inspect actual scanner XML. Expected cancellation 365 may be ignored only for known cancelled request IDs.
- UI responsiveness is not proven by build success. Separate scanner from execution, respect Stop, keep last data and evaluate actual shared-Gateway impact with the paper client.
- UK timestamps for operator/logs; US Eastern session dates for market analysis; never hard-code the UK open time across daylight-saving transitions.

## Evidence ledger

As of source commit `8c43f5abf63a4be14abaf8b54e18725d4c02c15c`, [CI run](https://github.com/raghunathbhandari/ASJR/actions/runs/52089235164) passed Windows .NET 8 Release build (0 errors/warnings), C# deterministic tests and Python offline tests. This verifies software/arithmetic using fixtures, not actual prices, predictive value, Windows interaction, real IBKR permissions or timing. Real sample counts and frequencies are populated on the owner's PC when verified data is fetched. No live orders placed. Keep this evidence ledger current after actual paper and visual tests.

## Cache-first update

All source candle series are persistent, including legacy 5-minute raw OHLCV and all Yahoo Market View ETFs. Prefer complete cached data, small overlapping tail/gap requests, timestamp deduplication and atomic writes. Cache age alone does not prove coverage; inspect completed timestamps and reject incomplete or missing technical data. IBKR requests cover contiguous duration windows (some overlap is necessary); session holiday/early-close/no-trade gaps cannot always be distinguished from missing data. Test actual first-run vs repeated-run latency and request counts on paper Gateway 4002 before asserting a speed improvement.

Latest cache-first application-source commit `71ca0496b89ab2a7457b0bc09a7869cefe38ea25`: [Windows CI run 52095921596](https://github.com/raghunathbhandari/ASJR/actions/runs/52095921596) passed Release build (0 warnings/errors), C# cache/restart/gap tests and offline Python incremental CSV tests. Live data and scan timing are still pending paper/Windows validation.

## Release 2.0.1 — 27 December 2026

First numbered V2 test release. The main application title displays the assembly's three-part release version (ASJR Trading — Momentum Scanner V2 | Release 2.0.1); increment the single `Version` property in ASJR.Scanner.csproj for each subsequent release. Enabled and disabled buttons use readable theme-aware colours across all four themes; the disabled state retains non-interactive behavior. Market View moves History Bias and Historical Watch to the first **display** column, preserving ticker cell indexes, chart links, keyboard copy and context actions. No scanner/market calculations or cache behavior changed. Windows visual confirmation remains with the owner; draft PR #9 remains open for paper testing.

## Release 2.0.2 — 27 December 2026

Single project folder, `28-ASJR-MomentumScanner`, updated in place. No separate V1/V2 project folders or duplicate Git checkout. Previous versions remain in Git history; the legacy V1 view is still available from View. Version is displayed in the application title. Default sort/display priorities: Top Gainers Gain % descending, News descending, Today Vol descending; Top Losers Gain % ascending, News ascending, Today Vol descending; Most Active Today Vol, RVOL, ATR descending; ORB/VWAP/HOD/LOD/Extreme Reversal Strength %, RVOL, Volume Spike descending; Volume Breakout Volume Spike, RVOL, Strength % descending. Ticker always leads, technical Side, Level, Price, Signal UK follow the three priorities. Strategy-specific visible labels retain stable internal column names/copy/web links. One-time migration updates exact old defaults, preserves valid custom priorities and backs up INI. New `[UI] Browser` accepts System Default, Chrome, Edge or Firefox; explicit choices open that installed browser, not another silently. Set Chrome in Setup → UI to use the signed-in Chrome browser. No thresholds, candidate universe, technical calculations, caches or auto-scan timing changed. Gap Up/Down tabs remain proposed, not implemented. Test release on the existing feature branch; paper Gateway/Windows visual confirmation still pending.

