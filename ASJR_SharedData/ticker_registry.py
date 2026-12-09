"""Phase A: isolated multi-ticker registry, no IBKR or database side effects.

Broker qualification and order-state evidence must come from trusted adapters.
A registry entry is NOT an execution authorization. No live collector uses
this store until the reviewed integration/cutover phases.
"""
from dataclasses import dataclass, replace, asdict
from decimal import Decimal, InvalidOperation
from pathlib import Path
from contextlib import contextmanager
import csv
import fcntl
import json
import os
import re
import stat
import tempfile

PRIMARY = ("MES", "COHR", "MNQ")
PRIMARY_FUTURES = frozenset(("MES", "MNQ"))
MAX_ACTIVE_PRIMARY = 2
DEFAULT_SECONDARY_CAPACITY = 5
MAX_SECONDARY_CAPACITY = 20
REGISTRY_FILE = "multi_ticker_registry.json"
LOCK_FILE = "multi_ticker_registry.lock"
MAX_BYTES = 65536

def symbol_key(value):
    if not isinstance(value, str):
        raise ValueError("Ticker must be text")
    value = value.strip().upper()
    if not re.fullmatch(r"[A-Z][A-Z0-9.]{0,9}", value):
        raise ValueError("Invalid US ticker")
    return value

def flag(value):
    if type(value) is not bool:
        raise ValueError("Expected boolean flag")
    return value

@dataclass(frozen=True)
class QualifiedStock:
    """Qualified stock/ETF metadata supplied by the future trusted IB adapter."""
    symbol: str
    con_id: int
    primary_exchange: str
    min_tick: str
    sec_type: str = "STK"
    currency: str = "USD"
    exchange: str = "SMART"

    def __post_init__(self):
        if self.symbol != symbol_key(self.symbol) or self.symbol in PRIMARY:
            raise ValueError("Invalid or reserved secondary ticker")
        if type(self.con_id) is not int or not 0 < self.con_id <= 2**63-1:
            raise ValueError("Qualified conId required")
        if (self.sec_type,self.currency,self.exchange) != ("STK","USD","SMART"):
            raise ValueError("Secondary scope is US stock/ETF only")
        if not isinstance(self.primary_exchange,str) or not re.fullmatch(r"[A-Z0-9.]{1,20}",self.primary_exchange):
            raise ValueError("Qualified primary exchange required")
        if not isinstance(self.min_tick,str) or len(self.min_tick)>24:
            raise ValueError("Invalid minimum tick")
        try:
            tick=Decimal(self.min_tick)
        except InvalidOperation as exc:
            raise ValueError("Invalid minimum tick") from exc
        if not tick.is_finite() or not Decimal("0.00000001") <= tick <= Decimal("1000"):
            raise ValueError("Invalid minimum tick")

@dataclass(frozen=True)
class PrimaryTicker:
    symbol: str
    enabled: bool
    def __post_init__(self):
        if self.symbol not in PRIMARY:
            raise ValueError("Unknown primary ticker")
        flag(self.enabled)

@dataclass(frozen=True)
class SecondaryTicker:
    instrument: QualifiedStock
    enabled: bool = True
    def __post_init__(self):
        if not isinstance(self.instrument,QualifiedStock):
            raise ValueError("Qualified stock metadata required")
        flag(self.enabled)

@dataclass(frozen=True)
class Registry:
    primary: tuple
    secondary: tuple = ()
    secondary_capacity: int = DEFAULT_SECONDARY_CAPACITY
    revision: int = 0

    def __post_init__(self):
        if type(self.revision) is not int or not 0 <= self.revision < 2**63-1:
            raise ValueError("Invalid registry revision")
        if type(self.secondary_capacity) is not int or not 1 <= self.secondary_capacity <= MAX_SECONDARY_CAPACITY:
            raise ValueError("Secondary capacity outside 1–20")
        if type(self.primary) is not tuple or any(not isinstance(p,PrimaryTicker) for p in self.primary):
            raise ValueError("Invalid primary registry")
        if tuple(p.symbol for p in self.primary) != PRIMARY:
            raise ValueError("Primary roster must be MES, COHR, MNQ")
        if sum(p.enabled for p in self.primary)>MAX_ACTIVE_PRIMARY:
            raise ValueError("At most two primary tick streams")
        if type(self.secondary) is not tuple or any(not isinstance(s,SecondaryTicker) for s in self.secondary):
            raise ValueError("Invalid secondary registry")
        if len(self.secondary)>self.secondary_capacity:
            raise ValueError("Secondary ticker capacity reached")
        symbols=[s.instrument.symbol for s in self.secondary]
        ids=[s.instrument.con_id for s in self.secondary]
        if len(set(symbols))!=len(symbols) or len(set(ids))!=len(ids):
            raise ValueError("Duplicate secondary symbol or contract")

    @classmethod
    def defaults(cls):
        """Explicit initialization only; never auto-reset a missing/corrupt store."""
        return cls(tuple(PrimaryTicker(s,s in ("MES","COHR")) for s in PRIMARY))

    def desired_ticks(self):
        return tuple(p.symbol for p in self.primary if p.enabled)

    def desired_candles(self):
        return tuple(s.instrument for s in self.secondary if s.enabled)

    def set_primary(self,symbol,enabled):
        s=symbol_key(symbol);flag(enabled)
        if s not in PRIMARY:
            raise ValueError("Unknown primary ticker")
        return replace(self,primary=tuple(replace(p,enabled=enabled) if p.symbol==s else p for p in self.primary))

    def add_secondary(self,instrument,enabled=True):
        return replace(self,secondary=self.secondary+(SecondaryTicker(instrument,enabled),))

    def set_secondary(self,symbol,enabled):
        s=symbol_key(symbol);flag(enabled)
        if not any(x.instrument.symbol==s for x in self.secondary):
            raise ValueError("Unknown secondary ticker")
        return replace(self,secondary=tuple(replace(x,enabled=enabled) if x.instrument.symbol==s else x for x in self.secondary))

    def remove_secondary(self,symbol,*,verified_clear=False):
        # Internal trusted adapter only. Phase D must serialize this check
        # with order submission and validate broker freshness/positions/orders.
        if verified_clear is not True:
            raise ValueError("Verified flat and no working/unresolved orders required")
        s=symbol_key(symbol)
        if not any(x.instrument.symbol==s for x in self.secondary):
            raise ValueError("Unknown secondary ticker")
        return replace(self,secondary=tuple(x for x in self.secondary if x.instrument.symbol!=s))

    def with_capacity(self,capacity):
        """Operator-reviewed capacity change; no auto-scaling."""
        return replace(self,secondary_capacity=capacity)

    def to_dict(self):
        return dict(schema=1,revision=self.revision,secondary_capacity=self.secondary_capacity,
                    primary=[asdict(p) for p in self.primary],
                    secondary=[asdict(s) for s in self.secondary])

    @classmethod
    def from_dict(cls,d):
        if not isinstance(d,dict) or set(d)!={"schema","revision","secondary_capacity","primary","secondary"} or type(d["schema"]) is not int or d["schema"]!=1:
            raise ValueError("Unsupported registry schema")
        if type(d["primary"]) is not list or type(d["secondary"]) is not list:
            raise ValueError("Invalid registry lists")
        try:
            primary=tuple(PrimaryTicker(**p) for p in d["primary"])
            secondary=[]
            for s in d["secondary"]:
                if not isinstance(s,dict) or set(s)!={"instrument","enabled"}:
                    raise ValueError("Invalid secondary entry")
                if not isinstance(s["instrument"],dict) or set(s["instrument"])!={"symbol","con_id","primary_exchange","min_tick","sec_type","currency","exchange"}:
                    raise ValueError("Invalid instrument fields")
                secondary.append(SecondaryTicker(QualifiedStock(**s["instrument"]),s["enabled"]))
            return cls(primary,tuple(secondary),d["secondary_capacity"],d["revision"])
        except (TypeError,KeyError) as exc:
            raise ValueError("Invalid registry entry") from exc

def migrate_legacy(path):
    """Read-only explicit migration. Unknown/ambiguous legacy rows require review.
    Missing primary rows start disabled; never silently drop configured symbols.
    """
    seen={}
    with Path(path).open(newline="",encoding="utf-8-sig") as f:
        reader=csv.DictReader(f)
        if reader.fieldnames not in (["ticker"],["ticker","enabled"],["ticker","enabled","futures"]):
            raise ValueError("Unsupported legacy watchlist header")
        for row in reader:
            if None in row or any(v is None for v in row.values()):
                raise ValueError("Malformed legacy row")
            s=symbol_key(row["ticker"])
            if s not in PRIMARY or s in seen:
                raise ValueError("Review legacy ticker before migration: "+s)
            e=row.get("enabled","1").strip().lower()
            t=row.get("futures","1" if s in PRIMARY_FUTURES else "0").strip().lower()
            if e not in ("0","1","false","true") or t not in ("0","1","false","true"):
                raise ValueError("Invalid legacy flag")
            if (t in ("1","true")) != (s in PRIMARY_FUTURES):
                raise ValueError("Review legacy instrument type: "+s)
            seen[s]=e in ("1","true")
    if not seen:
        raise ValueError("Empty legacy watchlist")
    return Registry(tuple(PrimaryTicker(s,seen.get(s,False)) for s in PRIMARY))

def _unique_pairs(pairs):
    d={}
    for k,v in pairs:
        if k in d:
            raise ValueError("Duplicate JSON key")
        d[k]=v
    return d

class RegistryStore:
    """Private atomic store with serialized compare-and-swap mutations."""
    def __init__(self,runtime):
        self.root=Path(runtime)
        self.path=self.root/REGISTRY_FILE

    @contextmanager
    def _lock(self):
        fd=os.open(self.root/LOCK_FILE,os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW,0o600)
        try:
            st=os.fstat(fd)
            if not stat.S_ISREG(st.st_mode) or st.st_mode&0o077:
                raise ValueError("Private registry lock required")
            fcntl.flock(fd,fcntl.LOCK_EX)
            yield
        finally:
            os.close(fd)

    def load(self):
        fd=os.open(self.path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
        with os.fdopen(fd,"rb") as f:
            st=os.fstat(f.fileno())
            if not stat.S_ISREG(st.st_mode) or st.st_mode&0o077:
                raise ValueError("Private registry file required")
            raw=f.read(MAX_BYTES+1)
        if len(raw)>MAX_BYTES:
            raise ValueError("Registry exceeds size limit")
        return Registry.from_dict(json.loads(raw,object_pairs_hook=_unique_pairs))

    def _write(self,registry):
        tmp=None
        try:
            with tempfile.NamedTemporaryFile(mode="w",encoding="utf-8",dir=self.root,
                                             prefix=".ticker-registry-",delete=False) as f:
                tmp=Path(f.name)
                json.dump(registry.to_dict(),f,sort_keys=True,separators=(",",":"),allow_nan=False)
                f.write("\n");f.flush();os.fsync(f.fileno())
            os.replace(tmp,self.path);tmp=None
            fd=os.open(self.root,os.O_RDONLY|os.O_DIRECTORY)
            try:os.fsync(fd)
            finally:os.close(fd)
        finally:
            if tmp is not None:tmp.unlink(missing_ok=True)

    def initialize(self,registry):
        if not isinstance(registry,Registry) or registry.revision!=0:
            raise ValueError("New revision-zero registry required")
        with self._lock():
            if os.path.lexists(self.path):
                raise FileExistsError("Registry exists; no overwrite")
            self._write(registry)
        return registry

    def update(self,expected_revision,transform):
        if type(expected_revision) is not int or not callable(transform):
            raise ValueError("Expected revision and mutation required")
        with self._lock():
            current=self.load()
            if current.revision!=expected_revision:
                raise ValueError("Registry changed; reload before retry")
            candidate=transform(current)
            if not isinstance(candidate,Registry) or candidate.revision!=current.revision:
                raise ValueError("Invalid registry mutation")
            if candidate==current:
                return current
            candidate=replace(candidate,revision=current.revision+1)
            self._write(candidate)
            return candidate
