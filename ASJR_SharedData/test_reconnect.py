"""Offline connectivity handling, no IBKR connections or requests."""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from .collector import Collector

class Fake:
    def __init__(self):self.disconnects=0
    def isConnected(self):return True
    def disconnect(self):self.disconnects+=1

class ReconnectTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        root=Path(tmp.name);watch=root/'watch.csv';watch.write_text('ticker\nCOHR\n')
        self.c=Collector(watch,root/'runtime',demo=True)
        self.addCleanup(self.c.close)
        self.c.ib=Fake();self.c.state='CONNECTED'
        self.c.active['COHR']=(SimpleNamespace(conId=1),['BidAsk','Last'])
        self.c.quotes['COHR']=(1,99,100,1)
        self.c.last_trade['COHR']=1
    def event(self,code):self.c.on_error(-1,code,'fixture',None)
    def test_loss_pauses_and_invalidates(self):
        self.event(1100)
        self.assertEqual(self.c.state,'IBKR_ERROR')
        self.assertFalse(self.c.last_trade)
        self.assertIn('COHR',self.c.active)
    def test_maintained_stream_no_resubscription(self):
        self.event(1100);self.event(1102)
        self.assertEqual(self.c.state,'CONNECTED')
        self.assertFalse(self.c.reconnect_required)
        self.assertEqual(self.c.ib.disconnects,0)
        self.assertEqual(len(self.c.active['COHR'][1]),2)
        self.assertFalse(self.c.quotes)
    def test_lost_stream_latches_reconnect(self):
        self.event(1101);self.event(1102)
        self.assertTrue(self.c.reconnect_required)
        self.assertEqual(self.c.state,'RECONNECTING')
        self.assertEqual(self.c.ib.disconnects,0)
    def test_port_change_latched(self):
        self.event(1300);self.event(1102)
        self.assertTrue(self.c.port_blocked)
        self.assertEqual(self.c.state,'PORT CHANGE')
        self.assertTrue(self.c.reconnect_required)
    def test_farm_information_no_failure(self):
        self.event(2107);self.event(2108)
        self.assertEqual(self.c.state,'CONNECTED')
        self.assertIn('COHR',self.c.quotes)
    def test_competing_session(self):
        self.event(10197)
        self.assertTrue(self.c.reconnect_required)
        self.assertEqual(self.c.state,'IBKR_ERROR')
        self.assertFalse(self.c.last_trade)

if __name__=='__main__':unittest.main()
