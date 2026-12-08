#!/usr/bin/env bash
# Fast UI-only preview update. No health probe, broker calls, restart or marker changes.
set -euo pipefail
cd /root/trading/ASJR
die() { echo "BLOCKED | $*" >&2; exit 1; }
[[ $# -eq 1 && "$1" =~ ^[0-9a-f]{40}$ ]] || die 'Use release_ui.sh <exact approved UI SHA>'
target="$1"
[[ "$(git branch --show-current)" == main ]] || die 'Expected deployed main'
git fetch origin main
[[ "$(git rev-parse refs/remotes/origin/main)" == "$target" ]] || die 'Target not approved on origin/main'
old="$(git rev-parse HEAD)"
git merge-base --is-ancestor "$old" "$target" || die 'Not a fast-forward'
# The running backend must already match the target; never hot-update Python or runtime code.
git diff --quiet "$old" "$target" -- . \
    ':(exclude)ASJR_OrderFlow_v2/web/**' \
    ':(exclude)ASJR_OrderFlow_v2/RELEASE_VERSION' \
    ':(exclude)ASJR_OrderFlow_v2/docs/**' \
    ':(exclude)ASJR_OrderFlow_v2/browser_smoke.py' \
    ':(exclude)ASJR_OrderFlow_v2/test_*.js' \
    ':(exclude)ASJR_OrderFlow_v2/release_ui.sh' \
    ':(exclude).github/workflows/asjr_orderflow_v2_validate.yml' \
    ':(exclude)ASJR_OrderFlow_v1/docs/**' \
    ':(exclude)ASJR_SharedData/SESSION_HANDOVER.md' || die 'Non-UI changes require normal backend release'
git diff --cached --quiet -- || die 'Staged changes present; preserve them'
dirty="$(git status --porcelain --untracked-files=all -- ASJR_OrderFlow_v1 ASJR_OrderFlow_v2 ASJR_SharedData .github)"
[[ -z "$dirty" ]] || die 'Application source not clean; preserve local changes'
marker=/root/trading/ASJR_OrderFlow_runtime/live/enable_mckv2_paper_execution
[[ ! -e "$marker" && ! -L "$marker" ]] || die 'UI-only test requires V2 paper execution disabled'
git merge --ff-only --no-overwrite-ignore "$target"
echo "UI UPDATED | V$(cat ASJR_OrderFlow_v2/RELEASE_VERSION) | $target"
echo 'Ctrl+F5 in V2 browser. Backend process and V1 importer unchanged.'
echo 'Backend /api/v2/version reports startup identity until next normal backend restart.'
