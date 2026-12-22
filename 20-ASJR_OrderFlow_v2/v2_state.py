"""P1a: bounded, read-only publication primitives; no broker or runtime hooks."""
from collections import OrderedDict
from dataclasses import dataclass
import json
from uuid import uuid4


@dataclass(frozen=True)
class StateKey:
    contract: str  # qualified conId / exact storage identity, not just ticker
    session: str
    minutes: int

    def __post_init__(self):
        if not self.contract or not self.session or self.minutes not in (1, 5, 15, 60, 240):
            raise ValueError("Invalid market state key")


class MarketState:
    """Single-owner event-loop cache. Source revisions must include late recovery.

    Full snapshots are retained as JSON bytes; patches replace changed sections.
    Only the most recent patch is retained; older consumers must resync.
    A new epoch on eviction prevents applying patches to the wrong snapshot.
    """
    def __init__(self, max_keys=16, max_bytes=16 * 1024 * 1024):
        if max_keys < 1 or max_bytes < 1:
            raise ValueError("Invalid cache limits")
        self.max_keys, self.max_bytes = max_keys, max_bytes
        self._entries = OrderedDict()
        self._bytes = 0
        self._counts = dict(published=0, unchanged=0, stale=0, evicted=0, rejected=0)

    @staticmethod
    def _encode(value):
        return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")

    def publish(self, key, revision, sections):
        if type(revision) is not int or revision < 0 or not isinstance(sections, dict):
            raise ValueError("Invalid source revision or sections")
        old = self._entries.get(key)
        if old and revision <= old[0]:
            self._counts["stale"] += 1
            return False
        try:
            body = self._encode(sections)
            if old and body == old[3]:
                self._entries[key] = (revision, *old[1:])
                self._entries.move_to_end(key)
                self._counts["unchanged"] += 1
                return False
            epoch, seq = (old[1], old[2] + 1) if old else (uuid4().hex, 1)
            patch = None
            if old:
                before, after = json.loads(old[3]), json.loads(body)
                patch = self._encode({"set": {k: v for k, v in after.items() if k not in before or self._encode(before[k]) != self._encode(v)},
                                      "remove": sorted(before.keys() - after.keys())})
            if len(body) > self.max_bytes:
                raise ValueError("Market state exceeds cache budget")
            if patch and len(body) + len(patch) > self.max_bytes:
                patch = None  # snapshot still fits; force resync
            size = len(body) + (len(patch) if patch else 0)
        except (ValueError, TypeError, OverflowError):
            self._counts["rejected"] += 1
            raise
        if old:
            self._bytes -= old[5]
            del self._entries[key]
        while self._entries and (len(self._entries) >= self.max_keys or self._bytes + size > self.max_bytes):
            _, evicted = self._entries.popitem(last=False)
            self._bytes -= evicted[5]
            self._counts["evicted"] += 1
        self._entries[key] = (revision, epoch, seq, body, patch, size)
        self._bytes += size
        self._counts["published"] += 1
        return True

    def message(self, key, epoch=None, sequence=None):
        item = self._entries.get(key)
        if item is None:
            return None
        revision, current_epoch, seq, body, patch, _ = item
        self._entries.move_to_end(key)
        envelope = dict(version=1, contract=key.contract, session=key.session,
                        minutes=key.minutes, epoch=current_epoch, sequence=seq,
                        source_revision=revision)
        if epoch == current_epoch and sequence == seq:
            return dict(envelope, type="heartbeat")
        if epoch == current_epoch and sequence == seq - 1 and patch is not None:
            return dict(envelope, type="patch", base_sequence=seq-1, **json.loads(patch))
        return dict(envelope, type="snapshot", sections=json.loads(body))

    def health(self):
        return dict(self._counts, keys=len(self._entries), payload_bytes=self._bytes,
                    max_keys=self.max_keys, max_bytes=self.max_bytes)
