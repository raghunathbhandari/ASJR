#!/usr/bin/env bash
# Offline release gate. Run in an isolated development checkout, not production.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
P="${PYTHON:-python3}"
cd "$ROOT"
# V1 fixtures import shared PAPER policy modules from the repository root.
export PYTHONPATH="$ROOT/..${PYTHONPATH:+:$PYTHONPATH}"
bash -n release_preview.sh
python - <<'PY'
from pathlib import Path
import re
version=Path('RELEASE_VERSION').read_text().strip()
assert re.fullmatch(r'[0-9]+\.[0-9]+\.[0-9]+',version)
html=Path('web/index.html').read_text()
assert f'>V{version}</a>' in html
assert all(v==version for v in re.findall(r'/mckv2-assets/[^"?]+\?v=([^"&\s]+)',html))
PY
# Independent groups: run every remaining check even if another fails.
# A failure is still a hard release blocker; report every result in one run.
failures=0
run_check() {
    local name="$1"; shift
    echo "GATE START | $name"
    if "$@"; then
        echo "GATE PASS | $name"
    else
        local rc=$?
        echo "GATE FAIL | $name | exit $rc"
        failures=$((failures+1))
    fi
}
run_check "V2 Python" "$P" -m unittest discover -s . -p 'test_*.py' -v
run_check "V2 JavaScript" bash -e -c 'for f in test_*.js; do node "$f"; done; for f in web/*.js; do node --check "$f"; done'
run_check "V1 Python" bash -e -c 'cd "$1"; "$2" -m unittest discover -s . -p "test_*.py" -v; "$2" -m unittest discover -s tests -v' bash "$ROOT/../ASJR_OrderFlow_v1" "$P"
run_check "V1 JavaScript" bash -e -c 'cd "$1"; for f in tests/test_*.js; do node "$f"; done' bash "$ROOT/../ASJR_OrderFlow_v1"
run_check "Chromium desktop/mobile" "$P" browser_smoke.py
run_check "Offline V2 performance" "$P" benchmark_fixture.py
run_check "SharedData regression and offline performance" bash -e -c 'cd "$1"; "$2" -m ASJR_SharedData.validate_candidate' bash "$ROOT/.." "$P"
if (( failures > 0 )); then
    echo "OFFLINE GATE FAILED | $failures group(s); release blocked"
    exit 1
fi
echo 'OFFLINE GATE PASSED; real-feed, resource and paper-pilot gates still mandatory.'
