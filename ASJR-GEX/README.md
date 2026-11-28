# ASJR-GEX V1 — TradingView Gamma Wall Overlay

**Status:** First educational prototype, not a live GEX feed. No broker order execution. Original code, inspired by the type of display shown in gamma profile overlays; it does **not** reproduce TanukiTrade's proprietary model.

## Purpose
- Draw supplied C1...Cn call walls, P1...Pn put walls and HVL as horizontal price levels.
- Show right-hand proportional colored bars, similar to the visual layout of a GEX profile.
- Show data source and as-of timestamp so stale levels are apparent.
- NEVER invent current gamma levels from OHLCV.

## How to use
1. Open a stock chart in TradingView, such as AAPL 15m.
2. Paste `ASJR-GEX-V1.pine` in Pine Editor; add to chart.
3. Enter externally computed levels in **Options snapshot**, with one line per level or semicolon-separated:
   `C1,365,100;C2,360,65;P1,350,95;HVL,352.5`
4. These numbers are **illustrative only** and must be replaced with an authorized, timestamped options-data snapshot for the correct stock and expiry scope. The third number is relative width, not a gamma value unless calculated upstream.
5. Add chart right margin for the bars. Adjust price-unit bar height for high/low-priced stocks.

## Where the data comes from
TanukiTrade's official public FAQ says its indicators use **external OPRA options data**, processed and transferred to TradingView through **Pine Seeds**. They do not infer the options chain from stock candles.

TradingView's Pine cannot directly request the entire options chain, and TradingView docs currently say creation of new Pine Seeds repositories is unavailable. This first version is therefore explicitly **manual external snapshot input**.

Our separate calculation engine can use authorized options-chain data from an options vendor or a qualifying IBKR subscription (option gamma, OI, expiry, strike, spot, contract multiplier); we must validate data completeness, rights and request limits.

## Core research formula
For a US equity option (usually 100 shares/contract), a common **unsigned** gamma-exposure magnitude for a 1% underlying move is:

`GEX_1pct = gamma * open_interest * contract_multiplier * spot_price^2 * 0.01`

This is only a starting convention, not a universal dealer-GEX estimate. **Dealer gamma sign is unobservable from OI alone**; model assumptions about dealer long/short positioning, selected expiries, filters and netting change the results. A true HVL or gamma flip should be derived from a documented cumulative-curve method, not invented from one strike.

## Next version
1. Validate AAPL on one expiry scope against a legal options snapshot.
2. Calculate by-strike absolute GEX and scenario-based net GEX using Python.
3. Rank C and P concentrations and derive a *documented* HVL / flip estimate.
4. Compare the resulting plots with a vendor display, noting different methodologies.
5. Investigate supported, licensed automatic data-delivery paths; do not assume Pine accepts arbitrary HTTP or new Pine Seeds feeds.

## Safety
Do not scrape a vendor's proprietary data, bypass access controls, or republish licensed OPRA data without permission. No BUY/SELL signal is implemented or implied by call/put wall color.
