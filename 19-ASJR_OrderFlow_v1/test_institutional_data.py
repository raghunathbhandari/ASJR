import sqlite3
import time
import unittest
from types import SimpleNamespace
from institutional_data import captured_tape

class InstitutionalDataTests(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(":memory:")
        self.db.execute("CREATE TABLE ticks(id INTEGER PRIMARY KEY,symbol,kind,ts,received,price,size,side,bid,ask,bid_size,ask_size)")
        now=int(time.time())
        self.db.execute("INSERT INTO ticks(symbol,kind,ts,received,price,size,side) VALUES(?,?,?,?,?,?,?)",("FUT:MES:1","trade",now,now,6800,3,"buy"))
        self.db.execute("INSERT INTO ticks(symbol,kind,ts,received,bid,ask,bid_size,ask_size) VALUES(?,?,?,?,?,?,?,?)",("FUT:MES:1","quote",now,now,6799.75,6800,6,7))
        self.c=SimpleNamespace(db=self.db,watchlist=["MES"],storage_key=lambda s:"FUT:MES:1",futures={"MES":True},future_fill=SimpleNamespace(info=lambda s:("FUT:MES:1","MESZ6")),demo=False,state="CONNECTED",active={"MES":True})
    def tearDown(self):self.db.close()
    def test_captured_only(self):
        d=captured_tape(self.c,"MES")
        self.assertEqual(d["contract"],"MESZ6")
        self.assertEqual(d["trades"][0]["size"],3)
        self.assertEqual(d["quote"]["bid_size"],6)
        self.assertTrue(d["quote_fresh"])
        self.assertEqual(d["depth"],"L1 only")
    def test_stale_connection(self):
        self.c.state="DISCONNECTED"
        self.assertFalse(captured_tape(self.c,"MES")["quote_fresh"])
    def test_unknown_symbol(self):
        with self.assertRaises(ValueError):captured_tape(self.c,"OTHER")
