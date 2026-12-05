# 06 — Tests and acceptance

## Regression commands
```bash
cd /root/trading/ASJR/ASJR_OrderFlow_v1
P=/root/trading/venv_new/bin/python
$P -m unittest discover -s . -p 'test_*.py' -v
$P -m unittest discover -s tests -v
$P -m py_compile engine.py collector.py server.py gapfill.py referencefill.py tickbackfill.py swingprofile.py futuresfeed.py
# if node available:
for f in web/*.js; do node --check "$f" || break; done
```
Tests cover quote classification, volume/area, OHLCV merge, both tick streams and deduplication/live precedence, previous session schedule, reference chart history, swing volume conservation/anchor, watchlist migration/disable, expiry choice, CME date, futures history without live ticks, fixed references across restart. Python results not independently captured by AI; operator screenshots demonstrate deployment/live features, not proof every test passed. JS syntax/synthetic helper checks passed at respective code commits; full browser/device tests pending.

## Observed acceptance evidence — Dec 4 2026 UK
Operator screenshots/log excerpts (not independently queried by AI):
- COHR D0 OHLCV recovery 232m; D-1 RTH 390, post 240, D0 pre 330; later true overnight 470m; chart continuity restored. TV indicative feed vs IBKR minor price differences.
- MESZ6 live chart at 21:12: last trade 0.8s, earlier bar than delayed TV; not a latency benchmark. Real-time source difference likely. At 21:16 1440 trades, inferred +233 delta, 0.1% unknown; at 21:41 5943 trades, +197, 4.2% unknown; these are coverage samples, not accuracy measurements.
- MES at 21:40: RTH H 7383.75/L 7278.25 exact TV screenshot match. Fixed CME PDH 7431.75 / PDL 7315.50. Swing POC 7410.38 vs TV 7410.50; VAH 7423.50 vs 7425.25; VAL 7332.50 vs 7330.75. OHLCV 1329m, ticks 10m, pending 1319m; partial, not a full session.
- MES at 21:41: 23/24 bubbles visible when zoomed, user approved. Countdown and muted historical dots observed working. Stocks visually approved previously.
- No evidence MNQ live, overnight on other stocks, all-disable/re-enable across restart, expiry rollover, or prolonged stability verified.

## Remaining checks before research reliance
1. Full regression suite, startup, logs, reconnect and disable/re-enable; confirm disabled data row count stops increasing, preserved history and no new history job. Add duplicate root with Futures flag, select disabled ticker without subscribing, all disabled valid.
2. Compare matched minute/contract/timezone and TWS trades over a defined interval; verify volume and quote age. Chart can be complete while delta is partial. Historical tick pages, empty tail retry, pending count and data gaps must be visible.
3. Verify RTH lines before/after 16 ET, next CME date, restarts, weekend/holiday and early close; fixed PD levels not moved by late recovery. Validate overnight/anchor handling.
4. Compare swing estimate against same Pine settings and same cutoff/feed, not different continuous-contract adjustment. Confirm total-volume conservation. Compare side histogram only on matching tick interval.
5. Browser zoom/pan, price alignment, countdown, label separation, 1/5/15m, mobile, version links. No stock style changes. Check futures coverage label undefined issue.
6. Monitor disk, memory, CPU, SQLite WAL and historical pacing; verify entitlement, account-wide subscriptions, gateway upgrade and safe private access. No raw cleanup until retention implementation tested.
7. Research strategy with historical replay and out-of-sample sessions; no order placement until separately designed and approved.

Mobile security regression: `python -m unittest test_mobile_access -v` exercises actual ASGI host/origin gates without connecting to broker. Exact configured HTTPS hostname accepted; other hostnames/wildcards rejected, cross-origin/missing-origin writes rejected, existing loopback HTTP works, demo stays loopback-only. Operator test needed after deployment; do not claim mobile browser passed until verified.

## Dec 5 — Standard chart UI
Dec 5 UI: JavaScript syntax and simulated successful navigation/failed-selection rollback passed. Real browser tests pending: MES→COHR→MES fresh document and correct price/scale/profile, timeframe/view retained, no stale poll overwrite, watchlist add/retype, disabled ticker, watermark, diagnostics, phone sizing. Static changes do not require backend restart.
