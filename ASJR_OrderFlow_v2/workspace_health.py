"""Sanitized V2 monitor: no account details, prices, raw errors or broker calls."""
import math


def health_row(hubs, now):
    active = [h for h in hubs if h.get('clients', 0) > 0]
    def row(status, evidence, action=''):
        return dict(name='V2 workspace', status=status, evidence=evidence, action=action)
    if not active:
        return row('SKIP', 'V2 idle; no active viewer')
    for h in active:
        last = h.get('last_success')
        if h.get('sampling_error') or not isinstance(last, (int, float)) or not math.isfinite(last) or now-last>45:
            return row('FAIL', 'V2 active stream sampling failed', 'Inspect V2 health and existing collector; do not restart automatically')
    if any(h.get('status')=='DEGRADED' for h in active):
        return row('WARN', 'V2 upstream feed unavailable', 'Compare V1 stream and IBKR maintenance status')
    if any(h.get('status')=='DEMO' for h in active):
        return row('SKIP', 'V2 demo; no broker data')
    if not all(h.get('status')=='READY' for h in active):
        return row('WARN', 'V2 active stream not verified', 'Inspect V2 health')
    return row('PASS', 'V2 active streams receiving')
