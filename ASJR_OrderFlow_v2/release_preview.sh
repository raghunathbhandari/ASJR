#!/usr/bin/env bash
# RC1 staged preview only. No shared importer activation or broker orders.
set -euo pipefail
umask 077
export TZ=Europe/London
cd /root/trading/ASJR
R=/root/trading/ASJR_OrderFlow_runtime
L="$R/live"
P=/root/trading/venv_new/bin/python
V1=ASJR_OrderFlow_v1
die() { echo "BLOCKED | $*" >&2; exit 1; }
mode="${1:---check}"
case "$mode" in --check) [[ $# -le 1 ]] || die 'Usage: --check';; --apply) [[ $# -eq 2 ]] || die 'Usage: --apply <approved exact main SHA>';; *) die 'Use --check or --apply <approved exact main SHA>';; esac
[[ -x "$P" && -f "$L/ticks.sqlite" ]] || die 'Existing runtime/Python not found'
[[ "$(git branch --show-current)" == main ]] || die 'Expected deployed main branch'
# BEGIN SOURCE GUARD
# Never stash/delete unrelated research, runtime or backtesting files.
source_paths=(ASJR_OrderFlow_v1 ASJR_OrderFlow_v2 ASJR_SharedData .github)
check_source() {
    git diff --cached --quiet -- || die 'Staged changes present; preserve and review before release'
    local dirty
    dirty="$(git status --porcelain --untracked-files=all -- "${source_paths[@]}")" || die 'Cannot inspect source'
    [[ -z "$dirty" ]] || { printf '%s\n' "$dirty"; die 'OrderFlow/release source not clean; preserve changes'; }
}
check_target_scope() {
    local before="$1" after="$2" changed
    # Reject any release changing paths outside the approved application scope.
    changed="$(git diff --name-only "$before" "$after" -- . ':(exclude)ASJR_OrderFlow_v1/**' ':(exclude)ASJR_OrderFlow_v2/**' ':(exclude)ASJR_SharedData/**' ':(exclude).github/**')" || die 'Cannot inspect release scope'
    [[ -z "$changed" ]] || die 'Release includes unrelated repository paths; review before deployment'
}
# END SOURCE GUARD
check_source
# Check even dangling symlinks. Never clear a marker.
check_markers() {
    local marker
    for marker in enable_shared_import_v2 shared_import_pilot_approval.json shared_import_recovery_approval.json shared_import_reviewed_repairs.json shared_import_port_hold shared_live_writer_unclean shared_import_coverage_hold.json enable_mckv2_paper_execution; do
        [[ ! -e "$L/$marker" && ! -L "$L/$marker" ]] || die "Existing marker: $marker"
    done
}
check_health() {
    local health
    health="$(mktemp)"
    if ! "$P" "$V1/diagnostics.py" --json > "$health"; then
        "$P" -c 'import json,sys; d=json.load(open(sys.argv[1])); print(d.get("first_failure"))' "$health" || true
        rm -f -- "$health"
        die 'Health check failed; review Discord healthcheck'
    fi
    if ! "$P" - "$health" <<'PY'
import json,sys
data=json.load(open(sys.argv[1]))
rows=data["checks"]
by={r["name"]:r for r in rows}
required=("Disk","RAM","CPU load","Runtime","Gateway process","BOT process",
          "Other BOT/probe","Port 8765","Web API","IBKR maintenance","Collector task",
          "IBKR API","SQLite","Watchlist","Backfill","Paper execution","Order journal","Chart API")
blocked=[name for name in required if by.get(name,{}).get("status")!="PASS"]
streams=[r for r in rows if r["name"].startswith("Stream ")]
if not streams: blocked.append("No verified streams")
blocked.extend(r["name"] for r in streams if r["status"]!="PASS")
if by.get("Order journal",{}).get("evidence")!="0 unresolved request(s)": blocked.append("Unresolved journal not verified")
# Existing non-loopback warning and recent historical events require human review.
blocked.extend(r["name"] for r in rows if r["status"] in ("FAIL","UNKNOWN") or
               (r["status"]=="WARN" and r["name"] not in ("Port 4002","IBKR events")))
for r in rows:
    if r["status"]=="WARN": print("REVIEW |",r["name"],"|",r["evidence"])
if blocked: print("BLOCKED |",", ".join(dict.fromkeys(blocked)));sys.exit(1)
print("PASS | current health and active stream freshness; not proof of flat account")
PY
    then rm -f -- "$health"; die 'Review health blockers'; fi
    rm -f -- "$health"
}
check_markers
[[ ! -e "$R/watchdog_hold" && ! -L "$R/watchdog_hold" ]] || die 'Existing watchdog hold; review'
check_health
old="$(git rev-parse HEAD)"
echo "DEPLOYED | $old"
if [[ "$mode" == --check ]]; then
    echo 'CHECK ONLY | verify positive IBKR flat/no orders, backup, baseline and release approval separately'
    exit 0
fi
target="$2"
[[ "$target" =~ ^[0-9a-f]{40}$ ]] || die 'Exact 40-character approved SHA required'
[[ -t 0 ]] || die 'Apply requires interactive operator; no Discord execution'
# Fetch refs only. Never merge a development branch or promote from this script.
git fetch origin main
[[ "$(git rev-parse refs/remotes/origin/main)" == "$target" ]] || die 'Approved SHA is not current origin/main'
git merge-base --is-ancestor "$old" "$target" || die 'Not a fast-forward'
check_target_scope "$old" "$target"
git cat-file -e "$target:ASJR_OrderFlow_v2/preview.py" || die 'Preview absent'
git cat-file -e "$target:ASJR_SharedData/startup.py" || die 'Candidate startup absent'
git cat-file -e "$target:ASJR_OrderFlow_v2/release_preview.sh" || die 'Release script absent from target'
echo 'Confirm exact target CI passed; baseline reviewed; verified private backup/checkpoint;'
echo 'IBKR paper account positively flat, zero working orders; no other operators/import jobs;'
echo 'reviewed port/firewall and IBKR warnings; safe maintenance-free window; explicit promotion approval.'
echo 'This is UI preview only. Existing V1 execution remains available; do not trade during deployment.'
read -r -p "Type APPLY $target to confirm all evidence: " answer
[[ "$answer" == "APPLY $target" ]] || die 'Not approved'
check_markers
check_health
[[ "$(git rev-parse HEAD)" == "$old" ]] || die 'Source changed during approval'
check_source
check_target_scope "$old" "$target"
echo "PREVIOUS | $old"
echo "TARGET | $target"
trap 'echo "STOP | apply interrupted or failed; preserve watchdog/markers, inspect BOT and broker; no automatic rollback" >&2' ERR
bash "$V1/bot.sh" off
# Do not replace source while the old server still listens or session exists.
if tmux has-session -t '=orderflow_bot' 2>/dev/null; then die 'Old BOT still active'; fi
if systemctl is-active --quiet asjr-orderflow-v1.service; then die 'Legacy unit still active'; fi
ports="$(ss -H -ltn 'sport = :8765')"
[[ -z "$ports" ]] || die 'Old web port still listening'
check_markers
check_source
[[ "$(git rev-parse HEAD)" == "$old" ]] || die 'Source changed during BOT stop'
git merge --ff-only --no-overwrite-ignore "$target"
[[ "$(git rev-parse HEAD)" == "$target" ]] || die 'Unexpected deployed SHA'
# Preserve a previously enabled preview; no execution or shared-import markers created.
if [[ ! -e "$L/enable_mckv2_preview" ]]; then
    (set -C; : > "$L/enable_mckv2_preview")
fi
[[ -f "$L/enable_mckv2_preview" && ! -L "$L/enable_mckv2_preview" ]] || die 'Invalid preview marker'
bash "$V1/bot.sh" start
ready=0
for attempt in {1..12}; do
    if curl --noproxy '*' -fsS --max-time 3 http://127.0.0.1:8765/static/mckv2.html >/dev/null &&
       curl --noproxy '*' -fsS --max-time 3 http://127.0.0.1:8765/api/v2/health >/dev/null; then ready=1; break; fi
    sleep 5
done
[[ "$ready" == 1 ]] || die 'Preview route not ready; inspect private logs, do not blindly restart'
check_markers
echo 'PREVIEW ROUTES READY | legacy importer retained; V2 execution disabled'
# Verify the actual running process matches the approved source, not just a reachable old page.
curl --noproxy '*' -fsS --max-time 5 http://127.0.0.1:8765/api/v2/version | "$P" -c 'import json,sys; from pathlib import Path; d=json.load(sys.stdin); assert d["commit"]==sys.argv[1] and d["version"]==Path("ASJR_OrderFlow_v2/RELEASE_VERSION").read_text().strip(), "Running build mismatch"; print("RUNNING RELEASE | V"+d["version"]+" | "+d["commit"])' "$target"
echo 'NOT RELEASED | run healthcheck, candidate performance probe and manual acceptance; review failures before further action'
