"""Simple single-step market patches; full snapshot on identity change or missed revision."""
import json


def identity(data):
    return tuple(data.get(k) for k in ('symbol', 'contract', 'day', 'timeframe'))


def encode(value):
    return json.dumps(value, separators=(',', ':'), allow_nan=False).encode()


def delta(previous, current):
    if not previous or identity(previous['data']) != identity(current['data']):
        return None
    old, new = previous['data'], current['data']
    before, after = old['bars'], new['bars']
    start = 0
    for a, b in zip(before, after):
        if a != b:
            break
        start += 1
    patch = dict(type='patch', revision=current['revision'], base_revision=previous['revision'],
                 set={k: v for k, v in new.items() if k != 'bars' and (k not in old or v != old[k])},
                 remove=sorted(old.keys()-new.keys()))
    if start != len(before) or start != len(after):
        patch['bars'] = dict(start=start, tail=after[start:])
    if len(encode(patch)) >= len(encode(current)):
        return None
    return patch


def select_message(current, patch, last):
    if last == current['revision']:
        return dict(type='heartbeat', revision=last)
    if patch and last == patch['base_revision']:
        return patch
    return current
