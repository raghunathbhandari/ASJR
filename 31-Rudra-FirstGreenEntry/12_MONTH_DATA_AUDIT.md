# COHR twelve-month data audit — Rudra-FirstGreenEntry

Audited 30 November 2026 before US regular-session open. Target twelve calendar months: **December 2025 through November 2026**.

**Frozen V1:** BUY at 09:35 ET closing reference price only if the opening 09:30–09:35 five-minute candle closes green; initial -1% SL; once +2% is reached, activate a 0.2%-below-high trailing stop; exit any still-open trade at regular-session end; no fixed TP.

**Existing COHR data at audit:** 5min November 2–27 (19 RTH sessions); 15min October 23–November 22 (insufficient for first-5min signal); selected 1min November audits. No 5min COHR files in ASJR for Dec 2025–Oct 2026 at audit time. November 30 had not opened.

| Month | Existing COHR 5m | Bridge request |
|---|---|---|
| 2025-12 | Missing at audit | [research-1796026023000.json](../34-RudraScanner/ResearchBridge/requests/research-1796026023000.json) |
| 2026-01 | Missing at audit | [research-1796026023001.json](../34-RudraScanner/ResearchBridge/requests/research-1796026023001.json) |
| 2026-02 | Missing at audit | [research-1796026023002.json](../34-RudraScanner/ResearchBridge/requests/research-1796026023002.json) |
| 2026-03 | Missing at audit | [research-1796026023003.json](../34-RudraScanner/ResearchBridge/requests/research-1796026023003.json) |
| 2026-04 | Missing at audit | [research-1796026023004.json](../34-RudraScanner/ResearchBridge/requests/research-1796026023004.json) |
| 2026-05 | Missing at audit | [research-1796026023005.json](../34-RudraScanner/ResearchBridge/requests/research-1796026023005.json) |
| 2026-06 | Missing at audit | [research-1796026023006.json](../34-RudraScanner/ResearchBridge/requests/research-1796026023006.json) |
| 2026-07 | Missing at audit | [research-1796026023007.json](../34-RudraScanner/ResearchBridge/requests/research-1796026023007.json) |
| 2026-08 | Missing at audit | [research-1796026023008.json](../34-RudraScanner/ResearchBridge/requests/research-1796026023008.json) |
| 2026-09 | Missing at audit | [research-1796026023009.json](../34-RudraScanner/ResearchBridge/requests/research-1796026023009.json) |
| 2026-10 | Missing at audit | [research-1796026023010.json](../34-RudraScanner/ResearchBridge/requests/research-1796026023010.json) |
| 2026-11 | Nov 2–27 (partial month) | Existing exports |

**Requests submitted, not yet completed:** Eleven monthly `ibkr_range_download` five-minute COHR requests on main, one full calendar month each. Every request must return `status=SUCCESS` and a corresponding CSV, and completeness needs checking. Do not present missing months as zero-trade months.

| Entry type | Total possible trades | Win rate | Gain/Loss |
|---|---:|---:|---:|
| Nov 2026 (through Nov 27): Green 5m, +2% activation, 0.2% trailing, SL -1% | 7 | 57.1% | +8.26% to +9.56% (estimated price-path range) |

Reproduce after collection with `python Rudra-FirstGreenEntry/monthly_report.py`; expand November after the 30th session using `--as-of 2026-11-30`.

**Research caveats:** These are gross sums of simulated per-trade price returns, not account P&L. Same-bar order sequencing, stop slippage, possible data gaps, exchange holidays and early closes require validation. Tests are in-sample, not evidence of a reliable edge.
