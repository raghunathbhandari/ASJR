# 03 — Calculation rules

## Actual-print inference
Delta = buy quantity − sell quantity. Volume = buy + sell + unknown.
Fresh quote must satisfy 0 < bid < ask and age ≤2s. Trade at/above ask → inferred buy, at/below bid → inferred sell. Inside spread, missing/stale/locked/crossed quote → unknown. Live quote receipt and event age checked; historical quote strictly earlier second. No exchange-certified side or reconstructed parent order.
Example MES: 40 contracts at ask 7303.00 and 25 at bid 7302.75 → delta +15 contracts. Unknown quantity contributes to volume, not delta. Delta is not money, not number of trades; 4.2% unknown means 95.8% assigned, not 95.8% accurate.

## Aggregation
Flow creates 1m OHLCV and per-price footprint; 1/5/15m aggregation, UTC buckets. Stock default $0.10 observed bins, futures 0.25. POC max bin volume, tie lower price; contiguous observed value area 70%. Right net delta by price, left stacked buy/sell/unknown VP. Bubbles are received individual prints ≥500 shares stocks, ≥20 contracts MES, ≥10 MNQ (configurable, research defaults, not validated institutional thresholds). Live deque max 1000, recovered bubbles appended. Stock NY date reset; futures 18 ET trading date. No gap synthetic values.

## Two separate VP calculations
1. Observed tick VP/delta/footprint/individual bubbles: only available captured and reconstructed ticks in current session; profile can be incomplete.
2. Swing POC/VAH/VAL: port of ASJR Order Flow Tracking Pine v1.7 default Full swing (2 sessions) using minute OHLCV. Stocks anchor previous RTH open to last closed selected-timeframe bar, extended hours included; 100 rows rounded up to tick increments, minimum one tick, bottom rounded down. Allocate each minute's volume by overlap of its high–low with each bin (zero-range goes to its bin). Expand contiguous VA to 70% starting at largest bin, prefer upper on equal adjacent volume. POC bin midpoint, VAH/VAL outer edges; midpoint may be between valid tradable increments (MES 7410.38 example). ~ means estimated. Futures uses available latest two CME dates and .25 tick; anchor differs from Pine equity-style RTH, so comparison is approximate. The Pine directional BVC probability / candle polarity is an OHLCV proxy, not our tick classification.
Do not compare side histogram shape directly with full-swing lines: different data scope and method. Do not force prices to match TV.

## Reference levels
Stocks: PDH/PDL previous RTH, fixed through today's session by date; OVH/OVL previous post + true overnight + today premarket; incomplete windows withheld. Opening range ORH/ORL and LVNs from Pine not implemented in VPS. Stock PDH/PDL computed from stored previous reference bars; no futures-style persistence latch.
Futures: previous full CME session PDH/PDL persisted per current trading date once prior broker windows are covered; do not change intraday or restart. Separate gold RTH H/L most recent completed 09:30–16:00 ET window, latch only when 390 official minute candles present. RTH H/L may switch at close, while PDH/PDL stay fixed. Shortened sessions may withhold RTH H/L. CME levels and RTH levels must not be conflated.
Pine uses 09:30–16:00 ET and relatches PDH/PDL at first outside-RTH bar. MES TV after close 2026-12-04 PDL 7278.25 corresponds to ASJR RTH L, not prior full CME PDL 7315.50.

## Delta interpretation — research, not execution rules
Price up + positive delta: aggressive buying accompanies rise. Price down + negative: selling accompanies fall.
Price stalls/falls despite positive delta: possible passive selling absorption (buyers fail to advance). Price holds/rises despite negative delta: possible passive buying absorption (sellers fail to advance). Exhaustion: new high/low with weakening same-direction delta relative to earlier comparable candles. A small delta alone is not exhaustion. Require location, preceding move, volume, actual price response and retest/confirmation. No automated strategy signals here.
