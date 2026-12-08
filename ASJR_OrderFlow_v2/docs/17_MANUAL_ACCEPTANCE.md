# RC1 — manual acceptance and release sequence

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
