# ASJR Momentum Scanner — V1

**Latest UI:** see the [discovery-first workflow](#v1-discovery-first-workflow-latest-ui-supersedes-the-three-group-boards-above) at the end of this guide. The older three-board instructions below are retained for reference.

Windows desktop watchlist discovery, separate from DeepChart charting and IBKR order execution. **No order-placement methods or automated trades.** No traditional momentum indicators are required.

## Quick start

1. Install .NET 8 SDK (Windows) and the official IBKR TWS API C# package: https://www.interactivebrokers.com/campus/ibkr-api-page/
2. In the folder run `dotnet build -c Release`, or open `ASJR.Scanner.csproj` in Visual Studio. The result is `bin/Release/net8.0-windows/ASJR.Scanner.exe` (requires .NET Desktop Runtime 8).
3. Start IB Gateway manually. Enable socket clients and **Read-Only API**; choose a unique client ID. Default port 4002 is paper; change to 4001 for live if desired. No credentials go into this application.
4. Launch ASJR.Scanner.exe. The main form opens with three empty boards. Open Setup to set your actual C# SDK DLL's absolute path (typically CSharpAPI.dll, name varies by SDK). Keep any dependencies next to your DLL. Alternatively copy the locally installed DLL/dependencies to `%LOCALAPPDATA%/ASJR/MomentumScanner/lib/`. Do not distribute the broker SDK in this repository.
5. Confirm the Setup form; the app saves `%LOCALAPPDATA%/ASJR/MomentumScanner/ASJR.ini` and reconnects. The bundled INI is a template, not overwritten on subsequent releases. File → Open settings folder opens the location. The API is loaded at runtime and uses a callback proxy to avoid generating a version-specific EWrapper implementation. A compatible IBKR C# SDK and running Gateway are required for live operation.
6. Inspect the status line; IBKR returns supported scan metadata to `scanner-parameters.xml`. Check actual scan codes and permissions, and edit the three groups in Setup. No need for a second dxFeed subscription for this app; API-compatible IBKR Level 1 data is required for real-time quotes and history. Basic scanner discovery alone does not require that subscription.
7. Double-click a ticker to copy the symbol into DeepChart. Confirm Direction → Location → Aggression and manage execution outside the scanner.

## Boards

Each group uses editable IBKR scanner subscriptions, a deduplicated candidate pool and a configurable top-N limit (default ten). A symbol may appear in more than one board; it consumes one quote/history subscription.

| Group | Default discovery | Local sorting |
| --- | --- | --- |
| Gap Up | TOP_OPEN_PERC_GAIN | Opening gap descending (positive magnitude ≥ 1%) |
| Momentum | HOT_BY_VOLUME, TOP_PERC_GAIN, TOP_PERC_LOSE | Absolute 15-minute return descending (≥ 0.5%, both directions) |
| Gap Down | TOP_OPEN_PERC_LOSE | Opening gap ascending (negative magnitude ≥ 1%) |

Codes are candidate defaults pending actual Gateway scanner XML confirmation; invalid codes produce visible errors rather than synthetic results. This is not a market-wide tick stream. Broker scanner refresh is asynchronous; the display uses its own reload interval. Candidate pools are limited by candidate counts and a fair group-round-robin subscription cap. Request pacing and filters are configurable; tune under your actual IBKR limits. The max data subscription setting is an app cap, not the number of lines your IBKR account is guaranteed.

## Columns and definitions

- Ticker, latest price, gain from previous RTH close, dollar change from today's RTH open and opening gap percentage.
- 5, 15 and 30 minute returns: calculated using completed, contiguous regular-hours five-minute bars. Momentum is signed in the grid and absolute by default for Group B. No incomplete bar or future bar included.
- Today's volume: sum of **completed RTH five-minute bars** from today's 09:30 ET open. It updates as bars complete, not on every trade. Avg Vol: mean of configured prior full regular sessions (default 20; short sessions excluded). If history is incomplete, unavailable or shorter than that baseline, show N/A. Increase history duration if needed. Confirm historical volume is in shares in Gateway settings; HistoricalVolumeMultiplier allows explicit normalization; no mixing of streaming and historical volume units.
- RVOL: today's cumulative completed-bar volume divided by average cumulative volume at the same elapsed RTH bar count, using those same prior full days. No denominator = N/A. This excludes premarket activity.
- Price uses live last trade when the feed is confirmed live, recent and current-session history exists; otherwise a current-session completed close is clearly marked HIST / WAIT / STALE. No delayed tick is silently treated as live. US/Eastern session calculations, not UK fixed open times; V1 has no standalone exchange holiday/early-close calendar. Rates on corporate-action dates may be affected by broker adjustments; verify with chart.
- Gap needs an observed 09:30 ET bar and previous contiguous normal/half-day close. Data needs at least one complete bar, so gap board does not claim an opening price before 09:35 ET. A stock may disappear if its data is not available.
- News Score (0–10) and latest reported revenue growth YoY %: optional enrichment from a local JSON file, **not computed by IBKR**. No automated news scoring or fundamental-data retrieval has been implemented yet. Missing, invalid or stale fields show N/A. See enrichment.example.json (empty, intentionally).
- Scores, candidate lists and gap thresholds are research heuristics, not win probabilities or executable signals.

## Setup / INI

The Setup form exposes every supplied INI key, grouped by section. Edit scan codes (comma-separated), scan instrument, location, ranking mode, constraints, market data type, history and refresh options. Additional broker scanner filter tags can be added in each group using `Filter.<IBKR tag>=value`; consult scanner-parameters.xml for valid tags. MinMarketCap is sent as usdMarketCapAbove to IBKR when nonzero. All filter values are optional, zero means disabled; thresholds are magnitudes. UI supports market data type 1/2/3/4 (live/frozen/delayed/delayed frozen), but history fallback is visibly marked. Broker/API errors and disconnections appear in status. Reconnect manually via menu; no passwords are stored. No existing ASJR/VPS files need to change.

For enrichment file, each JSON object may have symbol, newsScore, newsAt (ISO UTC), newsSource, revenueGrowth (percentage points, i.e. 12.4 = +12.4%), revenueAt (publication time ISO UTC), revenueSource. Keep only licensed/authorized source references and values; don't store private data in Git.

## Validation

Run local arithmetic/config checks from the Windows build directory:
`ASJR.Scanner.exe --self-test`

Manual integration checklist: connect in read-only mode; confirm scanner-parameters.xml generated; verify scan codes on your Gateway; compare 3 known stocks' prior close, session open, latest price and completed 5-minute volume against DeepChart; verify RVOL baseline; disconnect/reconnect; modify INI through Setup; check no placeholders presented as real data. Confirm news/fundamentals JSON values and timestamps if supplied.

**Delivery status:** source implementation, not a compiled EXE. The development environment has no .NET SDK or Windows UI runtime; compilation, live Gateway behavior, exact SDK compatibility and performance are unverified. The SDK is deliberately not vendored. A Windows build and Gateway smoke test are the next steps.

Official docs: [Market scanner subscriptions](https://www.interactivebrokers.com/docs/tws-api/doc/market-scanner/subscription) · [Historical bars](https://www.interactivebrokers.com/docs/tws-api/doc/md/historical-bars) · [Streaming data](https://www.interactivebrokers.com/docs/tws-api/doc/md/streaming-data).

Part of ASJR Mission 300: discover opportunities; do not replace the existing execution strategy.

## V1 UI update — connection indicator, logs and themes

- Connection → Start / Check Connection: checks the INI host and port (one TCP probe, timeout 4 seconds), then initiates the IBKR API handshake. Startup does this automatically when AutoConnect=True. A successful TCP probe only proves reachability, not an authenticated API connection. The top-right indicator displays red disconnected/failed, amber connecting/port open/handshake/degraded, green only after IBKR nextValidId. If the API DLL is missing or incompatible the indicator distinguishes port open from API failure. A 20-second connection-attempt watchdog exposes stalled handshakes. Click the indicator, Logs menu or bottom View Logs link for live diagnostics. On IBKR upstream loss or data-loss recovery, reconnect to restore subscriptions as indicated.
- Logs include UK date/time with UTC offset, connection attempts, SDK and broker errors, scanner subscriptions/results and history request completion. Session viewer retains the latest 2,500 lines; daily text files are under `%LOCALAPPDATA%/ASJR/MomentumScanner/Logs/`. View, copy, or open the log directory. No per-tick logging.
- Theme menu supports Monk (default), Dark, Bright and Blue/Purple, applied immediately to the dashboard and dialogs. The selection is saved in the existing local ASJR.ini under [UI] Theme; older INIs get a default without resetting connection settings.
- Rebuild and launch on Windows to validate the UI and actual IBKR connection. No automatic orders, no changes to other ASJR folders.

## V1 discovery-first workflow (latest UI; supersedes the three-group boards above)

The first table shows raw IBKR-ranked tickers from TOP_PERC_GAIN and MOST_ACTIVE as soon as each scan batch completes, independent of quotes and historical candles. The second table shows the deduplicated union, with source, usual price/volume/enrichment columns, and visible request progress. No prior-session candle substitution. When no current regular-session candle exists, headers say so and price/candle/volume metrics remain N/A; the raw ticker list remains useful even during holidays. Broker scanner results may themselves reflect stale market activity outside regular hours.

The new [Discovery] INI section stores GainersScanCode, MostActiveScanCode, Instrument, LocationCode, ResultsPerScan (10), Sort (ScannerRank/GainDesc/MomentumAbs/VolumeDesc), AutoRescan (True), RescanIntervalSeconds (60), ScanTimeoutSeconds (30) and HistoryTimeoutSeconds (60). Existing saved INIs are migrated with a backup, retaining SDK settings. Old group settings are not used by this UI. Other common filters and volume settings remain. The scanner subscriptions are cancelled after initial scannerDataEnd; next cycle starts only after both scanner results and each selected ticker's initial history are ready, failed or timed out, plus the configured interval. Rescan now is available during the wait; no overlapping scan cycles. If a ticker remains in the candidate pool its existing stream is retained. The normal table render interval is separate (General RefreshInterval). Raw and history-completion events trigger immediate UI refresh. Discovery results above the configured data subscription cap remain visible with the limit status.

Google.Protobuf 3.30.0 is now an explicit NuGet dependency, matching the SDK assembly requirement verified on the user's Windows setup. The updated workflow still needs a Windows compile and live callback test.


## V1 momentum preset (current)

Setup has separate **Gainers Scanner** and **Most Active Scanner** tabs. Each has independent ScanCode, Instrument, LocationCode, ResultsPerScan, MinPrice, MaxPrice, MinAverageVolume (shares), MinTodayVolume (shares), MinGainPercent (percentage points), and MinMarketCap (USD). Zero disables a broker threshold. Both default to 20 rows, $20 minimum price, 1,000,000 average shares and $1,000,000,000 minimum capitalisation. Gainers uses TOP_PERC_GAIN and 3% minimum change; Most Active uses MOST_ACTIVE and no minimum change. Additional Filter.<tag> settings are per scanner; built-in fields take precedence. Price and today volume use ScannerSubscription fields; average volume, gain and cap use avgVolumeAbove, changePercAbove and usdMarketCapAbove tags. IBKR entitlement and filter support must be validated against actual Gateway scanner-parameters.xml and results. Scan Cycle retains the common 60-second post-completion wait and manual Rescan. First launch after upgrade backs up the runtime INI, applies the agreed preset once, and preserves connection, SDK, theme and unrelated settings. Existing custom scanner thresholds are superseded by the preset; other custom tags are retained per scanner. Subsequent user changes persist.

The raw scanner header has three lines: status and applied parameters for each scan. The second board retains all discovered tickers. The third board displays up to 10 fresh current-session momentum candidates; scoring counts seven available checks met: 2% opening gap, 0.3%/0.5%/1% change over 5/15/30 minutes, 2x time-matched RVOL, 7/10 news, positive revenue growth. A candidate needs at least one qualifying momentum window, a price and a completed candle no older than 10 minutes. Rank by checks met then 15-minute change then RVOL. Unknown inputs are not treated as confirmed positive; Known /7 counts available inputs. News/revenue still require supplied fresh enrichment; the score is not a probability. Outside current-session data, no shortlist is fabricated. All thresholds are configurable in Momentum. Right-click any row for Copy ticker or Copy row; Ctrl+C copies the visible row, Ctrl+Shift+C copies the ticker, and double-click a ticker for quick copy to DeepChart. Live Windows testing remains required.


## V1 bulk history update

General → HistoryBatchSize=5 and MaxInitialHistoryInFlight=10 control batches of independent quote/history requests; RequestIntervalMs=1500 is the minimum gap between batches. This is not a single multi-symbol history call: each contract still has its own IBKR request ID and completion. Retained live subscriptions are reused; only new or failed histories need a request. The raw list remains immediate and each initial history completion updates the details and shortlist. Event processing uses a 100ms timer and a bounded 40ms callback-drain budget. Cycle duration is displayed and logged. The default dispatch time for 38 new tickers, assuming all batches have free concurrency, is about 10.5 seconds versus 55.5 seconds before; actual completion depends on Gateway, permissions, pacing, history response size and network. Do not increase concurrency blindly. Existing INIs receive new settings without resetting connection or scanner settings. New installs default MinMarketCap=0 because the user's Gateway returned 162: usdMarketCapAbove is disabled; it remains optional. Expected cancel error 365 is ignored.

News and revenue scoring remain external enrichment, not an active news API or sentiment model. NewsScore 0–10 must be supplied with NewsSource and a timestamp no older than MaxNewsAgeHours (24); >=7 meets one of seven momentum checks. Revenue growth also requires a source and a recent timestamp, and positive growth meets one check. Missing or stale inputs are N/A and counted as unknown, not negative news. The current score is an unvalidated checklist, not a prediction.


## Yahoo Finance enrichment (independent background worker)

Install Python 3 and run `python -m pip install -U yfinance` on the Windows PC. Setup → Enrichment: YahooEnabled=True, PythonExecutable=python (or full path to python.exe), YahooWorkers=10, NewsRefreshMinutes=5, EarningsRefreshMinutes=60, FinancialRefreshMinutes=1440, YahooTimeoutSeconds=180, FallbackTickers (optional comma-separated manual ticker list). The Python sidecar streams partial category results immediately, final JSON results and activity logs per ticker to the Windows EXE; failures do not block IBKR. The ticker detail and momentum boards put News Sentiment, Rev YoY %, and Earnings immediately after Ticker. On holidays the detail board still populates Yahoo columns independently. On disconnect the last locally discovered symbols or manually entered fallback tickers are displayed as cached/manual, never as live rankings. IBKR fields remain N/A; no momentum shortlist is produced without qualifying fresh candles.

The supplied exact SENTIMENT_CONFIG is copied on first launch to the runtime settings folder as sentiment-config.json, including SECTOR_TO_ETF under sector_to_etf. The algorithm uses the user's substring-matching, including intentionally overlapping weights, averages up to ten distinct recent headlines and summaries, and labels >0.05 positive, <-0.05 negative, otherwise neutral. No recent news means N/A, not neutral. News age defaults to 24 hours. Double-click the News cell for source headlines/links. News "+" meets the existing one momentum news check; no artificial 0–10 conversion is applied. Manual enrichment.json remains a fallback. Earnings display separately estimated EPS, upcoming date and latest quarter EPS surprise calculated from reported actual and estimate (not necessarily a newly released result). Revenue YoY is based on quarterly total revenue against the comparable quarter a year earlier; if unavailable, Yahoo's revenueGrowth field is a provider-reported fallback and quarter is identified as unverified in the tooltip. EPS estimate is not revenue and is not used as a cross-stock strength score. Sector ETF and net income are available in the revenue tooltip when returned. Logs include worker starts, per-ticker requests, cache hits, completion, errors and batch counts. Cache and keyword config stay in local settings; no Yahoo credentials stored. Yahoo Finance access via yfinance is unofficial and may be delayed/rate-limited; verify actual market and company filings separately. Windows/live data testing required.

Yahoo status cells: initial N/A (not yet searched); Fetching while a category request is active; numeric result when available; No News/No Revenue/No Earnings on a successful completed search returning no usable data; Not Applicable for confirmed ETF/fund company metrics; Failed when the request throws; Stale when cached values expire. Prior still-fresh values are retained during refresh or temporary errors. The per-ticker activity log records each completed outcome. Legacy cached records with check times infer their outcome until refreshed.

Dashboard appearance: native WinForms with web-dashboard-style separate panels, slightly larger Segoe UI typography, padded alternating table rows, subtle horizontal dividers, theme-matched selection and flat controls. Setup → UI → FontSize defaults to 10 pt and is clamped to 9–13. All four themes, copy menus, scanner logic and data collection remain unchanged. The log window uses slightly larger monospaced text.

Navigation shortcuts: double-click a ticker in any table to open its TradingView chart (known IBKR primary exchanges are mapped; otherwise TradingView resolves the bare symbol). Double-click News Sentiment, Rev YoY or Earnings to open the ticker's Yahoo Finance news page. Right-click for Copy ticker, Copy row, TradingView chart, Yahoo news, Yahoo financials, or the previously fetched scored headlines (details/shortlist); Ctrl+C and Ctrl+Shift+C still copy row/ticker. Top menu Heatmap opens the TradingView stock heatmap, Sector Gainers opens US sector performance; sort the Change % column as desired. Links open in the default browser and are logged; no trading or data requests are added to the scanner.
