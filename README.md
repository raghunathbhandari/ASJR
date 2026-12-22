# ASJR Trading — Algorithmic Trading Research & Market Intelligence

**Python trading research • Quantitative strategy development • Market-data engineering • Broker/API integration • TradingView Pine Script • AI-assisted analysis**

ASJR is a personally developed, evolving research and automation project for **US equities, index futures and selected other markets**. It brings together market-data collection, systematic signal generation, indicator research, historical backtesting, chart visualisation, watchlist screening and broker-connected alert workflows.

The project is designed around a practical research loop:

**Market context → Candidate discovery → Rules-based setup → Entry/exit simulation → Risk review → Chart validation → Iteration**

> **Project status:** Active development and experimentation. The repository contains working Python implementations, research prototypes, historical datasets, test suites and Pine Script source. **A strategy being implemented, backtested or alerted does not mean it is profitable, independently validated, deployed live or placing orders.** Individual folders document their own assumptions and validation status.

> **Folder numbering preview — not production-ready.** This branch reorganises folders without migrating runtime imports, services or external VPS scripts. Do not deploy or merge before completing the [migration checklist](26-Documentation/FOLDER_NUMBERING_MIGRATION.md).

## Numbered folders

- [01-Statistical-Arbitrage](01-Statistical-Arbitrage/)
- [02-Mean-Reversion](02-Mean-Reversion/)
- [03-Momentum](03-Momentum/)
- [04-Market-Making](04-Market-Making/)
- [05-Pairs-Trading](05-Pairs-Trading/)
- [06-Trend-Following](06-Trend-Following/)
- [07-Multi-Factor-Investing](07-Multi-Factor-Investing/)
- [08-Order-Flow-Imbalance](08-Order-Flow-Imbalance/)
- [09-Seasonality](09-Seasonality/)
- [10-Event-Driven-Trading](10-Event-Driven-Trading/)
- [11-ASJR_Analyst](11-ASJR_Analyst/)
- [12-ASJR - Small Repeatable (Casion Mdel)](12-ASJR%20-%20Small%20Repeatable%20%28Casion%20Mdel%29/)
- [13-ASJR 360 View](13-ASJR%20360%20View/)
- [14-ASJR-GEX](14-ASJR-GEX/)
- [15-ASJR-Gann-Swing](15-ASJR-Gann-Swing/)
- [16-ASJR-MDB](16-ASJR-MDB/)
- [17-ASJR-Orderflowwith-History](17-ASJR-Orderflowwith-History/)
- [18-ASJR-Three-Candle-Original](18-ASJR-Three-Candle-Original/)
- [19-ASJR_OrderFlow_v1](19-ASJR_OrderFlow_v1/)
- [20-ASJR_OrderFlow_v2](20-ASJR_OrderFlow_v2/)
- [21-ASJR_SharedData](21-ASJR_SharedData/)
- [22-AlgoWithRenko](22-AlgoWithRenko/)
- [23-Backtesting](23-Backtesting/)
- [24-Candle Patterns](24-Candle%20Patterns/)
- [25-Design](25-Design/)
- [26-Documentation](26-Documentation/)
- [27-Gann Ideas](27-Gann%20Ideas/)
- [28-Gann](28-Gann/)
- [29-Renko](29-Renko/)
- [30-Rudra-DDB](30-Rudra-DDB/)
- [31-Rudra-FirstGreenEntry](31-Rudra-FirstGreenEntry/)
- [32-Rudra-HotSectorHotStock](32-Rudra-HotSectorHotStock/)
- [33-RudraEMA5](33-RudraEMA5/)
- [34-RudraScanner](34-RudraScanner/)
- [35-TradingChartLab](35-TradingChartLab/)
- [36-Volume Delta Pressure](36-Volume%20Delta%20Pressure/)
- [37-three_candle](37-three_candle/)
- [38-utils](38-utils/)

## Contents

- [Rudra-FirstGreenEntry — first green 5m BUY, initial SL −1%, +2% trail activation, 0.2% trailing; COHR November study](31-Rudra-FirstGreenEntry/README.md)

- [RudraEMA5 V2/V3 — seven-stock interactive dashboard, Sep–Nov UK date-wise backtests](33-RudraEMA5/dashboard/README.md) · [Six-stock research report](33-RudraEMA5/results/RudraEMA5_6stocks_3months_RESEARCH_REPORT.md) · [Offline dashboard](33-RudraEMA5/dashboard-offline.html)

- [Rudra-HotSectorHotStock — 9:35 ET sector ETF + IBKR stock scanner momentum strategy](32-Rudra-HotSectorHotStock/README.md)

- [ASJR Three-Candle — original equity strategy, September 2026 results and refinement](18-ASJR-Three-Candle-Original/README.md)
- [ASJR Trading Chart Lab — interactive MES price/VWAP, zoom, BUY/EXIT and strategy library](35-TradingChartLab/README.md)
- [Mean Reversal](23-Backtesting/MeanReversal/)
- [MA Golden Cross (EMA9/EMA21)](37-three_candle/ma_strategy_v2.py)
- [Bollinger Band](23-Backtesting/MeanReversal/bb_mean_reversal_backtest.py)
- [VWAP/MA Trend Following](23-Backtesting/VWAP_EMA9/)
- [4% Up/Down — 4% Down Alert](11-ASJR_Analyst/Strategies/MeanReversal4Pct/README.md)
- [Tickers 360 Analysis](11-ASJR_Analyst/README.md)
- [AI Automation](34-RudraScanner/FINAL_RESEARCH_AND_ALERT_GUIDE.md)
- [VPS Bridge Automation](34-RudraScanner/ResearchBridge/README.md)
- [Daily DataLake & Data Import Preparation](11-ASJR_Analyst/README.md)
- [Linux VPS Server Automation](37-three_candle/RUDRA_DOWNLOADER_GUIDE.md)
- [IBKR / IB Gateway Automation](23-Backtesting/DataLoader/IBKR_24H_IMPORT.md)
- [ASJR Renko V4 — scroll-aware contiguous bricks](29-Renko/README.md)
- [AlgoWithRenko — MES 20-point Renko Swing Strategy (rules, backtests, chart)](22-AlgoWithRenko/README.md)
- [ASJR Volume Delta Pressure V2 — 12-zone pressure with EMA9/EMA21/EMA200](36-Volume%20Delta%20Pressure/README.md)
- [ASJR 360 View V5 — responsive EMA21 trend colouring and two-row dashboard](13-ASJR%20360%20View/README.md)
- [ASJR Gann Swing V2 — diagonal swing + purple High/Low step overlay](15-ASJR-Gann-Swing/README.md)
- [ASJR Monk (Lama) colour guide — default editable palette](25-Design/ASJR_Monk_Lama_Colors.md)

- [Technology and architecture](#technology-and-architecture)
- [Strategy catalogue and entry/exit rules](#strategy-catalogue-and-entryexit-rules)
- [Three-Candle research](#three-candle-research)
- [Gann price levels and price-action research](#gann-price-levels-and-price-action-research)
- [Gann time cycles and Time = Price](#gann-time-cycles-and-time--price)
- [Gann learning and historical studies](#gann-learning-and-historical-studies)
- [Books and further reading](#books-and-further-reading)
- [Research references and source material](#research-references-and-source-material)
- [TradingView Pine Scripts](#tradingview-pine-scripts)
- [Rudra scanner, DDB and market intelligence](#rudra-scanner-ddb-and-market-intelligence)
- [Data engineering, testing and reproducibility](#data-engineering-testing-and-reproducibility)
- [Getting started](#getting-started)
- [Research limitations and disclaimer](#research-limitations-and-disclaimer)

**Visual design:** [ASJR Monk (Lama) colour palette](25-Design/ASJR_Monk_Lama_Colors.md) supplies default adjustable indicator colours; a requested colour (such as the Gann Swing High/Low purple) takes priority.

## Technology and architecture

| Area | Tools / approach |
| --- | --- |
| Core research | **Python**, Pandas, NumPy, notebooks, rules-based OHLCV analysis |
| Market data | **Interactive Brokers (IBKR)** APIs/Gateway, Yahoo Finance / yfinance, historical CSV datasets |
| Broker / provider integration | Data retrieval, scanner inputs, market-session processing and broker-connected research/alert pipelines |
| Technical indicators | EMA, VWAP, Bollinger Bands, RSI, ADX, ATR, RVOL, price structure, candlestick patterns and Gann levels |
| Backtesting | Historical replay, next-bar execution assumptions, structural stops, R-multiple tracking, trailing exits, MFE/MAE, diagnostics |
| Charts | Matplotlib, mplfinance, notebook charts, **TradingView Pine Script v6** |
| Automation / reporting | Scheduled or on-demand scans, Discord-oriented alert/report integrations, JSON/CSV research outputs |
| Engineering | Modular Python components, test suites, Git/GitHub version control, Linux/VPS operating workflows |
| AI research | AI-assisted market-context interpretation, strategy prototyping and analysis; numerical rules and backtests remain independently inspectable |

**Design principle:** Separate *discovery*, *signal confirmation*, *simulated execution* and *actual broker execution*. Avoid treating a price touch, a visual chart signal or an AI assessment as a filled trade.

## Repository map

| Location | Purpose |
| --- | --- |
| [`three_candle/`](37-three_candle/) | Three-candle strategies, MES/NQ/Gold research, MA strategies, market structure, archived backtests and results |
| [`Backtesting/`](23-Backtesting/) | Bollinger reversion, session breakout, VWAP/EMA signal research and market-data loaders |
| [`RudraScanner/`](34-RudraScanner/) | IBKR scanner research, momentum rankings, premarket RVOL, DDB watch rules, Gann retest experiments and unit tests |
| [`ASJR_Analyst/`](11-ASJR_Analyst/) | Analyst pipeline, strategy-specific alerts, market-data processing, configuration and tests |
| [`Gann%20Ideas/`](27-Gann%20Ideas/) | Gann price/time-cycle Pine indicators, mathematical study notes and reference tests |
| [`Candle%20Patterns/`](24-Candle%20Patterns/) | Pine v6 candlestick-pattern overlay with Three-Candle and Gann confluence options |
| [`Renko/`](29-Renko/) | ASJR Renko V4 Pine v6: contiguous green/red price bricks, scroll/zoom-aware historical reconstruction, intraday and daily charts; prior versions preserved |
| [`Gann/`](28-Gann/) | Gann book studies and research/source-comparison notes |
| [`Rudra-DDB/Gann/`](30-Rudra-DDB/Gann/) | Fixed-anchor INTC Gann research, daily records and historical study |
| [`utils/asjr_small_repeatable_v1.py`](38-utils/asjr_small_repeatable_v1.py) | EMA/VWAP pullback research and signal diagnostics |
| [`ASJR - Small Repeatable (Casion Mdel)/`](12-ASJR%20-%20Small%20Repeatable%20%28Casion%20Mdel%29/) | Small Repeatable (Casino Model) strategy, manual test and notebook |

## Strategy catalogue and entry/exit rules

**Status key:** *Alert/watch* = signals or decision support, **not** automatic orders. *Backtest/research* = simulated or exploratory logic, **not** verified live results. Each linked source or strategy document is the authority for its particular version.

| Strategy | Core entry / trigger | Exit, stop or outcome model | Implementation |
| --- | --- | --- | --- |
| **ASJR Small Repeatable V1** | 5m directional EMA/VWAP regime; pullback to EMA area, confirmation candle and break of its high/low; first two signals per episode | Candidate diagnostics (MFE/MAE), optional R/R evaluation and chart review; no final optimised trade contract | [Code](12-ASJR%20-%20Small%20Repeatable%20%28Casion%20Mdel%29/asjr_small_repeatable_v1.py) · [Test](12-ASJR%20-%20Small%20Repeatable%20%28Casion%20Mdel%29/test_small_repeatable.py) · [Strategy README](12-ASJR%20-%20Small%20Repeatable%20%28Casion%20Mdel%29/README.md) |
| **Rudra Three-Candle — causal V1** | 5m bullish C2 with lower rejection wick, C1-low sweep and reclaim; after C2 closes, stop-buy at C2 body top on C3 break | Initial SL at C2 open; R-based step trail, effective on later bars; conservative same-bar ambiguity treatment | [Code](37-three_candle/three_candle_v1.py) · [Entry guide](37-three_candle/V1_ENTRY_GUIDE.md) |
| **Three-Candle pattern / V2 structure research** | C1 range → C2 liquidity sweep → C3 body-break confirmation; alternative relaxed, structure/CHOCH/BOS and location filters under study | Variant-dependent structural stop and step-trail or research outcomes; distinguish candidates from executable fills | [Learning engine](37-three_candle/three_candle_learing.py) · [Structure](37-three_candle/market_structure_v2.py) |
| **Rudra-Gold V2** | Complete 15m C1/C2/C3 from 5m data; C2 sweeps previous high/low, C3 confirms, enter at C4 open | SL at C2 extreme, reject risk over 0.20%; experiment with step, confirmed swing or partial+swing exits | [Backtest](37-three_candle/backtest_gold_v2.py) · [Rules](37-three_candle/GOLD_V2_BACKTEST.md) |
| **MA Strategy V1** | Independent MES moving-average alignment / slope setup, using IBKR history; BUY-side research | Configurable 1R protective stop and step trail, EMA9 exit or fixed-R target | [Code](37-three_candle/ma_strategy_v1.py) |
| **MA Strategy V2** | EMA9 crosses EMA21; both 3-bar slopes agree, RSI14 above/below 50, ADX14 >20 and rising | Next-candle-open research entry, fixed-point initial SL and simulated exits | [Code](37-three_candle/ma_strategy_v2.py) |
| **Rudra Reversal 1H** | Long-only: at least two of last three completed 1H candles touch/near lower BB(20,2); 0.15% tolerance and minimum 20% range-depth filter | Reference entry at signal close; exit at/near upper BB; maximum two reconstructed positions per ticker | [Code](11-ASJR_Analyst/Strategies/RudraReversal1H/rudra_reversal.py) |
| **4% Mean Reversal alert** | First completed 5m candle down at least 4% from the *previous completed daily close* | Watch levels: **SL -1%, TP +4%** from detected close; alert only | [Rules](11-ASJR_Analyst/Strategies/MeanReversal4Pct/README.md) · [Code](11-ASJR_Analyst/Strategies/MeanReversal4Pct/mean_reversal.py) |
| **Bollinger mean reversal — 4H** | Long after completed 4H-style candle **closes below** lower BB(20,2) | Exit on later completed close above upper BB; no fixed SL/TP in the plain model | [Code](23-Backtesting/MeanReversal/bb_mean_reversal_backtest.py) |
| **Bollinger + ADX** | Same lower-band close, gated by a low-trend-strength ADX filter | Later completed close above upper band; backtest research only | [Code](23-Backtesting/MeanReversal/bb_mean_reversal_adx_backtest.py) |
| **VWAP + EMA9** | 5m bullish RTH VWAP reclaim above rising EMA9, with time-of-day relative-volume and candle-quality checks | Next-bar signal-high break, stop beyond signal low, nominal **3R** target; other close/EMA exits in test variants | [Code](23-Backtesting/VWAP_EMA9/vwap_ema9_detector.py) |
| **NQ Session / Opening Range Breakout** | Confirmed 5m close outside a defined session opening range; optional EMA alignment, retest and candle filters | Entry next bar open, configurable range/ATR/confirmation stop and R:R target; flatten by session cutoff | [Code](23-Backtesting/SessionBreakout/nq_session_breakout_5m.py) |
| **Rudra-Gann price retest V1** | Break a calculated Gann level, retest/reject it, then require a completed bearish candle confirmation | Next 5m open short, stop above confirmation high + tick, **2R** target; conservative stop-first testing | [Rules](34-RudraScanner/RudraGann/STRATEGY.md) · [Code](34-RudraScanner/RudraGann/strategy.py) |
| **Rudra DDB 15m EMA/Gann BUY WATCH** | First completed 15m candle with **entire real body above EMA9**, and **EMA9 > EMA20**, evaluated from contiguous broker 5m bars | No trade execution; watch/alert plus nearby calculated Gann levels | [Rules](34-RudraScanner/DDB_EMA_GANN_LIVE.md) · [Code](34-RudraScanner/ddb_ema_gann_5m.py) |
| **Premarket / session RVOL research** | Cumulative completed-bar relative volume versus prior comparable sessions; low RVOL5 ≤0.58, high RVOL5 ≥2.00 research classes | Discovery/filtering, not an independent buy or sell order | [Code](34-RudraScanner/premarket_rvol.py) · [Spec](11-ASJR_Analyst/RUDRA_PREMARKET_SPEC.md) |

**Important:** These are distinct models. Some are long-only, some consider both directions, and some merely generate alerts. Stops, R definitions, sessions, volume tests and timeframes **must not be transferred between variants without re-running the study**.

## Three-Candle research

The [`three_candle/`](37-three_candle/) folder contains multiple related **but intentionally different** C1/C2/C3 designs.

### 1. Liquidity-sweep concept

- **C1 — Reference:** establishes the preceding candle/range.
- **C2 — Sweep/rejection:** trades through a C1 extreme; particular versions additionally require a wick/body ratio and reclaim.
- **C3 — Confirmation/trigger:** breaks an identified C2 body or high/low level; whether the candle must *close* to confirm depends on the variant.
- **BUY:** sweep below C1 low and bullish trigger. **SELL:** mirror around C1 high where the specific implementation supports shorts.

**Executable sequencing is central:** A C3 close, its final volume and its final high/low are not known at the start of C3. The [causal V1](37-three_candle/V1_ENTRY_GUIDE.md) places its trigger after **C2 closes**, instead of using C3's future volume to justify an earlier fill.

### 2. Research variants

| Variant / resource | What is being studied |
| --- | --- |
| [`three_candle.py`](37-three_candle/three_candle.py) · [Strategy comparison](37-three_candle/STRATEGY.md) | Historical RTH sweep/reclaim reproduction versus separate Yahoo-based breakout simulator; their results are **not interchangeable** |
| [`three_candle_v1.py`](37-three_candle/three_candle_v1.py) | Causal C2-body breakout entry on MES 5m data, with C2-open stop and stepped trailing |
| [`three_candle_learing.py`](37-three_candle/three_candle_learing.py) | Candidate scanning, condition-by-condition explanations, location/volume/wick checks and visual learning plots |
| [`three_candle_relax_mode_v1.py`](37-three_candle/three_candle_relax_mode_v1.py) · [MES research](37-three_candle/results/MES_2026-09_10_ThreeCandle_RELAX_MASTER_GUIDE.md) | Relaxed sweep/body/volume profiles, including kept-and-labelled rejected candidates |
| [`market_structure_v2.py`](37-three_candle/market_structure_v2.py) | Confirmed pivots, structure breaks (BOS), change of character (CHOCH), ATR and V-shaped reversal diagnostics |
| [`backtest_gold_v2.py`](37-three_candle/backtest_gold_v2.py) | Separate Gold 15m C2-sweep/C3-confirmation strategy and multiple simulated exits |
| [`test_three_candle.ipynb`](37-three_candle/test_three_candle.ipynb) | Interactive chart and notebook review |
| [`results/`](37-three_candle/results/) | Timestamped research CSVs, filter matrices and methodological reports |

**Historical interpretation:** The documented September study's 83 setups and subsequent 1R/2R/3R **price touches** are *not* 83 proven executed wins. Entry/stop sequence, costs and intrabar order require separate validation. See the [strategy contract](37-three_candle/STRATEGY.md) and [research results](37-three_candle/results/).

## Gann price levels and price-action research

ASJR investigates **W. D. Gann-inspired price geometry**, with reproducible mathematical conventions rather than unsupported claims that a level must act as support or resistance.

### Square-of-Nine / square-root rotation

For a positive reference price `P` and relative angle `θ`, one modern research convention is:

`Upper(P, θ) = (√P + θ/180)²`  
`Lower(P, θ) = (√P − θ/180)²`, where the inner root stays positive.

Research angles include **45°, 90°, 135°, 180°, 270° and 360°**. The anchor may be static or derived from a *confirmed* price reference. A calculated level is a **watch area**, not an automatic entry. Require additional price-action confirmation, risk controls and market context.

Another **separate**, historically used ASJR horizontal-level experiment uses `n²` for odd integer `n`, `n² + 1` for even `n`, and intermediate subdivisions. It is documented in [Rudra-Gann strategy research](34-RudraScanner/RudraGann/STRATEGY.md) and [DDB EMA/Gann alerts](34-RudraScanner/DDB_EMA_GANN_LIVE.md). **Do not conflate these two level-generation methods.**

Further research includes **Gann level sweep/reclaim**, close-break → retest → candle confirmation, fixed-anchor INTC level tracking, Gann price/angle confluence and support/resistance chart overlays.

- [Gann Ideas source and documentation](27-Gann%20Ideas/)
- [Gann mathematical study notes](27-Gann%20Ideas/GANN_STUDY_NOTES.md)
- [Rudra-Gann price-action experiment](34-RudraScanner/RudraGann/STRATEGY.md)
- [INTC fixed-anchor Gann research](30-Rudra-DDB/Gann/README.md)

## Gann time cycles and Time = Price

**Gann time study is a separate research topic from the horizontal price levels.** The principle being examined is whether independently defined *time windows* and *price-level interactions* show reproducible confluence around market turning points. This is a hypothesis to test, **not a forecast guarantee**.

The [ASJR Gann Ideas Pine V15](27-Gann%20Ideas/ASJR_Gann_Ideas_V15.pine) overlay includes **exactly two independent vertical time-cycle switches with editable lengths**:

| Switch | Length | Independent unit choices | Example interpretation |
| --- | --- | --- | --- |
| **Cycle A** | Editable, default **12** | `bars / mi / hh / day / m / y` | 12 bars by default; set 10 bars, 100 bars, etc. |
| **Cycle B** | Editable, default **90** | `bars / mi / hh / day / m / y` | 90 bars by default; independently set 10 or 100 bars. |

- `bars` = chart bars; `mi` = minutes; `hh` = hours; `day` = elapsed 24-hour days; `m` = calendar months; `y` = calendar years.
- Both have their **own** enable switch, editable length (1–500) and unit dropdown. **V12 additionally supports a Pivot HIGH or Pivot LOW cycle anchor that updates when the visible chart range changes**, plus an unchanged Manual UTC anchor.
- **12 and 90 are just the default lengths, not fixed cycles or years.** Change them to 10, 100 or any allowed period according to the selected unit.
- **Release policy:** Every new ASJR Gann version is published as a new numbered Pine file; older versions are preserved in GitHub.
- Market closures, missing candles, exchange calendars and DST can affect where an eligible vertical line appears. Time-only signals are insufficient to enter a trade.
- Explore a time window **together with** Gann price level, candle confirmation, trend and location. Compare against non-cycle baseline dates rather than selecting only successful examples.

More detail: [Gann Ideas README](27-Gann%20Ideas/README.md) · [Gann study notes](27-Gann%20Ideas/GANN_STUDY_NOTES.md).

## Gann learning and historical studies

The research also includes notes and source comparisons related to W. D. Gann's writing and later educational interpretations:

- **Square of Nine / square-root angles:** exact arithmetic, static versus dynamic anchors, angle/price conversions and tick rounding.
- **Factor of Eight, yearly highs/lows, squares, cubes, Square of 360:** eight price-tool families investigated as independently selectable indicator methods.
- **Time and seasonal cycles:** trading-calendar timing, historical 12/90-cycle discussions and the difference between calendar cycles and chart-bar cycles.
- **Time = Price:** hypothesis of intersecting time and price geometry, requiring independent tests instead of retrospective chart fitting.
- **Source criticism:** separate material attributed to Gann, later teaching conventions, screenshots and ASJR's own working implementations.

Reading/research files: [`Gann/Gann book source comparison`](28-Gann/BOOK_SOURCE_COMPARISON.md), [`Gann Ideas/GANN_STUDY_NOTES.md`](27-Gann%20Ideas/GANN_STUDY_NOTES.md), and [`Rudra-DDB/Gann`](30-Rudra-DDB/Gann/).

**Attribution note:** Dynamic H/C and Square-of-360 formulations in the Pine prototype are documented *working interpretations*, not verified replicas of a third-party proprietary indicator or authenticated original Gann algorithms. Historical/astronomical correlations have not been shown to have predictive power here.

## Books and further reading

ASJR combines hands-on market research with the study of classic trading literature. The titles below help contextualise **price action, market structure, candlesticks, risk management and Gann-inspired price/time analysis**. The list distinguishes material studied in the project from **additional reference reading**; mentioning a book does not mean its full contents have been read or its methods reproduced.

### W. D. Gann — studied and discussed

| Book | Author | Relevance to ASJR |
| --- | --- | --- |
| **Truth of the Stock Tape** (1923) | W. D. Gann | Tape reading, price/volume behaviour, trends and market participation; discussed in the project’s ongoing Gann study |
| **The Tunnel Thru the Air; Or, Looking Back from 1940** (1927) | W. D. Gann | Historical cycles, time, forecasting ideas and source-text study; chapter notes and Nepali translation research are tracked separately |
| **Speculation: A Profitable Profession** | W. D. Gann | Principles of speculation, discipline and market reasoning; discussed as part of the Gann reading programme |

**Further Gann bibliography:** *45 Years in Wall Street* and *How to Make Profits Trading in Commodities* are additional titles relevant to the time-cycle, trend and trading-method research. They are **reference/future-reading titles**, not represented here as completed book studies.

See [Gann book/source audit](28-Gann/BOOK_SOURCE_COMPARISON.md), [Gann learning notes](27-Gann%20Ideas/GANN_STUDY_NOTES.md) and [Gann project directory](28-Gann/). The book-source audit documents incomplete translations and verification limits; those are not publicly certified editions.

### Other trading and technical-analysis reference books

These are **widely used background references relevant to the topics investigated in ASJR**—not claims that the project has implemented a named author's proprietary method, followed each book end-to-end or independently verified its trading results.

| Book | Author | Related ASJR topic |
| --- | --- | --- |
| **Japanese Candlestick Charting Techniques** | Steve Nison | Candle anatomy, engulfing, stars, hammer/pin-bar context and pattern research |
| **Technical Analysis of the Financial Markets** | John J. Murphy | Trend, support/resistance, moving averages, momentum and multi-timeframe context |
| **Trading for a Living** | Dr. Alexander Elder | Trading systems, market psychology, confirmation and risk discipline |
| **Trade Your Way to Financial Freedom** | Van K. Tharp | Position sizing, risk, expectancy and R-multiple evaluation |
| **Reminiscences of a Stock Operator** | Edwin Lefèvre | Speculation, trend behaviour, market psychology and lessons in risk |

The strategy source files and test reports—not these books alone—define the exact rules used in ASJR.

## Research references and source material

For readers wanting to **trace a rule to its code, data definition or test**, useful starting points include:

| Reference | How it is used |
| --- | --- |
| [ASJR Gann Ideas — study notes](27-Gann%20Ideas/GANN_STUDY_NOTES.md) | Square-of-Nine mathematical convention, time cycles, fixed/dynamic anchors and attribution caveats |
| [Gann book source comparison](28-Gann/BOOK_SOURCE_COMPARISON.md) | Research provenance and limitations of chapter translation/source verification |
| [Three-Candle strategy contract](37-three_candle/STRATEGY.md) | Explicit distinctions between historical setup studies and executable-entry variants |
| [Three-Candle historical research results](37-three_candle/results/) | Candidate matrices, validation notes, archived samples and outcomes |
| [Rudra-Gann strategy study](34-RudraScanner/RudraGann/STRATEGY.md) | Price-level calculation and close-break/retest/candle confirmation model |
| [Gold V2 experiment](37-three_candle/GOLD_V2_BACKTEST.md) | Reproducible candle, stop and exit variants with research limitations |
| [RudraScanner research guide](34-RudraScanner/FINAL_RESEARCH_AND_ALERT_GUIDE.md) | Broker scanner terminology, saved datasets, candidate rankings and alert-state caveats |
| [IBKR 24-hour data import guide](23-Backtesting/DataLoader/IBKR_24H_IMPORT.md) | Historical data collection and session-aware market-data handling |
| [TradingView Pine Script documentation](https://www.tradingview.com/pine-script-docs/) | Language and indicator-platform reference |
| [Interactive Brokers API documentation](https://www.interactivebrokers.com/campus/ibkr-api-page/) | Broker interface and market-data API background |

**Sources and attribution:** Original books, independent educational sources, exchange/broker feeds and ASJR's own models should be distinguished. Indicators and backtests here are original research implementations **informed by general published trading concepts**; they are not authenticated reproductions of book-specific or third-party proprietary systems.

## TradingView Pine Scripts

TradingView indicator source lives in dedicated folders.

| Indicator | Main features | Source / guide |
| --- | --- | --- |
| **ASJR Gann Ideas V15** | Stable historical **Pivot LOW/HIGH** cycle phases independent of chart viewport; completed historical lines retained up to the drawing budget; Manual UTC fixed anchor; 12/90 default cycle lengths and monk colours preserved | [V15 Pine source](27-Gann%20Ideas/ASJR_Gann_Ideas_V15.pine) · [Guide](27-Gann%20Ideas/README.md) |
| **ASJR Gann Ideas V1–V5** | Preserved development history for levels, colour controls, label placement and right-side label spacing | [Versions folder](27-Gann%20Ideas/) |
| **ASJR Candle Patterns** | 17 selectable candlestick pattern groups, bullish/bearish highlighting, optional quality gates and Gann reference confluence | [Pine source](24-Candle%20Patterns/ASJR_Candle_Patterns.pine) · [Guide](24-Candle%20Patterns/README.md) |
| **ASJR Renko V4 — Scroll-Aware, Brick Only** | Contiguous green/red bricks reconstructed through the chart's visible right edge, re-rendered on scroll/zoom; ATR snapshot / fixed / percent snapshot size, 1m/5m/15m/1H/4H/daily. No EMA/BUY/SELL icons. | [V4 Pine source](29-Renko/ASJR_Renko_V4.pine) · [Guide](29-Renko/README.md) · [V3](29-Renko/ASJR_Renko_V3.pine) |
| **ASJR Volume Delta Pressure V2** | 12 price-zone OHLCV pressure estimate; existing EMA21 anchor; independently styled EMA9 and EMA200 chart overlays | [V2 Pine source](36-Volume%20Delta%20Pressure/ASJR_Volume_Delta_Pressure_V2.pine) · [Guide](36-Volume%20Delta%20Pressure/README.md) |
| **ASJR 360 View V5** | EMA21 trend-first GREEN/RED after completed aligned EMA candles (or optional strict 360 mode); pressure and RSI still shown and checked; RVOL-at-Time 5/20 reference only; bordered two-row configurable dashboard; retains V4 plot-count fix. | [V5 Pine source](13-ASJR%20360%20View/ASJR_360_View_V5.pine) · [Guide](13-ASJR%20360%20View/README.md) |
| **ASJR Gann Swing V2** | Two independently toggleable overlays: diagonal 1/2/3-bar Gann Swing path and purple confirmed High/Low step line; adjustable Monk (Lama) colours, widths and reversal alerts | [V2 Pine source](15-ASJR-Gann-Swing/ASJR_Gann_Swing_V2.pine) · [V1](15-ASJR-Gann-Swing/ASJR_Gann_Swing_V1.pine) · [Guide](15-ASJR-Gann-Swing/README.md) |

**Eight Gann price families:** Factor of Eight; Yearly Highs/Lows; Power of Squares; Power of Cubes; Square of Nine Static; Square of Nine Dynamic H; Square of Nine Dynamic C; Square of 360. The additional two switches are the **12 and 90 vertical cycles**.

**Candle Patterns** covers engulfing, hammer/shooting star, morning/evening star, pin bars, inside/outside bars, tweezers, piercing/dark-cloud patterns, harami, doji, marubozu, three soldiers/crows, **Gann level sweep + reclaim**, and **ASJR Three Candle Detector**. The Pine Three-Candle visual detector is **not identical** to every Python Three-Candle entry model.

**Renko limitation:** ASJR Renko V4 reconstructs contiguous synthetic bricks from completed ordinary chart closes up to the visible chart's right edge (not tick data). The brick positions are packed visually and **do not mark real formation timestamps**. ATR/percentage snapshots can change when browsing older dates; for comparable history use Fixed. Use actual market candles and prices for trading execution, never a synthetic brick as a fill. See the [Renko guide](29-Renko/README.md).

**Validation:** Pine files are committed source/research builds; the folders document that TradingView Pine Editor compilation and live-chart validation were **not yet independently confirmed**. Python reference tests validate selected numerical/pattern examples, **not** the TradingView runtime. No Pine indicator in this repository is an automated broker order strategy.

## Rudra scanner, DDB and market intelligence

The [RudraScanner](34-RudraScanner/) and [ASJR Analyst](11-ASJR_Analyst/) components research a **market → sector → stock** workflow, combining watchlists with technical features and market context.

- **Broker scanner discovery:** IBKR gainers, losers, hot-by-volume and most-active categories, with additional experimental scanner and momentum ranking paths. The raw scanner membership is distinct from filtered research rankings. See [scanner guide](34-RudraScanner/FINAL_RESEARCH_AND_ALERT_GUIDE.md).
- **Top In Play / momentum:** Candidate boards, rankings, intraday activity, session change and volume diagnostics; *scanner membership is not itself a buy/sell signal*. See [top_in_play.py](34-RudraScanner/top_in_play.py) and [momentum_movers.py](34-RudraScanner/momentum_movers.py).
- **Premarket volume:** Completed 5-minute relative-volume profiles, low/high RVOL classifications and quality gates. See [premarket_rvol.py](34-RudraScanner/premarket_rvol.py).
- **Rudra DDB A/B/C:** Grouped stock research/watch universe, 15-minute EMA9/EMA20 BUY WATCH and ASJR Gann nearby levels. See [DDB research groups](34-RudraScanner/RUDRA_DDB_GROUPS.md), [alert specification](34-RudraScanner/DDB_EMA_GANN_LIVE.md).
- **Research / AI analysis:** News catalysts, index/sector context, potential support/resistance, watchlists and multi-factor *360-style* discretionary review. **360 scores should not be read as an independently validated automated signal engine.**
- **Alerts and integration:** IBKR-derived price data, processed reports and Discord-oriented delivery hooks, subject to environment-specific configuration, availability and deployment verification.

The repository is **not** a turnkey live trading bot: having code committed does not prove a remote bot is up to date, a Discord alert was delivered, or an order was placed.

## Data engineering, testing and reproducibility

Key research engineering themes:

1. **Data source provenance:** Keep IBKR dated futures contracts, Yahoo continuous futures and third-party stitched data explicitly distinguished.
2. **Multi-timeframe construction:** Resample complete 5m candles into 15m/1H where required; do not silently fill missing bars.
3. **Session-aware processing:** Recognise premarket, regular and postmarket sessions; preserve original market timestamps and report research times in **Europe/London** where applicable.
4. **No look-ahead:** Generate confirmed signals from information actually available at decision time; simulate entry on a later candle when required.
5. **Risk and outcome accounting:** Track SL, risk distance, R milestones, MFE/MAE, gap/stop priority, open/unfilled/rejected states and ambiguous OHLC cases.
6. **Reproducibility:** Version rules, keep strategy variants separate, record period/instrument/data source and distinguish historical samples from untouched holdout data.
7. **Automated checks:** Unit tests in [`RudraScanner/tests/`](34-RudraScanner/tests/), [`Gann Ideas/tests/`](27-Gann%20Ideas/tests/), [`Candle Patterns/tests/`](24-Candle%20Patterns/tests/) and independent strategy tests.

Useful data tools: [`Backtesting/DataLoader/`](23-Backtesting/DataLoader/) · [`three_candle/download_mes_mnq.py`](37-three_candle/download_mes_mnq.py) · [`three_candle/split_ibkr_daily.py`](37-three_candle/split_ibkr_daily.py) · [`IBKR_import.py`](38-utils/Dataimport/IBKR_import.py).

## Getting started

Clone the repository and install the small common Python dependency set:

```bash
git clone https://github.com/raghunathbhandari/ASJR.git
cd ASJR
python -m pip install -r utils/requirements.txt
```

Run the original signal/chart exploration:

```bash
python "ASJR - Small Repeatable (Casion Mdel)/test_small_repeatable.py"
```

The default Small Repeatable smoke test studies **QQQ, 30 days**, and plots recent candidate signals. Data-provider limits and availability can change.

Run selected reference/unit suites:

```bash
python -m unittest discover -s "Gann Ideas/tests" -p "test_*.py"
python -m unittest discover -s "Candle Patterns/tests" -p "test_*.py"
python -m unittest discover -s RudraScanner/tests -p "test_*.py"
```

**Environment notes:** Many modules need additional packages, dated IBKR CSVs, a running IBKR Gateway or external datasets. Run them only after reading their specific folder instructions. `utils/requirements.txt` covers common research libraries, **not every optional broker, notebook, automation or backtest dependency**. Do not commit broker credentials, Discord tokens or private account information.

## Research limitations and disclaimer

- **Research and educational use only. Not financial advice.**
- No backtest, model score, Gann level or candle pattern guarantees future performance.
- Results can be affected by **survivorship/selection bias, future-data leakage, session/DST handling, dataset gaps, futures rolls, intrabar sequencing and parameter overfitting**.
- A simulated price touch is **not** an executable fill; gross price points are **not** necessarily account profits. Fees, bid/ask spreads, slippage, margin, position sizing and risk controls must be included before real-world evaluation.
- Some Gann and time-cycle methods are **experimental interpretations**, not certified original formulas.
- Public source visibility is not a grant of rights beyond an applicable licence; check repository licensing before reuse.

---

**Maintained by [Raghu Nath Bhandari](https://github.com/raghunathbhandari)** · ASJR Trading · **README, Since 2022, Last updated 21 November 2026**.

*Built to study market behaviour systematically, test ideas honestly, and turn repeatable research into better-informed trading decisions.*

## Repository documentation

- [ASJR Quant strategy library](26-Documentation/ASJR-Quant-README.md)
- [Git safety and operational handoff](26-Documentation/GIT_SAFETY_HANDOFF.md)
- [Rudra downloader and bridge guide](37-three_candle/RUDRA_DOWNLOADER_GUIDE.md)

- [Historical data import utility](38-utils/Dataimport/IBKR_import.py) · [Common Python requirements](38-utils/requirements.txt)
- [ASJR Analyst research notebook](11-ASJR_Analyst/asjr_analysis.ipynb)
