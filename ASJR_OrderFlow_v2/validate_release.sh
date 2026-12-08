#!/usr/bin/env bash
# Offline release gate. Run in an isolated development checkout, not production.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
P="${PYTHON:-python3}"
cd "$ROOT"
bash -n release_preview.sh
python - <<'PY'
from pathlib import Path
import re
version=Path('RELEASE_VERSION').read_text().strip()
assert re.fullmatch(r'[0-9]+\.[0-9]+\.[0-9]+',version)
html=Path('web/index.html').read_text()
assert f'>V{version}</a>' in html
assert all(v==version for v in re.findall(r'/mckv2-assets/[^"?]+\?v=([^"\s]+)',html))
PY
"$P" -m unittest discover -s . -p 'test_*.py' -v
for f in test_*.js; do node "$f"; done
for f in web/*.js; do node --check "$f"; done
(
 cd "$ROOT/../ASJR_OrderFlow_v1"
 "$P" -m unittest discover -s . -p 'test_*.py' -v
 "$P" -m unittest discover -s tests -v
 for f in tests/test_*.js; do node "$f"; done
)
"$P" browser_smoke.py
"$P" benchmark_fixture.py
(cd "$ROOT/.." && "$P" -m ASJR_SharedData.validate_candidate)
echo 'OFFLINE GATE PASSED; real-feed, resource and paper-pilot gates still mandatory.'
