import unittest
from payload import build_packet, source_health


class PayloadTests(unittest.TestCase):
    def setUp(self):
        self.state = dict(symbol='MES', contract='MESZ6', status='RECEIVING',
                          bars=[dict(time=i*60, footprint=[dict(cents=10000,buy=2,sell=1,unknown=0)]) for i in range(400)],
                          last_ts=123, reference_levels={'pdh':110}, profile=[{'price':100}],
                          tick_coverage_by_day=[{'day':'2026-12-07','recovered_minutes':20}],
                          error='IBKR 10189 account DU123456', watch_error='private detail')
        self.tape = dict(symbol='MES', contract='MESZ6', trades=[], quote=None)

    def test_full_history_and_reference_fields(self):
        p, size = build_packet(self.state, self.tape, 'MES', 5)
        self.assertEqual(p['bars'], self.state['bars'])
        self.assertEqual(len(p['bars']), 400)
        self.assertEqual(p['reference_levels'], self.state['reference_levels'])
        self.assertEqual(p['tick_coverage_by_day'], self.state['tick_coverage_by_day'])
        self.assertEqual(p['profile'], self.state['profile'])
        self.assertEqual(p['last_ts'], 123)
        self.assertGreater(size, 0)
        self.state['bars'][0]['footprint'][0]['buy'] = 99
        self.assertEqual(p['bars'][0]['footprint'][0]['buy'], 2)

    def test_bounded_history_window_preserves_profile_and_metadata(self):
        self.state["bars"]=[dict(time=i*60,footprint=[]) for i in range(1200)]
        self.state["vwap_points"]=[dict(time=i*60,vwap=100) for i in range(1200)]
        p,size=build_packet(self.state,self.tape,'MES',1,history_limit=500)
        self.assertEqual((p["history_shown"],p["history_total"]),(500,1200))
        self.assertEqual(p["bars"][0]["time"],700*60)
        self.assertEqual(len(p["vwap_points"]),500)
        self.assertEqual(p["profile"],self.state["profile"])
        self.assertFalse(p["history_byte_limited"])
        q,_=build_packet(self.state,self.tape,'MES',1,max_bytes=size//2,history_limit=500)
        self.assertTrue(q["history_byte_limited"])
        self.assertLess(q["history_shown"],500)
        with self.assertRaises(ValueError):build_packet(self.state,self.tape,'MES',1,history_limit=501)
    def test_weekly_metadata_and_long_frames(self):
        self.state["weekly_levels"]={"2026-12-07":{"current":{"levels":{"high":110}}}}
        self.state["period_provenance"]="partial"
        for m in (1440,10080):
            p,_=build_packet(self.state,self.tape,"MES",m)
            self.assertEqual(p["timeframe"],m)
            self.assertEqual(p["weekly_levels"],self.state["weekly_levels"])
            self.assertEqual(p["period_provenance"],"partial")
    def test_sanitized_errors(self):
        p, _ = build_packet(self.state, self.tape, 'MES', 5)
        self.assertEqual(p['source_error_code'], '10189')
        self.assertTrue(p['source_error'])
        self.assertTrue(p['watch_error'])
        self.assertNotIn('DU123456', str(p))
        self.assertNotIn('private detail', str(p))

    def test_invalid_identity_and_timeframe(self):
        for s, t, m in [(self.state,dict(self.tape,contract='MESH7'),5),
                        (self.state,dict(self.tape,symbol='MNQ'),5),
                        (self.state,self.tape,2)]:
            with self.assertRaises(ValueError):
                build_packet(s,t,'MES',m)

    def test_size_and_invalid_data_fail_without_truncation(self):
        with self.assertRaises(ValueError):
            build_packet(self.state,self.tape,'MES',5,max_bytes=100)
        with self.assertRaises(ValueError):
            build_packet(dict(self.state,bars=[{'close':float('nan')}]),self.tape,'MES',5)

    def test_source_health(self):
        self.assertEqual(source_health('RECEIVING',True,None),'READY')
        self.assertEqual(source_health('ERROR',True,None),'DEGRADED')
        self.assertEqual(source_health('WAITING / STALE',True,None),'DEGRADED')
        self.assertEqual(source_health('DEMO',True,None),'DEMO')
        self.assertEqual(source_health(None,False,None),'IDLE')
        self.assertEqual(source_health('RECEIVING',True,'Timeout'),'DEGRADED')


if __name__ == '__main__':
    unittest.main()
