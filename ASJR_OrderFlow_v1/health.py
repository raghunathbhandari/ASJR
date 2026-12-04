"""Only non-price operational status for Discord; raw data stays on VPS."""
import json
import urllib.request
try:
    with urllib.request.urlopen("http://127.0.0.1:8765/api/state", timeout=3) as r:
        d=json.load(r)
    print("ORDERFLOW | connection=%s | status=%s | demo=%s" %
          (d.get("connection"),d.get("status"),d.get("demo")))
    print("ORDERFLOW | has_trade=%s" % bool(d.get("trades")))
except (OSError, ValueError):
    print("ORDERFLOW | WEB API UNAVAILABLE")
