"""Offline registry tests; no broker, SQLite or running importer."""
import json
import os
from pathlib import Path
import tempfile
import unittest
from .ticker_registry import Registry, RegistryStore, QualifiedStock, migrate_legacy

def stock(symbol="NVDA",con_id=101):
    return QualifiedStock(symbol,con_id,"NASDAQ","0.01")

class RegistryTests(unittest.TestCase):
    def test_defaults_and_primary_limit(self):
        r=Registry.defaults()
        self.assertEqual(r.desired_ticks(),("MES","COHR"))
        with self.assertRaises(ValueError):r.set_primary("MNQ",True)
        r=r.set_primary("COHR",False).set_primary("MNQ",True)
        self.assertEqual(r.desired_ticks(),("MES","MNQ"))
        with self.assertRaises(ValueError):r.set_primary("COHR",1)

    def test_secondary_capacity_and_enable(self):
        r=Registry.defaults()
        for i,s in enumerate(("NVDA","AMD","AAPL","SPY","QQQ"),101):
            r=r.add_secondary(stock(s,i))
        self.assertEqual(len(r.desired_candles()),5)
        r=r.set_secondary("nvda",False)
        self.assertEqual(len(r.desired_candles()),4)
        with self.assertRaises(ValueError):r.add_secondary(stock("TSLA",999))
        r=r.with_capacity(10).add_secondary(stock("TSLA",999))
        self.assertEqual(len(r.secondary),6)
        with self.assertRaises(ValueError):r.with_capacity(5)
        with self.assertRaises(ValueError):r.with_capacity(21)
        self.assertEqual(r.desired_ticks(),("MES","COHR"))

    def test_identity_and_scope(self):
        r=Registry.defaults().add_secondary(stock())
        for s,i in (("NVDA",102),("AMD",101)):
            with self.assertRaises(ValueError):r.add_secondary(stock(s,i))
        for args in (("MES",101,"NASDAQ","0.01"),("NVDA",0,"NASDAQ","0.01"),
                     ("NVDA",101,"","0.01"),("NVDA",101,"NASDAQ","NaN")):
            with self.assertRaises(ValueError):QualifiedStock(*args)
        with self.assertRaises(ValueError):QualifiedStock("NVDA",101,"NASDAQ","0.01",currency="GBP")

    def test_remove_requires_evidence(self):
        r=Registry.defaults().add_secondary(stock())
        with self.assertRaises(ValueError):r.remove_secondary("NVDA")
        self.assertEqual(len(r.remove_secondary("NVDA",verified_clear=True).secondary),0)
        self.assertEqual(len(r.secondary),1)

    def test_roundtrip_and_schema(self):
        r=Registry.defaults().add_secondary(stock(),False)
        self.assertEqual(Registry.from_dict(r.to_dict()),r)
        d=r.to_dict();d["schema"]=2
        with self.assertRaises(ValueError):Registry.from_dict(d)
        d=r.to_dict();d["primary"][0]["enabled"]=1
        with self.assertRaises(ValueError):Registry.from_dict(d)
        d=r.to_dict();del d["secondary"][0]["instrument"]["currency"]
        with self.assertRaises(ValueError):Registry.from_dict(d)

    def test_migration_is_read_only_and_conservative(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"TodayWatchlist.csv"
            source="ticker,enabled,futures\nMES,1,1\nCOHR,0,0\n"
            p.write_text(source)
            self.assertEqual(migrate_legacy(p).desired_ticks(),("MES",))
            self.assertEqual(p.read_text(),source)
            for extra in ("NVDA,1,0\n","MES,0,1\n","MNQ,1,0\n"):
                p.write_text(source+extra)
                with self.assertRaises(ValueError):migrate_legacy(p)
            p.write_text("ticker,enabled,futures\nMES,1,1\nCOHR,1,0\nMNQ,1,1\n")
            with self.assertRaises(ValueError):migrate_legacy(p)

    def test_persistence_and_stale_revision(self):
        with tempfile.TemporaryDirectory() as tmp:
            store=RegistryStore(tmp)
            with self.assertRaises(FileNotFoundError):store.load()
            initial=store.initialize(Registry.defaults())
            self.assertEqual(store.path.stat().st_mode&0o777,0o600)
            with self.assertRaises(FileExistsError):store.initialize(initial)
            updated=store.update(0,lambda r:r.add_secondary(stock()))
            self.assertEqual(updated.revision,1)
            self.assertEqual(RegistryStore(tmp).load(),updated)
            with self.assertRaises(ValueError):store.update(0,lambda r:r.set_primary("MES",False))
            with self.assertRaises(ValueError):store.update(1,lambda r:r.set_primary("MNQ",True))
            self.assertEqual(store.load(),updated)
            self.assertEqual(store.update(1,lambda r:r.set_secondary("NVDA",True)).revision,1)

    def test_corrupt_and_insecure_store_never_reset(self):
        with tempfile.TemporaryDirectory() as tmp:
            store=RegistryStore(tmp);store.initialize(Registry.defaults())
            store.path.write_text('{"schema":1,"schema":1}')
            with self.assertRaises(ValueError):store.load()
            with self.assertRaises(FileExistsError):store.initialize(Registry.defaults())
            self.assertEqual(store.path.read_text(),'{"schema":1,"schema":1}')
            store.path.chmod(0o644)
            with self.assertRaises(ValueError):store.load()
            store.path.unlink();store.path.symlink_to(Path(tmp)/"missing")
            with self.assertRaises(OSError):store.load()
            with self.assertRaises(FileExistsError):store.initialize(Registry.defaults())
