# ASJR Chakra — final research, implementation, sample alerts and next-session guide

## 2026-10-12 16:24 UK — VERIFIED RUDRA SCANNER TWO MODES AND CALLS

**Current authoritative distinction:**
1. **IBKR RAW** = four native IBKR scanner categories, original membership and per-code scanner rank, displayed in comma-separated watchlist format, **no Rudra scoring**. Categories: `TOP_PERC_GAIN`, `TOP_PERC_LOSE`, `HOT_BY_VOLUME`, `MOST_ACTIVE`. Scanner uses existing Chakra-connected IBKR app, four scanner calls, US major stocks, company type CORP, price above $5, average volume above 1m and market-cap filter. Result saved every successful Chakra scanner round under `ASJR_Analyst/DataLake/YYYY-MM-DD/raw/ibkr_scanner_list.csv` with columns `ticker,scan_code,rank,scanned_at_utc`; `raw/scanner_status.json` stores per-code SUCCESS/EMPTY/TIMEOUT and row counts. **This is not a new direct broker query on manual read.** Read output grouped in one comma-separated line per category, with source UTC time and row count; 10 names per section by default (max 50). All four code-wise lists can contain duplicates across categories.
2. **Rudra Filtered / SMB TOP IN PLAY** = computed Top 5 from the **union of all recent IBKR RAW scanner rows**, not merely 30 FIXED/AI/IBKR stock imports or stale AI watchlist. `RudraScanner/top_in_play.py::scan_rankings` merges symbol appearances, uses scanner-code diversity, source rank, HOT_BY_VOLUME and MOST_ACTIVE boosts and available recent 5m price/12-bar volume bonuses; outputs GAINER/LOSER/ACTIVE as **scanner classes, not trading directions/entry signals**. Up to five symbols, price only when the 5m category board marks it fresh; remaining unique candidate count. No catalyst quality, full-session RVOL, sector alignment or fundamental-strength filtering yet. **This is scanner discovery, not probability of profit.**

**CURRENT WORKING USER CALLS (confirmed by user in VPS and Discord on 2026-10-12):**

| Function | SSH command (from `/root/trading/ASJR`) | Discord command |
| --- | --- | --- |
| IBKR RAW, 4 comma-separated categories | `/root/trading/venv_new/bin/python RudraScanner/top_in_play.py --ibkr-raw` | `!runpy RudraScanner/scan_now\\.py --ibkr-raw` |
| Rudra Filtered, computed SMB Top 5 | `/root/trading/venv_new/bin/python RudraScanner/top_in_play.py` | `!runpy RudraScanner/scan_now\\.py --top` |
| Raw IBKR 50 per scan from SSH | `/root/trading/venv_new/bin/python RudraScanner/top_in_play.py --ibkr-raw --limit 50` | Discord limits default to 5 per code |
| Full experimental/scanner report (long) | `/root/trading/venv_new/bin/python RudraScanner/scan_now.py --saved` | `!runpy RudraScanner/scan_now\\.py --saved` |
| Queue fresh FULL Chakra cycle; **no second broker client** | `/root/trading/venv_new/bin/python RudraScanner/scan_now.py --no-wait` | `!runpy RudraScanner/scan_now\\.py --no-wait` |
| Check queued request | `/root/trading/venv_new/bin/python RudraScanner/scan_now.py --status` | `!runpy RudraScanner/scan_now\\.py --status` |

**Most recent user-tested successful data:** saved scan collected `2026-10-12T15:15:51.716951Z` (16:15 BST), RAW four lists returned 50 gainers, 50 losers, 49 hot-volume, 49 most-active. RAW top 10 each: GAIN: `CCC,ALHC,FIGS,PRCT,EBAY,ASTS,DHT,BORR,VFC,BBNX`; LOSS: `WOLF,SECZ,TTMI,FCEL,IONQ,SMTC,CIEN,LITE,SKYD,FSLY`; HOT: `MMED,AI,BORR,CCC,CBRS,SECZ,ASTS,DHT,LEVI,TRMD`; ACTIVE: `SPCX,INTC,NVDA,IREN,SOFI,IONQ,T,NU,SNAP,AAL`. Discord SMB Top 5 verified by user at 16:21 BST from 16:15 snapshot: `CCC $7.69 GAINER`, `ASTS $53.55 GAINER`, `IONQ $36.05 LOSER`, `BORR $5.01 GAINER`, `CBRS $152.23 LOSER`, 149 remaining scanner candidates. **Do not treat these as live prices outside their timestamp or as validated trade signals.**

**Operational details:** Chakra continues existing ~5min cycles; manual `--top` or `--ibkr-raw` just reads saved CSV and board. Do not create a new broker connection for normal read. `RudraScanner/ibkr_direct.py` and `scan_now.py --ibkr-direct` are optional, unverified standalone client-682 paths, **not the recommended/locked approach**; user explicitly preferred reusing Chakra's saved data. `RudraScanner/top5_delivery.py` is a prepared sender/dedup helper only; **automatic Discord Top 5 delivery is NOT yet wired to the external canonical launcher** `/root/trading/utils/trading_sudarsan_chakra.py` and is NOT active. Existing Wicks, Rudra-Reversal and premarket BUY WATCH rules untouched; BUY WATCH Discord OFF. New GitHub code may diverge from VPS due to concurrent automatic DataLake commits; user observed local `7b1c2375` vs remote `d050d418` and a dirty live log; after synchronization, user verified both commands. Do not recommend destructive git reset/rebase while Chakra writes without separately checking safety. No need to restart bot for read-only changes. Keep replies short, beginner-friendly.

**Known limitations:** raw source ranks and multi-scanner score cannot measure trade probability. Some low-price/weak-quality names may appear. Separate five-category board persists under `reports/rudra_scanner_categories.txt` and `processed/rudra_scanner_categories.json`, but it currently lists technical diagnostics rather than a confirmed BUY setup; index/top-down WAIT, exact WAP/VWAP and premarket completed-bar readiness were unresolved in earlier logs. User's priority is scanner watchlists, not a signal. Future: full SMB score can include fresh catalysts, session change/RVOL, confirmed sector strength, and fundamental/quality filters after explicit testing. **Current locked outputs are exactly two scanner reports: IBKR RAW and Rudra Filtered.**

**Checkpoint:** 2026-10-11, 17:20 BST (16:20 UTC). **Bot restart reported by user; no post-restart live log verified yet.** 
**Read alongside:** [AI_SESSION_HANDOFF.md](AI_SESSION_HANDOFF.md), [RUDRA_PREMARKET_SPEC.md](../11-ASJR_Analyst/RUDRA_PREMARKET_SPEC.md), [OPERATIONAL_HANDOFF.md](../11-ASJR_Analyst/OPERATIONAL_HANDOFF.md).

## 1. Executive status (do not overclaim)
- User reports **existing Chakra `trading_bot` restarted** after installing the full-round shared launcher lock. Restart is user-reported; **no post-restart scheduled-run log has been provided**.
- Lock installer output directly verified: `CHAKRA SHARED ROUND LOCK | INSTALLED`, backup at `/root/trading/utils/trading_sudarsan_chakra.py.backup_20261011_171515`, then `ALREADY INSTALLED`. Launcher itself is outside the Git checkout.
- User-provided VPS test log at commit `88e5f0b2`: **22/22 offline tests passed**: 15 RVOL/history/backfill/signal, 5 run_now, 2 launcher lock; Python compiled; launcher `--check` passed; no-broker dry run passed. Offline tests do **not** prove alert detection/delivery in a real session.
- **Rudra-Reversal 1H**: existing alert path retained, previously live, but actual operation **since restart unverified**.
- **Rudra-Premarket 5M**: coded into existing Chakra pipeline with BUY WATCH shadow evaluation, but **Discord explicitly OFF**: `RudraScanner/premarket_alert_config.json` contains `enabled:false` and `auto_backfill:false`.
- **RudraScanner pattern research** has independent double-approved Discord controls; not a third enabled strategy alert merely because shadow scanner runs.
- No automated BUY or SELL orders are initiated by the new BUY WATCH code.

## 2. Architecture and exact call flow
```text
Existing tmux trading_bot / scheduler (~5-minute cycle)
    -> /root/trading/utils/trading_sudarsan_chakra.py (external VPS launcher)
        -> shared .chakra_run_now.lock (launcher decorator, installed 2026-10-11)
        -> existing connected IBKR Gateway app (port 4002; one app)
        -> tp.run_asjr_manual_pipeline(app=app,
              trade_date=None, gapup_df=None,
              fetch_gapup_from_app=True, include_sector=True, git_submit=True)
            -> FIXED daily watchlist + AI CSV + IBKR scanner/movers
            -> reuse IBKR 5m history / capture actual bar WAP
            -> Rudra-Premarket RVOL5 durable reference, shadow EMA9/VWAP signal
            -> existing Wicks setup hook (configured disabled)
            -> locked Rudra-Reversal 1H alert logic
            -> RudraScanner selected AI/IBKR 5M scanner sidecar
            -> re-evaluate Rudra-Premarket from expanded selected universe
            -> gated 3-worker RVOL history backfill (currently OFF)
            -> existing sector/report/DataLake/Git cycle
        -> tp.prepare_alert(result)
            -> existing Rudra-Reversal / scanner messages
            -> append BUY WATCH only when new premarket alert gate enabled
        -> SN.send_to_discord(discord_message)
        -> tp.mark_alert_sent() after confirmed send
```
Full external launcher decorator holds the execution lock across **both pipeline and Discord send/ack**. `RudraScanner/run_now.py` uses the same lock for a manual stopped-bot one-shot, or queues work for the existing running Chakra bot. Do not launch a competing scheduler or independent broker client.

## 3. Two named trading strategies and their actual status

| Strategy | Bar length | Basic method | Message delivery |
|---|---|---|---|
| **Rudra-Reversal** | 1-hour | Existing locked mean-reversion logic after significant selling; original criteria/version unchanged by this integration | Established alert wiring; post-restart log still pending |
| **Rudra-Premarket** | 5-minute | Latest completed close **> EMA9 > session VWAP**, cumulative **RVOL5 <= 0.50x**, verified 5 prior sessions | **SHADOW ONLY; Discord disabled** |

Other scanner research and disabled Wicks setups must not be mistaken for enabled additional strategy alerts.

### Rudra-Premarket V1 precise conditions
1. Each 5-minute candle must be **completed**, timezone-aware, fresh and the most recent completed candle for that ticker, without stale replay.
2. Strict **Close > EMA9 > VWAP**; EMA9 uses real, completed IBKR bars and remains continuous across PRE/RTH/POST.
3. VWAP uses **actual historical IBKR WAP multiplied by bar volume**, cumulatively within that session and only where 5-minute bars are contiguous from the segment opening bar; missing WAP/zero volume/missing bar = fail closed. No HLC3 substitute.
4. **RVOL5 cumulative at same clock time**: today's cumulative volume versus the average cumulative volume of the five prior **complete** same-session days. Threshold <= **0.50x**. No RVOL20 in V1.
5. No BUY WATCH during **09:30–10:00 America/New_York**.
6. Signals require valid VWAP **and** RVOL reference; sparse extended-hours data legitimately produces no signal. Exclude explicitly blocked tickers such as ONDS and BEAT through discovery.
7. All alert timestamps are shown in **Europe/London** time (DST-aware).
8. Alert creation is analysis-only; **no orders**. Dedup key ticker + completed candle timestamp, persisted on successful Discord acknowledgement.

**Important research distinction:** Segment-isolated PRE/RTH/POST cumulative VWAP and RVOL here may **not** match a TradingView '1 Day' anchor across sessions. Do not promise parity until explicitly agreed and compared.

## 4. Session eligibility — ET and UK
US EDT on 2026-10-12 and UK BST until 2026-10-25, so the following **specific Monday** conversions hold. Future dates must use timezone rules, not hardcoded offsets.

| ET equity session | Monday 2026-10-12 UK | Current new-strategy eligibility |
|---|---|---|
| PRE 04:00–09:30 ET | 09:00–14:30 BST | Eligible with fresh valid 5m bars |
| Opening exclusion 09:30–10:00 ET | 14:30–15:00 BST | **NO signals** |
| RTH 10:00–16:00 ET | 15:00–21:00 BST | Eligible |
| POST 16:00–20:00 ET | 21:00–01:00 BST next day | Eligible only if Chakra actually runs, IBKR supplies complete bars, history valid |
| Overnight / Asia 20:00–04:00 ET | 01:00–09:00 BST | **NOT SUPPORTED** by Rudra-Premarket V1 |
| Sunday/holidays | No eligible US stock session | Canonical pipeline may return `SKIPPED_CLOSED_SESSION` |

**Do not confuse a VPS tmux process staying alive with the canonical stock pipeline continuing to execute.** On Sunday the prior manual full round connected to IBKR but returned `SKIPPED_CLOSED_SESSION`. The bot may remain running overnight yet the pipeline may skip closed sessions. The user's plan to observe the Asian session is a **monitoring experiment for connectivity**, not evidence that the 5m BUY WATCH will operate 20:00–04:00 ET. After-hours and premarket scheduler reachability still need live logs.

## 5. Historical datasets and confirmed results
- Sources: dated FIXED watchlist `ASJR_Analyst/DataLake/2026-10-09/config/fixed_watchlist.csv`, AI `ASJR_Analyst/config/ai_scanner_list.csv`, actual saved Friday IBKR mover file `ASJR_Analyst/DataLake/2026-10-09/raw/ibkr_gapup.csv` (not a new Sunday live scan).
- One-off 2026-10-09 import: **30/30 IBKR fetches succeeded**, common 1,920 x 5m bars/ticker; some less. Friday sources: 19 fixed rows -> 18 included after ONDS exclusion, 14 AI enabled, 87 saved IBKR movers. Imported symbols in the import/handoff logs.
- RVOL reference built for Monday 2026-10-12: **27,744 reference rows, 30 tickers, 86/90 eligible ticker-session groups**: RTH 30/30, POST 30/30, PRE 26/30. PRE insufficient: WTTR 1, OPRX 0, AMT 2, HUM 1 fully complete prior sessions. Do **not** assign zero RVOL or create bogus candles for these.
- Durable CSV migrated and verified on VPS:
  `/root/trading/ASJR/ASJR_Analyst/state/rudra_premarket_rvol5.csv`
- AI scheduled GitHub **ASJR DataLake cleanup** at approximately 08:00 UK daily removes only expired date directories under `ASJR_Analyst/DataLake`. Its prompt was explicitly amended to preserve the 5-session reference. It must never delete `ASJR_Analyst/state`; if only needed history is in an expired date folder and safe retention cannot be verified, skip deleting it.
- `premarket_live_backfill.py`: up to 3 new tickers per cycle, one serialized IBKR request at a time, separate opt-in gate **currently false**, merges into durable state rather than replacing prior tickers.

## 6. Sample Discord messages — illustrative only, NOT actual detected trades
**Rudra-Reversal 1H sample** (format based on previously observed alert; price/timestamp are historic sample, not current):
```text
RUDRA REVERSAL | 1H
NQ | BUY #2 | 09:00 | 31244.50 | DEPTH 33.7%
```
**Rudra-Premarket 5M sample** (invented numeric values to demonstrate formatting; no market signal has been established):
```text
RUDRA-PREMARKET
INTC | 09:15 | BUY WATCH | Price > EMA9 > VWAP | RV5 0.42x
MSFT | 09:15 | BUY WATCH | Price > EMA9 > VWAP | RV5 0.35x
```
Both use the canonical Discord sender; actual combined output may include an existing Reversal message followed by a Rudra-Premarket section **only after gate activation**. Do not send the sample as a real signal.

## 7. Final user-confirmed test, restart, and implementation checklist
- [x] Friday 30/30 history fetch successful.
- [x] 27,744-row rolling history migrated into durable `ASJR_Analyst/state`.
- [x] Reference count 30 RTH, 30 POST, 26 PRE.
- [x] GitHub 22/22 offline tests passed on VPS: 15 premarket, 5 manual runner, 2 launcher-lock installer.
- [x] Shared launcher lock installed with timestamped backup `trading_sudarsan_chakra.py.backup_20261011_171515`.
- [x] **User reports Chakra Bot restarted** on 2026-10-11 ~17:17 BST.
- [ ] Obtain first **post-restart canonical run log**; confirm no errors, existing Reversal works, new signal shadow features/selected tickers logged.
- [ ] Observe first valid 2026-10-12 PRE, RTH, and POST market-session cycles and bar completeness.
- [ ] Verify exact WAP VWAP, selected extra ticker coverage, UK timestamps, dedup and combined Discord payload length using real session data.
- [ ] Confirm lock prevents true parallel scheduled/manual rounds in deployment; avoid force simultaneous tests in market hours.
- [ ] Review `premarket_alert_config.json` **separate gates**; do not enable `auto_backfill` or Discord `enabled` until live evidence is good and user approves.
- [ ] After activation, confirm an actual BUY WATCH delivered and acknowledged before calling it LIVE.

## 8. Operator commands
```bash
cd /root/trading/ASJR
git pull --ff-only origin main
bash RudraScanner/check_chakra_launcher.sh
/root/trading/venv_new/bin/python RudraScanner/install_chakra_round_lock.py --check
/root/trading/venv_new/bin/python RudraScanner/run_now.py --dry-run
```
These commands do not by themselves test real market alerts. The existing bot has been restarted by user; **don't restart needlessly**. Avoid Git clean, destructive data operations, or adding raw market files into Git unintentionally.

**Next-session first question:** Request the newest after-restart Chakra cycle log, including `ASJR Analyst Version`, `RUDRA-PREMARKET | SIGNAL SHADOW`, `RUDRA-PREMARKET | RVOL5 history`, `RUDRA-PREMARKET | ALL SOURCES`, `RUN | SUCCESS` or explicit `SKIPPED_CLOSED_SESSION`. If none exists during closed hours, wait for eligible market session; do not manufacture one. Logs may report exceptions that should be fixed before gate activation.
