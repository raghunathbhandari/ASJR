import logging
import unittest
from activity_events import ActivityEvents

class ActivityEventTest(unittest.TestCase):
    def emit(self,h,name,msg):
        h.handle(logging.LogRecord(name,logging.INFO,"",1,msg,(),None))
    def test_category_and_redaction(self):
        h=ActivityEvents()
        self.emit(h,"orderflow","TICKFILL | FUT:MES:123 | window complete, recovered_minutes=5, day=2026-12-04, start=1796400000")
        self.emit(h,"orderflow","IBKR 162 req=5 private account DU1234")
        self.emit(h,"orderflow","Collector CONNECTED")
        self.emit(h,"orderflow.visual","Paper request open COHR acknowledged")
        self.emit(h,"orderflow","GAPFILL | COHR | secret DU1234")
        self.assertEqual(h.read("backfill")["events"][0]["symbol"],"MES")
        self.assertEqual(len(h.read("backfill")["events"]),1)
        self.assertEqual(len(h.read("ibkr")["events"]),2)
        self.assertNotIn("DU1234",str(h.read("ibkr")))
        self.assertEqual(len(h.read("health")["events"]),1)
        self.assertEqual(h.read("server")["events"],[])
    def test_cursor_and_bound(self):
        h=ActivityEvents()
        for n in range(350):h.add("backfill","MES","TEST",str(n))
        d=h.read("backfill",h.stream,0)
        self.assertTrue(d["truncated"])
        self.assertEqual(len(d["events"]),100)
        nxt=h.read("backfill",h.stream,d["cursor"])
        self.assertEqual(nxt["events"][0]["id"],d["cursor"]+1)
        self.assertEqual(len(h.read("backfill")["events"]),50)
        with self.assertRaises(ValueError):h.read("trade")

    def test_application_separate_from_bot(self):
        h=ActivityEvents()
        h.add("application","SYSTEM","READY","Web application initialized")
        self.emit(h,"orderflow","Collector CONNECTED")
        self.assertEqual(h.read("application")["events"][0]["event"],"READY")
        self.assertEqual(h.read("health")["events"][0]["event"],"CONNECTION")
        self.assertEqual(len(h.read("application")["events"]),1)

    def test_history_diagnostics_allowlist(self):
        h=ActivityEvents()
        self.emit(h,"orderflow","TICKFILL | OVERNIGHT:COHR | BID_ASK request failed: code=162 reason=permission elapsed_ms=15 retry_s=1800")
        self.emit(h,"orderflow","TICKFILL | FUT:MES:123 | TRADES response ticks=1000 elapsed_ms=125")
        self.emit(h,"orderflow","FUTFILL | FUT:MES:123 | candles=390 received=400 elapsed_ms=250")
        self.emit(h,"orderflow.history.private","TICKFILL | COHR | secret DU1234")
        self.emit(h,"orderflow","TICKFILL | COHR | TRADES request failed: code=162 reason=DU1234 elapsed_ms=1 retry_s=300")
        rows=h.read("backfill")["events"]
        self.assertEqual(len(rows),3)
        self.assertIn("code=162",rows[0]["detail"])
        self.assertNotIn("DU1234",str(rows))
