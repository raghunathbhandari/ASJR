# ASJR Momentum Scanner V2 — AI Handover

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


Last updated: 27 December 2026 (UK). This is the current handover for project 28 only; the VPS, OrderFlow, Analyst and other strategies are out of scope.

## Resume here

- Repository: `raghunathbhandari/ASJR`; branch `feature/momentum-scanner-v2`; [draft PR #9](https://github.com/raghunathbhandari/ASJR/pull/9) into main.
- Last tested application-source commit: `71ca0496b89ab2a7457b0bc09a7869cefe38ea25`. [Windows CI](https://github.com/raghunathbhandari/ASJR/actions/runs/52095921596) passed Release build (0 errors, 0 warnings), C# self-tests and offline Python calendar/streak/history tests. These are not live Gateway or UI tests.
- Status: implementation ready for owner testing, **not production-approved**. No live orders were submitted. Keep PR draft until the owner validates Paper Gateway and UI.
- Read [README](README.md), [Learning](LEARNING.md), [daily data contract](MarketHistory/Daily/README.md), and [repository Git safety handoff](../21-Documentation/GIT_SAFETY_HANDOFF.md) before changing code. Inspect current branch and source; this snapshot may become outdated.

## Owner requirements (preserve on every change)

1. Market View first, then Top Gainers, Top Losers, Most Active, ORB, VWAP, HOD / LOD, Extreme Reversal, Volume Breakout; keep the original V1 boards accessible via View.
2. Each scanner has its own settings, three readable summary lines and persistent three-level sorting; Ticker first, chosen priority columns next. First table is raw broker-ranked tickers immediately after discovery; second table retains every candidate with progressive metric enrichment and explicit status, including failures/loading. Sorting must not alter qualification.
3. Default one startup scan after handshake when auto is enabled; global 300-second cadence, per-tab manual refresh, global Start/Stop Auto Scan, no overlapping cycles. Stop releases scanner subscriptions and retains displayed rows; manual refresh stays possible.
4. Keep Segoe UI, spacious 38px rows, Monk (maroon/gold), Dark, Bright and Blue/Purple themes; preserve semantic cell colours at selection, copy ticker/row, Ctrl+C/Ctrl+Shift+C, TradingView **web** double-click, news/financials/earnings links, market heatmap/sector links, logs and connection display.
5. Read-only discovery: user trades through DeepChart/IBKR separately. Paper Gateway 4002, unique client ID (owner has used 20); no orders or live order testing from this scanner. Avoid interfering with the trading client. Do not increase pacing blindly.
6. No fabricated prices, matches, news, seasonality, or backtest outcomes. Use completed bars, show N/A/failed/stale, label UK times and compute RTH in US Eastern time.

## Source map

| File | Responsibility |
| --- | --- |
| MainForm.cs, MainForm.V2.cs, MainForm.MarketView.cs | Legacy/V2 views, raw/detail tables, links/copy, themes, sorting, Market View |
| ScannerManager.cs, IBConnection.cs | Connection/proxy callbacks, grouped broker discovery, request IDs, history/stream lifecycle, scan scheduler, throttling and background evaluation |
| V2.cs, V2History.cs | Independent profiles, qualification heuristics, aggregation, ATR; contract-level persistent minute/daily cache |
| MarketModel.cs, BoardSort.cs | Shared candle/legacy metrics and stable sort logic |
| Ini.cs, SetupForm.cs, ASJR.ini, Theme.cs | Settings, migration/backups, local configuration and presentation |
| YahooWorker.cs, yahoo_enrichment.py, sentiment-config.json | Shared provider enrichment/cache; keyword sentiment and financial/earnings data |
| MarketViewWorker.cs, market_overview.py | Independent background daily market/sector snapshot, calendar and historical streak statistics, reusable daily CSVs |
| AppLog.cs, ScanHistory.cs | Local UK-time diagnostics and append-only research archive |
| SelfTest.cs, ASJR.Scanner.csproj | Deterministic tests, .NET 8 Windows project and sidecar packaging |

## Runtime data and performance

Runtime root: `%LOCALAPPDATA%/ASJR/MomentumScanner/`. Keep ASJR.ini (and backups), SDK/lib path, scanner-parameters.xml, Logs/, ScanHistory/, CandleCacheV2/, Yahoo cache, market-view-cache.json and MarketHistory/Daily/ intact across builds. CandleCacheV2 is keyed by IBKR contract ID, retains up to five distinct Eastern minute session dates and 30 completed daily sessions. Initial history is 5 D minute / 45 D daily best-effort, not guaranteed complete. Locally aggregate completed 5/15/30/60-minute bars; legacy 5-minute feed still supports V1 RVOL/baseline. Identical scanner queries share discovery; one initial-history budget, capped at three concurrent requests, conservative default 1.5 s spacing. Cache reads, bounded pump and legacy metrics remain on the UI thread; technical evaluation and cache writes are background work. CSV daily history uses independent Yahoo requests, not IBKR. Read the data contract for reuse and permissions.


## Cache-first candle requests (all sources)

At startup and on every scanner cycle, read existing disk candles by contract ID/timeframe before asking the provider. Existing IBKR files in `%LOCALAPPDATA%/ASJR/MomentumScanner/CandleCacheV2/` remain compatible: `<conId>-minute.json` (up to five observed session dates), `<conId>-daily.json` (30 completed daily candles), and new `<conId>-5minute-rth.json` (legacy raw-volume RTH OHLCV, up to 75 calendar days so V1's volume baseline survives restarts). A new contract or insufficient configured baseline may require a full initial/backfill request; otherwise use the existing candles, skip the request when coverage is sufficient, or request only the missing tail/current-session gap plus a small overlap. Daily requests use missing recent date span plus overlap rather than 45 D routinely. The existing five-minute live history subscription is retained when one is already active; if a cached five-minute series is complete, no new history subscription is required until a later scan finds missing data. Merge by timestamp; exclude incomplete bars on disk; persist completed responses and received completed partial bars on cancellation where available. The raw five-minute volume is normalized only at metric calculation. Local higher-timeframe aggregation does not require provider requests. Logs identify cache hits and request duration. No extra request concurrency is added.

Yahoo Market View now writes daily OHLCV CSVs for every supported index and sector/industry ETF, not only SPY/QQQ. SPY/QQQ retain the approximately ten-year research window; the other 15 instruments initially request about 20 calendar days and retain accumulated rows. A complete recent cache can skip downloads, tails update with a small overlap, and a bounded repair window checks known internal date gaps against observed SPY/QQQ session dates. Corporate actions/revised adjusted closes can require a full refresh. No provider CSVs are committed to Git automatically.

Limitations: IBKR duration requests are continuous windows (may include some existing candles); there is no guarantee of exact per-minute holes-only retrieval, since IBKR can omit no-trade bars and there is no independent exchange holiday/early-close calendar. The planner checks the latest RTH session for holes; prior-date gaps/insufficient coverage may require wider backfill. Cache misses, invalid contents, a changed adjustment base, delayed/empty results and expired coverage can still require larger requests. Fresh broker discovery and quotes are independent; the cached data does not replace live market data or prove scan speed. Real cold-vs-warm performance and SDK duration compatibility need paper Gateway 4002 testing.

## Market View / research

Prior US session, strictly earlier than the current Eastern date; SPY/QQQ/DIA/IWM, all 11 SPDR sectors, SMH/IGV industry ETFs. Calendar: roughly 10 years of adjusted SPY/QQQ close returns for month, Monday-based week of month and weekday; only completed periods. Streak Outlook: exact 1–5 and 6+ daily same-direction streaks, all/strong subsets (historical 75th percentile absolute compounded return, last six for 6+), next-session up/down/flat frequencies, baseline, mean, N. Watch only with N ≥ 30 and directional frequency ≥ baseline + 5 percentage points. Not expert predictions, statistical significance or trade entries; "Sell-off watch" means potential negative close-to-close day, not necessarily a large decline.

Reusable daily CSVs for all Market View instruments are local, not committed to public Git. User requested reuse by other ASJR projects: use the same documented schema and `ASJR_MARKET_HISTORY_DIR` to point to an authorized shared directory. Git contains code and schema; vendor redistribution rights remain unverified. Do not silently publish data.

## Update and run on owner's Windows PC

Close the scanner first. Preserve local modifications; never reset/stash automatically. Run PowerShell:

```powershell
Set-Location "D:\Projects\ASJR"
if (git status --porcelain) { throw "Local changes detected. Commit or preserve them first." }
git fetch origin
if ($LASTEXITCODE -ne 0) { throw "Git fetch failed" }
git switch feature/momentum-scanner-v2
if ($LASTEXITCODE -ne 0) { throw "Branch switch failed" }
git pull --ff-only origin feature/momentum-scanner-v2
if ($LASTEXITCODE -ne 0) { throw "Git pull failed" }
Set-Location "28-ASJR-MomentumScanner"
dotnet build -c Release
if ($LASTEXITCODE -ne 0) { throw "Build failed" }
Start-Process ".\bin\Release\net8.0-windows\ASJR.Scanner.exe"
```

Install Windows .NET 8 SDK/Desktop Runtime, locally installed compatible IBKR C# API DLL, Python 3 and yfinance (`python -m pip install -U yfinance`). Set the correct DLL and Python executable in Setup. Do not store SDK binaries or credentials in Git.

## Next session: acceptance checklist

- [ ] Windows UI: first tab, three lines, table sizing, independent sorting/settings, V1 and all four themes; verify copy/column links/heatmap in web browser.
- [ ] Market View: first real Yahoo fetch, prior actual session/sector alignment, CSV creation/reuse and error/stale display; sample-check SPY/QQQ rows and calendar/streak figures independently.
- [ ] Paper 4002: read-only enabled, distinct client ID, handshake and scanner-parameters.xml; verify scan codes, filter support, data permissions and SDK callbacks.
- [ ] RTH: raw ticker list first; all enriched candidates retained; compare 1m history, ORB/VWAP/HOD/LOD/reversal/volume rules and ATR/RVOL against DeepChart, check no stale or incomplete matches.
- [ ] Time cold startup versus warm restart (same tickers); verify cache-hit logs, small tail requests and deliberately missing completed candles; time whole cycle/individual refresh; test no duplicate requests when >300s, Stop during scan, manual refresh while stopped, restart, reconnect, cache reuse, no subscription leakage and no duplicate archives.
- [ ] Confirm trading client remains responsive with scanner running; use paper only and no order placement as part of scanner tests. Record timestamps, counts, errors, latency and version; do not claim zero interference based on CI.
- [ ] Assess legacy 5m/V2 1m feed consolidation and UI-pump/cache read overhead after measurements; monitor disk size and entitlement/pacing issues.
- [ ] Update this handover, learning, README and PR with actual results. Do not merge until acceptance checks pass.

For each change: inspect source and Git state, preserve V1 and user runtime data, scope changes to this project, build/test, document observed results separately from assumptions, and avoid force-push or production/VPS changes.

## Release 2.0.1 — 27 December 2026

First numbered V2 test release. The main application title displays the assembly's three-part release version (ASJR Trading — Momentum Scanner V2 | Release 2.0.1); increment the single `Version` property in ASJR.Scanner.csproj for each subsequent release. Enabled and disabled buttons use readable theme-aware colours across all four themes; the disabled state retains non-interactive behavior. Market View moves History Bias and Historical Watch to the first **display** column, preserving ticker cell indexes, chart links, keyboard copy and context actions. No scanner/market calculations or cache behavior changed. Windows visual confirmation remains with the owner; draft PR #9 remains open for paper testing.

## Release 2.0.2 — 27 December 2026

Single project folder, `28-ASJR-MomentumScanner`, updated in place. No separate V1/V2 project folders or duplicate Git checkout. Previous versions remain in Git history; the legacy V1 view is still available from View. Version is displayed in the application title. Default sort/display priorities: Top Gainers Gain % descending, News descending, Today Vol descending; Top Losers Gain % ascending, News ascending, Today Vol descending; Most Active Today Vol, RVOL, ATR descending; ORB/VWAP/HOD/LOD/Extreme Reversal Strength %, RVOL, Volume Spike descending; Volume Breakout Volume Spike, RVOL, Strength % descending. Ticker always leads, technical Side, Level, Price, Signal UK follow the three priorities. Strategy-specific visible labels retain stable internal column names/copy/web links. One-time migration updates exact old defaults, preserves valid custom priorities and backs up INI. New `[UI] Browser` accepts System Default, Chrome, Edge or Firefox; explicit choices open that installed browser, not another silently. Set Chrome in Setup → UI to use the signed-in Chrome browser. No thresholds, candidate universe, technical calculations, caches or auto-scan timing changed. Gap Up/Down tabs remain proposed, not implemented. Test release on the existing feature branch; paper Gateway/Windows visual confirmation still pending.

