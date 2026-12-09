# RC1 — manual acceptance and release sequence

## Current operator instruction — two-command PAPER test releases (9 December 2026 UK)

**Latest clarification (9 December 2026 UK):** UI-only releases do not require a BOT restart. After reviewing the entire deployed-to-candidate diff and confirming it is frontend-only, promote the approved test release; Discord uses only `!GITPULL`, SSH uses only `cd /root/trading/ASJR && git pull --ff-only origin main`, then refresh the browser. Backend or mixed releases retain the two Discord commands / one combined SSH block below. If backend changes have not yet been restarted, treat as mixed. Do not confuse the frontend version with the backend startup identity. This clarification supersedes any earlier unconditional restart wording for UI-only changes.

This is the latest instruction and supersedes older multi-command routine test-release examples below. Single operator, existing PAPER test workspace only. Give exactly one copy-paste SSH block containing both operations, or exactly two separate Discord commands, for the requested access method. Always update relevant documentation and session handover in the same work cycle, including for changes to release instructions. Do not ask the operator to repeat separate status, health, logs or confirmation commands for a normal test update. AI prepares the candidate, reviews scope and reports the exact version/SHA, test status and whether main has been promoted; operator performs test acceptance. If main is not promoted, clearly label the commands conditional. Never represent unrun tests as passed.

**Discord — two commands, run separately:**

```text
!GITPULL
```

```text
!runSCommand orderflow-restart
```

The existing Git helper fetches and fast-forwards main, refusing tracked local changes and divergence. The restart helper checks Gateway/BOT, starts Gateway only if needed, stops/starts BOT, reports final status and recent logs. It is not a broker order reconciliation or full acceptance test.

**SSH — one copy-paste block, update then restart/status/logs:**

```bash
cd /root/trading/ASJR &&
git pull --ff-only origin main &&
{
    bash ASJR_OrderFlow_v1/bot.sh off &&
    bash ASJR_OrderFlow_v1/bot.sh start
    rc=$?
    bash ASJR_OrderFlow_v1/bot.sh status
    bash ASJR_OrderFlow_v1/bot.sh logs
    test "$rc" -eq 0
}
```

For Discord, run the second command only after the first succeeds and confirms the intended update. SSH uses && so a failed pull prevents the restart. Confirm the intended main version before running either workflow. Operator must ensure PAPER account is flat, zero working/uncertain orders, no active draft or concurrent release, safe maintenance-free window, and no intentional recovery hold. Stop on refusal or error; no automatic retry, forced reset, stash, marker bypass or order cancellation. Refresh browser to verify version. Routine PAPER test release only; production acceptance, live execution, shared importer cutover, recovery and activation remain distinct reviewed procedures with their existing safeguards. The two-command preference does not authorize changing broker/activation markers or promoting unreviewed code automatically. Existing guarded scripts remain available for non-routine releases.

Current application candidate V2.0.29 at `9d27153cb312ff7f447b81dd2d6b0ba0b6c765fd`; tests and main promotion pending at this documentation update. Documentation-only change; no runtime code or application version increment.


8 December 2026 UK. Single-user app. Exact verified code commit `9cab4ca5327a819880c12998853fc521cb2fbb17`. [CI 48059105838](https://github.com/raghunathbhandari/ASJR/actions/runs/48059105838): 324 Python cases plus JS/Chromium. Development only. No production promotion or startup authorized by this document.

## R1 — existing V1 preflight (read-only; first action)
From Discord: `!runSCommand orderflow-healthcheck`. Or SSH:
```bash
cd /root/trading/ASJR/ASJR_OrderFlow_v1 && bash bot.sh healthcheck
```
Check broker positively in IBKR paper account: flat positions, zero working orders, journal unresolved zero. Check actual installed commit, current selected contract, healthy receiving feed, RAM <85%, maintenance not active. If any missing or uncertain, stop and review; no resolve/restart just to make status green.

Read-only baseline tool: docs/15. To run the exact reviewed baseline script without changing deployed code, use temporary files and existing vendor. Close other chart/probe tabs and use a healthy selected ticker.
```bash
(
set -euo pipefail
cd /root/trading/ASJR
git fetch origin develop/orderflow-v2
git rev-parse HEAD
git cat-file -e 9cab4ca5327a819880c12998853fc521cb2fbb17^{commit}
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
mkdir -p "$tmp/ASJR_OrderFlow_v2" "$tmp/ASJR_OrderFlow_v1/web/vendor"
git show 9cab4ca5327a819880c12998853fc521cb2fbb17:ASJR_OrderFlow_v2/live_validate.py > "$tmp/ASJR_OrderFlow_v2/live_validate.py"
ln -s /root/trading/ASJR/ASJR_OrderFlow_v1/web/vendor/lightweight-charts.standalone.production.js "$tmp/ASJR_OrderFlow_v1/web/vendor/lightweight-charts.standalone.production.js"
mapfile -t pids < <(ss -H -ltnp 'sport = :8765' | grep -oE 'pid=[0-9]+' | cut -d= -f2 | sort -u)
[[ ${#pids[@]} -eq 1 ]] || { echo 'BLOCKED: confirm unique server PID'; exit 1; }
/root/trading/venv_new/bin/python "$tmp/ASJR_OrderFlow_v2/live_validate.py" baseline --pid "${pids[0]}" --frames 5,15,60 --seconds 60
)
```
This makes GET requests only, not a broker subscription or deployment. Do not run under resource pressure. Keep aggregate results private.

## R2 — approved read-only app preview, legacy importer remains
After R1 reviewed and explicit promotion/restart approval, use docs/15 safe promotion process. Confirm exact promoted commit CI, backup, broker reconciliation, no maintenance. Keep shared-import enable/approval absent and V2 paper-execution marker absent. Preview marker enables existing same-origin /static/mckv2.html. One BOT only, no Gateway restart. Existing V1 remains reference. Do not deploy from a dirty tree.

Manual checklist (record PASS/FAIL/BLOCKED, ticker/timeframe, UK time, issue; do not share private raw ticks):
- [ ] V1 and V2 load, existing selected ticker and contract match.
- [ ] MES, MNQ, COHR; 1/5/15/60/240m; independent frames; ticker change and reconnect.
- [ ] OHLCV, VP, footprint and delta compare against stable V1 bars; source/coverage labels, missing not zero.
- [ ] VWAP/bands and 15m opening range: verify source and accept or adjust proposed duration. New candidate-only analytics need R3 for full verification.
- [ ] Seven palettes, desktop and mobile, resize/maximize, hide panel, older bars and optional linked crosshair.
- [ ] Draft BUY and SELL: drag ENTRY/TP/SL, cancel and Test OK; no broker order. MES quantity fixed one.
- [ ] L1/tape, blotter and separate reports, LogsView/health; connection failure visibly disables entry.
- [ ] Resource/latency baseline and candidate comparable frames; opening burst and 60-minute soak. Actual targets in docs/15.

## R3 — separate approved shared importer cutover, read-only
Follow SharedData/CUTOVER.md. Verify stops, backup, watchdog hold and pacing cooldown. Never run duplicate data owners. No paper execution. Compare full shared source including repair provenance, coverage and VWAP/ORH/ORL; watchdog and Discord delivery, recovery, rollback. Unsupported coverage stays blocked. No automatic approval or hold clearing.

## R4 — separate paper acceptance
Only after R2/R3 pass and separate reviewed execution-enable design/approval: verify actual paper owner, one MES entry, acknowledgement/journal, edit/cancel/close, no unresolved resend. Existing shared read-only startup intentionally disables visual execution. No live orders or real money.

## R5 — release
Explicit operator approval after all gates, documented results, actual resources/rollback. No partial user release or automatic promotion.

Current status: R1 awaiting operator evidence; R2–R5 not executed. No code changes in this RC1 documentation update.

## RC2 — guarded preview deployment preparation (8 December 2026 UK)
V1 health on operator VPS showed IBKR MES/COHR permission errors 354/10089/10189; fresh BOT restart did not resolve COHR. Operator confirmed subscription issue and is addressing it. Release remains blocked until fresh health and baseline evidence. Added `ASJR_OrderFlow_v2/release_preview.sh`: default `--check` read-only local diagnostics; `--apply <exact approved main SHA>` interactive only, requires clean main, fresh active stream health, no holds/activation markers, positive operator confirmation of flat account/no working orders, backup, baseline, exact CI, safe window and firewall review. Applies fast-forward of already separately approved/promoted main only; does not promote branch. BOT-only stop/start with exclusive port checks, V2 read-only route readiness, existing legacy importer and V1 paper owner retained. No automatic repair/rollback, Gateway change, paper order, shared activation or second service. Route readiness is not live-data acceptance; post-start health/manual/performance gates remain. Shared importer and paper enable remain separate reviewed stages. Bash syntax check added to offline CI; no VPS execution or end-to-end shell deployment testing. CI pending at commit.

### Script usage after subscription recovery
Before promotion, from deployed main, fetch candidate ref and extract script without checkout: `cd /root/trading/ASJR && git fetch origin develop/orderflow-v2 && git show origin/develop/orderflow-v2:ASJR_OrderFlow_v2/release_preview.sh > /tmp/asjr-release-preview.sh && bash /tmp/asjr-release-preview.sh --check`. Run baseline above and review results. Before apply, obtain separate release approval and exact promoted main SHA with successful CI. Extract script from that exact SHA, not a moving branch, then `bash /tmp/asjr-release-preview.sh --apply <approved-40-character-main-sha>` interactively. No apply before approval. Do not auto-retry if failure after stopping; inspect broker and current source/marker state. Shared cutover remains governed by CUTOVER.md, no automatic approval generation.

## RC3 — actual Chromium UI screenshot evidence
RC2 release script CI 48072544405 passed on fbc9ce3. User requested real desktop browser screenshots, not mocks. Existing regression now optionally captures dark desktop, draft and ultrawide light PNGs and retains CI artifacts; a fixture-only compressed desktop screenshot is emitted for reviewer inspection. All data remain synthetic, no live orders or credentials. No application/production changes. Existing static fixture has repeated bars, one footprint bin and no real quote; screenshot validates layout, not market realism or live execution. CI pending; manual visual acceptance remains mandatory.

## RC4 — Institutional V1 chart feedback and history navigation (8 December 2026 UK)
User requires current market-price line/reference levels and independent timeframe/chart modes on all V2 charts, plus dragging into earlier available history including Dec 1. Existing five independent timeframe/mode selectors retained with clearer V1-style mode names. Explicit overlay/native stacking and theme-contrast market-price line on all panels, including overlay above VP; browser regression now checks non-empty canvas pixels and controls. On a real pointer-up/wheel navigation gesture near oldest loaded bars, request another bounded 500 bars using the existing single workspace socket, preserving prior chart state and anchor across prepend; disable new drafts until new data received. No extra historical broker request or importer modification. Explicit menu history expansion retained. Current server 10,000-bar/8 MiB cap remains; reaching Dec 1 depends on retained snapshot/coverage and selected timeframe, and is not certified by offline fixture. Renko auto-prepend excluded due to synthetic indices. CI pending; no production changes. Existing main remains unchanged.

## RC5 — Institutional V1 DOM and order ticket parity (8 December 2026 UK)
RC4 CI 48115117430 passed. User supplied V1 DOM and requested same trade controls and charts. V2 now uses compact 204px DOM with 25 tick rows, highlighted bid/ask cells, current price middle cell, explicit L1-only/unknown depth, collapsed recent tape. Same existing single socket, no additional subscriptions. V1-style order ticket: select BUY/SELL, then LIMIT/MARKET, always visible Entry/SL/TP fields and risk/reward/R:R, OK/Cancel, P&L, existing chart drag and broker modify/cancel/close. MES quantity 1 unchanged. Preview remains local draft only until separate paper activation and confirmed broker state; no safety bypass, no changes to V1 or importer. Screenshot shown by operator was older main preview (missing current controls), not latest branch. Browser tests updated for staged ticket and empty L1. CI pending. Actual drag/history and paper acceptance still mandatory.

## RC6 — visible release identity (8 December 2026 UK)
RC5 CI 48116113215 passed. Operator screenshot still shows old main preview, not RC5. Assign unique V2 release 2.0.6 in RELEASE_VERSION and visible header, browser title, versioned asset URLs, no-store /api/v2/version (running startup Git SHA), health release identity and deployment verification. Every future UI/application release must increment version, update HTML/asset query strings, test and report exact CI/commit; never reuse release numbers. CI checks consistency; operator must verify displayed UI version and backend SHA after deployment. No production promotion or restart in this change. V2 paper activation remains separate. RC6 CI pending.

## RC7 / V2.0.7 — Institutional V1 code parity review (8 December 2026 UK)
User requested complete feature comparison and an update script at the end of every response about a release. Audit confirms RC4/5 implemented per-chart timeframe/mode, current mark/refs, profiles/delta, DOM and staged ticket. Added V1-style date ticks/UK crosshair timestamps, draft chart labels with direction/quantity/price/gross amount, and read-only broker Entry/SL/TP/risk/reward fields when one unambiguous position or pending entry exists. Missing/ambiguous broker fields remain blank, no submission changes. History actual Dec 1 availability remains unverified: existing archive producer depends on configured floor and packet caps, no raw tick request added. Remaining gaps: exact V1 icon menu/market metrics and scroll-extension appearance (V2 uses existing selectors/packed labels), actual all-chart rendering, history navigation and paper acceptance. No full parity certification; no main promotion, VPS restart or paper activation. V2.0.7 CI pending. Always provide exact version/commit and guarded update commands, not an unpromoted main update.

## V2.0.8 — preserve unrelated VPS working files (8 December 2026 UK)
V2.0.7 CI 48117835265 passed. Operator VPS deployment blocked by unrelated research/backtest/runtime files. Source guard now requires no staged changes anywhere and clean OrderFlow V1/V2/SharedData/.github paths; checks exact target diff contains only those paths, repeats checks before stop/merge, and uses fast-forward with --no-overwrite-ignore. Unrelated unstaged files are preserved, not stashed, deleted or committed. Research cleanup is an explicit operator action scoped to generated research folders, not a release prerequisite or automatic broad deletion. Three isolated temporary Git tests cover allowed dirty unrelated files, disallowed app/staged changes, target scope and actual safe fast-forward. Version bumped to 2.0.8. Existing health, backup, broker-flat, explicit main promotion and paper/collector gates unchanged. CI pending; no deployment.

## Latest operator handover — 8 December 2026, 17:30 GMT (supersedes earlier status)
- Verified application candidate **V2.0.8**, exact SHA `ef5975a49c7202d426492b23af0141cf8ef23850`, [CI 48118742299](https://github.com/raghunathbhandari/ASJR/actions/runs/48118742299) completed SUCCESS. V2.0.7 CI also passed. This handover-only commit is not a new application release.
- Remote main last checked `7e71f4ef7411039d54d81e42d96465dde498b367`; operator VPS HEAD reported `300695523d202181d2ace0867772ea10e39c458c` (not the same as remote main). Verified candidate is a descendant of both; VPS-to-candidate diff restricted to application/release paths. Recheck both immediately before promotion; never reset/force.
- Operator ran exact V2.0.8 release script --check successfully at 17:29 GMT: current health and active stream freshness PASS; Port 4002 non-loopback binding REVIEW remains. No deployment yet. Earlier 17:01 health confirmed MES/COHR fresh trades and quotes, paper connection ready, journal zero unresolved; earlier bounded backfill warning no longer blocked the latest precheck. Journal zero is not proof of flat positions or zero working orders.
- Pending: positively verify flat IBKR PAPER account and zero working orders, verified private backup/checkpoint, V1 baseline, reviewed firewall/private binding and safe maintenance-free window. Obtain explicit approval for main fast-forward promotion of the exact tested candidate. Do not promote this documentation-only follow-up in place of the tested application SHA without checking its own evidence.
- After approval/promotion, operator executes guarded --apply command below; BOT restart only, keep Gateway and existing collector. Confirm header V2.0.8 and /api/v2/version exact SHA, health and browser acceptance. No shared-import or paper execution marker. Actual VPS render/drag to Dec 1, data coverage, footprint, profile, V1 visual parity and performance/soak still pending; do not claim validated on live data. Paper execution and exclusive shared importer cutover separate gates.
- User wants short replies, exact update script at end of each release response, unique incremented application version, docs and handover updated each task. Research cleanup explicitly scoped to generated research files; never delete unrelated state/backtests/locks. Source guard allows unrelated unstaged files; staged changes or dirty OrderFlow source block.

### VPS operator commands
```bash
cd /root/trading/ASJR &&
git fetch origin develop/orderflow-v2 &&
git show ef5975a49c7202d426492b23af0141cf8ef23850:ASJR_OrderFlow_v2/release_preview.sh > /tmp/asjr-release-preview.sh &&
bash /tmp/asjr-release-preview.sh --check
```
Only after verified prerequisites and approved exact SHA is origin/main:
```bash
bash /tmp/asjr-release-preview.sh --apply ef5975a49c7202d426492b23af0141cf8ef23850
```
Then verify `curl -fsS http://127.0.0.1:8765/api/v2/version` and Ctrl+F5 at `http://localhost:8765/static/mckv2.html`. Do not rerun blindly if blocked.

### New AI session prompt
Continue ASJR OrderFlow V2 and ASJR Shared API Data Import in private GitHub raghunathbhandari/ASJR, branch develop/orderflow-v2. Read this latest handover section and V2 docs/17_MANUAL_ACCEPTANCE.md, docs/16_FEATURE_PARITY.md, SharedData CUTOVER.md, and existing V1 handoff. Reverify branch/main/CI. Candidate V2.0.8 ef5975a49c7202d426492b23af0141cf8ef23850 CI passed; VPS precheck passed 17:29 GMT; still not deployed. Next: collect missing broker-flat/zero-orders, backup, baseline and firewall review evidence, confirm explicit main promotion approval, then provide guarded exact deployment script. Preserve V1 importer, single SQLite, existing broker clients and fixed MES 1 contract. Do not enable V2 paper or shared importer without separate acceptance/approval. Institutional V1 is visual/functional reference; validate live chart lines/modes/timeframes/history through Dec 1 if covered, DOM and trade controls. Keep responses short; end every release update with script, version, commit and CI. Update Git docs and session handover after each task.

## Session continuation — V2.0.8 R1 readiness recheck (8 December 2026 UK)
GitHub independently rechecked: exact application SHA ef5975a49c7202d426492b23af0141cf8ef23850 reports push CI 48118742299 completed success; RELEASE_VERSION 2.0.8. Main remains 7e71f4ef7411039d54d81e42d96465dde498b367 (candidate ahead 58, behind 0); reported VPS HEAD 300695523d202181d2ace0867772ea10e39c458c (candidate ahead 60, behind 0; all 112 returned changed paths within release scope). Development head at inspection 23586fd3304b14a640b19b66c3224133a8ee11d0 is one documentation-only commit after the tested candidate. No new application release or promotion. Operator precheck PASS at 17:29 is historical evidence, not a new live check. Next run R1 exact read-only baseline from the pinned RC1 script above/linked manual acceptance doc (5,15,60 minute frames, 60 seconds, unique web PID, current healthy selected contract). Collect only aggregate results privately. Confirm actual connected PAPER account flat and zero working orders, unresolved journal zero, private verified backup/checkpoint, port 4002 firewall/private binding and safe maintenance-free window; no empty/disconnected account evidence. Obtain explicit approval before promoting exact tested candidate and using guarded apply. Then read-only Institutional V1 parity (all charts, mode/frame, history, DOM, draft ticket, data/coverage and performance) before shared importer and paper gates. No importer/trading logic changes, marker creation, orders, BOT/Gateway restart or VPS access in this session. Recheck refs and health again before any apply.

## V2.0.9 — compact chart headers and Institutional V1 draft dragging (8 December 2026 UK)
Operator screenshots show running V2.0.8 and request chart tools in unused top header space plus independently draggable ENTRY/TP/SL labels. Move existing controls into each chart heading, combine candle readout/navigation in a separate compact row; narrow panels wrap naturally, without absolute overlays. Replace canvas-only draft labels and line hit-test with V1-style DOM label/line pointer capture, price-coordinate conversion, tick snap, immediate ticket field sync, cancellation restore, explicit OK gating during drag. MARKET entry remains reference-only per existing V2 logic, TP/SL editable. Broker working-order adapter, server submission guards, importer and existing V1 files/logic unchanged (documentation only in V1). Browser regression exercises all three draft handles, cancellation, market reference and header bounds on desktop/ultrawide/mobile; CI pending. Actual live desktop/mobile acceptance still required. No new production deployment or approval; use the guarded exact-SHA preview process after CI and safe release prerequisites.

## V2.0.9 CI verification — 8 December 2026 UK
Exact application SHA 0bc5bcb2fbcb01981e201ebd5a51b16bf741b45d: [CI 48121796559](https://github.com/raghunathbhandari/ASJR/actions/runs/48121796559) completed SUCCESS. Main at inspection ef5975a49c7202d426492b23af0141cf8ef23850 (V2.0.8); V2.0.9 not promoted or deployed by this session. Operator reports update done, but current VPS SHA, broker-flat/zero-orders, private backup/checkpoint, baseline and firewall review have not been independently verified. Use exact tested SHA only; guarded precheck, positive operator evidence and explicit interactive confirmation before non-force fast-forward promotion, then existing release_preview.sh --apply. Keep V1 importer and V2 execution marker unchanged. Manual live drag/header acceptance pending. This documentation-only follow-up does not change the application release.

## Fixed update/release procedure (operator instruction, 8 December 2026 UK)
Use ASJR_OrderFlow_v2/docs/18_RELEASE_PROCEDURE.md as the canonical procedure across sessions. Every application release uses the same separate VPS update/precheck and two-line guarded apply command (only exact SHA changes). AI verifies CI and handles explicitly approved non-force GitHub main promotion separately; never include git push in the VPS apply command. Do not call apply ready before main is confirmed at the exact tested SHA. Preserve existing safety gates and importer; update this runbook only if operator explicitly requests a procedure change. V2.0.9 CI passed; main remains V2.0.8 at inspection. Documentation only; no new version or deployment.

## Fast UI test release — operator decision, 8 December 2026 UK
For UI-only changes use the dedicated `ASJR_OrderFlow_v2/release_ui.sh` route. No broker/health/backfill/backup/baseline prompt or BOT/Gateway restart for UI-only releases; no runtime marker modification. Git ancestry, exact approved main SHA, allowed path scope, clean app source and disabled V2 paper execution are the only protective guards. V2 static HTML/JS/CSS are read directly from disk by existing server.py/preview.py; browser Ctrl+F5 loads new UI. Close/finish any unsent drafts before refresh. /api/v2/version is the startup backend identity and may retain the previous version; UI header is the frontend identity. If deployed HEAD has backend changes relative to candidate, use original guarded backend procedure, never bypass. Separate shared-import/paper gates unchanged. For this UI test, V2.0.9 exact candidate 0bc5bcb2fbcb01981e201ebd5a51b16bf741b45d passed CI 48121796559; V2.0.8 main-to-candidate diff is UI/docs/browser-test/version only. Release tooling/docs only, no new application version. No VPS execution tested here.

## V2.0.10 — OK / Cancel and explicit execution-block feedback (8 December 2026 UK)
Operator screenshot shows V2 paper connected but execution disabled by server and Test OK. Confirmed existing frontend previously discarded a validated draft without sending when unarmed; server capability requires private enable_mckv2_paper_execution marker and existing enabled visual paper owner, non-demo and no shared read-only mode. Rename confirmation button permanently to OK. On valid draft when execution unavailable, retain all prices and show explicit no-order-sent reason (server disabled, arm missing, stale or unavailable account); never silently treat OK as a successful trade. If armed and canOpen, existing confirmed V2 paper route delegates unchanged to V1 execution owner; no automatic retry, no guard bypass. Cancel remains local. Browser regression asserts OK label, retained draft and zero order calls when capability false. No broker/backend/importer change or activation. Actual paper acceptance and separately authorized marker activation remain pending. CI pending; fast UI-only release after successful exact CI.

## V2.0.11 — fast UI iteration and close-price label hit targets (8 December 2026 UK)
Operator explicitly requests finishing UI/basic feature flow first; defer data and full runtime acceptance. CI for V2.0.10 (48125731930) failed in browser fixture when dragging SL, which did not enter drag state; Python and preceding JS suites passed. Likely overlapping label/line hit areas. V2.0.11 removes transform-created per-line stacking contexts, makes label buttons layer above line hit strips and staggers close-price labels into separate lanes. Browser regression now checks that the target label is actually hit; test not yet verified. Retains V2.0.10 OK/Cancel and explicit blocked-order feedback. No backend/importer or execution enable change. UI-only test releases are operator-authorized without waiting for CI; CI remains advisory and any failure must be reported and fixed, not represented as PASS. AI promotes exact scope-checked UI candidate to main before supplying the usual one-command UI update. No health/backfill/prompt/restart; basic non-destructive Git/scope and disabled V2 paper-execution guards remain. Full backend/shared importer/paper acceptance separate. No live or paper orders sent by AI.

## UI development phase — CI paused (operator instruction, 8 December 2026 UK)
Automatic ASJR OrderFlow V2 CI push triggers removed. Retain existing test files and manual workflow_dispatch definition for later; do not trigger CI, run acceptance gates or require CI success for UI review until operator explicitly requests validation. Supersedes earlier advisory-CI and CI-required UI release instructions. Continue one-command fast UI releases: AI scope-checks and promotes exact UI candidate, operator runs existing release_ui.sh and Ctrl+F5. No version increment for this tooling/docs-only change. The exact V2 workflow file is allowed in fast UI Git scope so its trigger configuration cannot block future UI-only releases; no other workflow or backend path exception. Keep non-destructive Git scope checks and execution safeguards unchanged. Existing main remains V2.0.11 760f5e82c58668b6293cecd69614a1d4c5694251; merge the tooling with next UI candidate. No VPS action needed. Any previously queued run is not cancelled by this edit. Re-enable/trigger validation only on operator request before backend, data or paper acceptance.

## V2.0.12 — simple PAPER test workflow and response activity (8 Dec 2026 UK)
Operator requests UI/basic PAPER workflow and logging all cases before live/data validation. OK is the explicit open-order confirmation; no extra arm checkbox or open confirmation popup. Immediately lock OK/Cancel and draft editing while sending. Show UK-time order attempt, request ID, bracket prices, HTTP outcome and round-trip milliseconds below ticket; sound on response, distinct acknowledgement vs uncertain/pending. Local blockers logged as no order sent; acknowledged is not filled. Existing V1 execution owner, server PAPER-only checks, contract, MES 1, journal/reconciliation and no-resend protections unchanged. V2 PAPER capability still requires explicit operator enable marker; UI updates no longer require marker absent (static scope only; finish in-flight actions before refresh). CI paused; browser/manual verification deferred, existing fixtures require update for removed arm. No actual broker order submitted by AI. Operator may enable PAPER capability separately when confirmed connected to paper, using the existing private marker, and verify endpoint. No live activation.

## V2.0.13 — themed working-order labels (8 Dec 2026 UK)
Operator screenshot confirms a visible broker-reported PAPER position with TP and SL after OK; all DOM label borders previously hardwired to positive theme token. Use selected theme positive for TP, negative for SL, and signed estimated/running P&L for ENTRY/POSITION (neutral if flat/unknown); apply same colour to label, close control and plotted line. No broker or data changes; CI paused by operator; visual acceptance pending. Fast UI update only, no restart.

## V2.0.14 — essential V1 trading parity (8 December 2026 UK)
Operator asks only necessary improvements. Selected: hover/focus working label to front, keep read-only/pending labels visible, projected gross amount during active-order drag, pending colour/status, panel P&L in USD/points/ticks with theme colour, filled/remaining and external order status in working blotter, detailed click/drag/price/request logs. Existing amendment confirmation and broker guards retained; no changes to draft reversal, quantity editing, or uncertain-response lock (reconcile before retry). UI-only, no backend, CI remains paused, manual paper verification pending. No order sent by AI.

## V2.0.15 — lighter supporting charts (8 December 2026 UK)
Operator requests removing volume profile graphics (both sides) and bottom delta bars from both Candlestick and VWAP supporting charts. Explicit per-panel options disable these rendering paths and reclaim reserved profile lane and delta-strip space on both subcharts; main Footprint chart unchanged. Preserve market/reference price levels, VWAP, chart modes, candle readouts and VP review functionality; underlying shared stream, calculations, broker and data unchanged. Rendering-only optimization; no measured server or network improvement claimed. CI paused; manual visual review pending.

## V2.0.16 — independent subchart reference lines toggle (8 December 2026 UK)
Operator requests a true/false option beside the timeframe selector on both supporting charts. Each has an independent Lines ON/OFF button, default ON, stored with existing local preferences. OFF removes native reference price lines, axis tags and overlay reference labels (POC/VAH/VAL/PDH/PDL/etc.) only on that panel. Current market price and VWAP series remain visible; main chart unchanged, existing global market-label setting retained. No data, broker, or server changes. CI paused by operator; visual review pending.

## V2.0.17 — lightweight chart workspace (8 December 2026 UK)
Operator requests removing entire duplicate bottom order/position/history panel, managing orders from separate existing Order Management and Transaction Report pages. Removed bottom panel, splitter, table rendering and workspace trade-history script initialization/load. Keep separate menu links, active chart order handles, trading ticket, last action status, response sound and existing ticket activity/LogsView unchanged (operator latest feedback: logs fine now). Shared account stream retained because chart positions and P&L require it. No data/backend changes, CI paused; manual visual review pending. Historical trade-history module remains in repository, not loaded on workspace.

## V2.0.18 — icon-and-text workspace menu (8 December 2026 UK)
Operator requests removing textbox-looking navigation/action buttons. Menu actions and page links now use compact inline SVG icons and plain text rows, theme-coloured hover/focus, disabled state, and grouped headings; checkboxes, selectors and numeric input remain real controls. Existing action IDs, links and handlers preserved. No additional JS library, network request, backend, order or data change. CI paused; manual visual review pending.

## V2.0.19 — stable main chart OHLC readout (8 December 2026 UK)
Operator reports main chart flicker from OHLC detail row wrapping/resizing and requests distinct label/value colours. Main detail row fixed at 26px, no wrap; horizontal overflow can scroll without adding height, navigation remains visible. Static OHLC/flow pair nodes updated only when needed; neutral labels muted, values stronger, close/change/delta use selected theme sign colours. Subchart readouts unchanged. No data, broker or server changes. CI paused; manual chart flicker review pending. No claim that other resize causes are eliminated.

## V2.0.20 — comma-separated display prices (8 December 2026 UK)
Operator requests UK-style thousands separators, e.g. 7,263.00. Grouped two-decimal display formatting for OHLC, last price, DOM/tape, reference labels, native price axis, draft and broker order labels, VP review and dollar amounts. Numeric editable order inputs, tick rounding, payloads and existing V1 separate management/report pages unchanged to avoid changing execution semantics. CI remains paused, visual acceptance pending; no server, importer or broker logic changes.

## V2.0.21 — main chart unrestricted candle width (8 December 2026 UK)
Operator reports candles clipped at right VP lane. Removed the profile exclusion width and vertical divider, allowing candles, footprint rows, balloons and bottom delta bars to render across the full plot up to the price scale. Both D0 and D-1 profile bars remain background graphics painted before candles; existing axis/price labels preserved. Fit no longer reserves extra space for the profile. Supporting charts remain profile-free and unchanged in purpose. UI only, no data or trading changes; CI paused and visual review pending.

## V2.0.22 — supporting chart left inset (8 December 2026 UK)
Operator requests a minimal gap from the left edge of both supporting charts. Added 8px left margin to the native plot container, so the chart, overlay, crosshair and time axis share the same inset. Main chart unchanged. CSS-only, CI paused, visual review pending. No data or broker changes.

## V2.0.23 — Data Logs: D0 / D-1 candle and SR visibility (8 December 2026 UK)
Operator prioritizes 1-minute OHLCV for SR lines before slower tick recovery. LogsView adds Data Logs tab with six MES/MNQ/COHR session rows, expected closed nominal minutes, valid 1-minute candle count, absent minutes and RTH gaps, UK-time contiguous absent ranges, PDH/PDL/OVH/OVL/ORH/ORL values or unavailable/provisional, and separate historical tick coverage (unknown when not reported). Uses existing /api/state?symbol=...&minutes=1 sequentially on tab open or manual refresh only, abort on leave/close, no new stream or background snapshot polling. Session windows nominal ET (CME 18–17, COHR SMART 21–20 per existing policy), weekday fallback for prior date, not exchange schedule verification; no-trade minutes/halts/holidays can be absent without an import fault. Excludes current incomplete minute. Counts displayed valid candles, not official-volume parity or full SR certification. Existing importer priority and broker/backend unchanged. User's future requirement: missing D0/D-1 1-min candles before eligible historical tick requests; validate scheduling and completeness separately. CI paused; VPS and browser acceptance pending.

## Manual D0/D-1 candle repair (8 December 2026 UK)
Operator explicitly requests one-off tmux recovery of COHR and MNQ 1-minute OHLCV for 7–8 December only. Standalone script docs/tools/recover_d0_d1_candles.py, extract with git show into /tmp and execute with deployed V1 PYTHONPATH and existing venv; no checkout or app release required. Uses existing history lease/client 184, read-only paper Gateway, bounded 25s request spacing, resource/maintenance/shared-owner guards, contract identity validation and closed minute filters. Inserts only missing official OHLCV rows, no tick jobs/checkpoint advancement or order changes. COHR calendar refreshed only when broker schedule confirms both requested dates; does not invent bars. Reports remaining absent minute ranges (sparse/no-trade not proof of import failure). Normal history worker resumes after lock release; live collector stays running. No VPS execution or actual completeness claim yet. Recheck Data Logs and SR separately. Existing version V2.0.23 unchanged.

## V2.0.24 — Frontend startup / ticker feed fix (8 December 2026 UK)
Mobile V2.0.23 screenshot showed empty ticker, Awaiting feed and Connecting; V2 health had zero clients. Source review found V2.0.20 regression: workspace-tools.js eagerly evaluated core.formatPrice outside the scope of core, preventing ASJRWorkspaceTools initialization and the app from reaching connect(). Move formatter lookup into review(core) and browser init using ASJRChartCore. Preserve shared grouped price formatting, all chart/ticket behavior, and Data Logs. Cache-bump all V2 assets. No importer/backend/stream/order changes; no restart or CI. Mobile and desktop reload acceptance pending. The standalone 7–8 Dec candle repair script remains under docs/tools; it did not change running Python code.

## V2.0.30 — main chart reference lines always visible (9 December 2026 UK)
Operator explicitly requires main chart PDH/PDL, OVH/OVL, ORH/ORL and profile reference lines to remain visible regardless of saved settings or Labels ON/OFF. Main panel ignores legacy lines.footprint preference, paints available in-range reference strokes independently above profile/footprint canvas, uses native axis labels only when enabled, and hides only reference names/tags when Labels OFF. Current price, order lines and two subchart independent Lines/Labels remain unchanged. Missing/unavailable data is not fabricated. Added renderer unit/browser assertions; tests not executed here, operator PAPER test acceptance pending. Routine release: promote approved test candidate to main, Discord !GITPULL then !runSCommand orderflow-restart (SSH one block per current release guide). No backend or importer changes.

## V2.0.31 — direct main reference label toggle (9 December 2026 UK)
Operator reports V2.0.30 did not hide chart reference labels. Previous implementation re-read browser storage during render, which could defeat the toggle if persistence was unavailable. In-memory state now owns the toggle, updates the active renderer directly, and is retained across data frames; persistence is only for reload. Main labels OFF removes all native reference-price objects and passes no reference names to canvas; horizontal strokes remain independently painted. Live mark/order labels and subcharts unchanged. Added rendered-state assertions and canvas text capture in browser fixture, plus axis option tests. No actual browser/VPS acceptance verified here; UI-only candidate; no BOT restart needed if prior backend V2.0.29 already running. Documentation and handover updated.

## V2.0.32 — Manual Data Downloader (9 December 2026 UK)
Menu → LogsView → Data Logs → Manual Data Downloader. Reuses `docs/tools/recover_d0_d1_candles.py` (yesterday's script), now dynamic D0 and previous broker-confirmed trading date for MES, MNQ, COHR. Only elapsed 1-minute OHLCV gaps; skip complete windows, insert missing rows only, current registered futures contract, same existing history lease/client 184, 25-second spacing, readonly IBKR, maintenance/resource/shared ownership guards. COHR EARLY route attempted separately; unsupported/no-trade minutes remain unverified; no tick requests or trading operations. Fixed same-origin POST, no user-supplied arguments, one subprocess at a time with bounded timeout and shutdown cleanup. Status and sanitized progress visible in Data Logs, coverage refreshed on completion while tab open; recheck and rerun manually, no automatic scheduled download. No importer cutover. Backend + UI release requires normal two Discord commands. Tests/actual broker and mobile acceptance pending.

## V2.0.33 — same Lines / Labels controls for all three charts (9 December 2026 UK)
Operator supersedes the earlier main-lines-always-on instruction. Main Footprint chart now has the same two checkboxes adjacent to its timeframe as both subcharts. Lines OFF hides reference strokes and associated labels; Lines ON + Labels OFF keeps strokes only; both ON shows all available reference annotations. Each chart owns independent in-memory visibility state, saved for reload, and directly updates its renderer; existing per-chart saved preferences respected. Removed redundant main header/menu label toggles. Main strokes still use foreground canvas so footprint/VP cannot obscure them; order/current price marks unchanged. UI only relative to V2.0.32; Git pull + browser refresh, no restart if V2.0.32 backend is already running. Otherwise complete V2.0.32 backend restart once. Unit logic and browser fixture updated; real browser acceptance pending.

Manual downloader clarification: V2.0.32 already enforces one server-side task per running dashboard (duplicate POST refused before creating another task, including from a second browser), disables repeat clicks in the browser, and holds the existing exclusive historical-import lease. Only D0/D-1 closed one-minute OHLCV candle gaps for MES/MNQ/COHR are eligible for insertion; no tick recovery or older-day backfill. V2.0.33 adds a duplicate-start regression test without changing the downloader runtime. Tests pending operator acceptance.

## V2.0.34 — Footprint price-level delta bars (9 December 2026 UK)
Operator clarified green/red bars inside footprint candles, not the bottom delta strip. Dedicated 22px track alongside the signed delta, proportional to each candle's largest grouped price-level absolute delta, minimum visible width 3px for nonzero delta. Positive green, negative red, independent of candle scheme; zero has no coloured bar. Existing inferred buy/sell rows and grouping preserved; no fabricated data. Footprint rows still require sufficient zoom and captured footprint data. Bottom strip, reference controls, and backend unchanged. UI-only release relative to V2.0.33; pull and refresh (backend restart only if earlier V2.0.32 not applied). Logic tested locally, browser acceptance pending.
