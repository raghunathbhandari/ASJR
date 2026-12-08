import unittest
from live_validate import compare, apply, resource_summary, frames_arg, overall_parity, baseline, candidate
from unittest.mock import patch
import argparse
import asyncio
import json
import sys
from types import SimpleNamespace
import time

def state(**kwargs):
    return dict(symbol='MES',contract='MESZ6',day='session',timeframe=5,bars=[dict(time=1,close=100),dict(time=2,close=101)],reference_levels={'pdh':105},**kwargs)

class LiveValidationTests(unittest.TestCase):
    def test_stable(self):
        self.assertEqual(compare(state(),state(),state(),3)['status'],'PASS')
    def test_changed_live_bar_ignored(self):
        a,b,c=state(),state(),state()
        b['bars'][1]['close']=102
        self.assertEqual(compare(a,b,c,2)['status'],'PASS')
    def test_missing_closed_bar(self):
        b=state();b['bars'].pop(0)
        self.assertEqual(compare(state(),b,state(),3)['status'],'FAIL')
    def test_correction_is_inconclusive_for_changed_bar(self):
        a,b,c=state(),state(),state()
        c['bars'][0]['close']=99
        self.assertEqual(compare(a,b,c,2)['status'],'INCONCLUSIVE')
    def test_reference_mismatch(self):
        b=state();b['reference_levels']={'pdh':106}
        self.assertEqual(compare(state(),b,state(),3)['mismatched_sections'],['reference_levels'])
    def test_verified_opening_range_addition_does_not_hide_legacy_mismatch(self):
        b=state(opening_range_minutes=15,opening_range_status='15m RTH official OHLCV')
        b['reference_levels']={'pdh':105,'orh':104,'orl':99}
        self.assertEqual(compare(state(),b,state(),3)['status'],'PASS')
        b['reference_levels']['pdh']=106
        self.assertEqual(compare(state(),b,state(),3)['status'],'FAIL')
    def test_identity(self):
        b=state();b['contract']='MESH7'
        self.assertEqual(compare(state(),b,state(),3)['status'],'INCONCLUSIVE')
    def test_patch(self):
        a=apply(None,dict(type='snapshot',revision=1,data=state()))
        b=apply(a,dict(type='patch',revision=2,base_revision=1,set={'age':2},remove=[],bars={'start':1,'tail':[{'time':2,'close':102}]}))
        self.assertEqual(b[1]['bars'][-1]['close'],102)
        self.assertEqual(a[1]['bars'][-1]['close'],101)
    def test_bad_patch(self):
        a=apply(None,dict(type='snapshot',revision=1,data=state()))
        with self.assertRaises(ValueError):
            apply(a,dict(type='patch',revision=3,base_revision=1,set={},remove=[]))
        with self.assertRaises(ValueError):
            apply(a,dict(type='patch',revision=2,base_revision=1,set={'symbol':'MNQ'},remove=[]))
    def test_process_change(self):
        a=dict(start=1,ticks=1,rss_mib=1,ram_percent=1,swap_used_mib=0,monotonic=1)
        b=dict(a,start=2,monotonic=2)
        with self.assertRaises(ValueError):resource_summary([a,b])

    def test_frames_validation(self):
        self.assertEqual(frames_arg('5,15,60'),(5,15,60))
        for v in ('5,5','2','5,15,60,240','a',''):
            with self.assertRaises(argparse.ArgumentTypeError):frames_arg(v)
    def test_overall_requires_every_frame(self):
        self.assertEqual(overall_parity({'5':{'status':'PASS'},'15':{'status':'PASS'}}),'PASS')
        self.assertEqual(overall_parity({'5':{'status':'PASS'},'15':{'status':'INCONCLUSIVE'}}),'INCONCLUSIVE')
        self.assertEqual(overall_parity({'5':{'status':'FAIL'},'15':{'status':'PASS'}}),'FAIL')
        self.assertEqual(overall_parity({}),'INCONCLUSIVE')

    def test_baseline_uses_all_frames(self):
        calls=[]
        def get(path):
            calls.append(path)
            return state(status='RECEIVING',age=0,last_ts=time.time()),100
        p=dict(start=1,ticks=1,rss_mib=1,ram_percent=10,swap_used_mib=0)
        def proc(pid):return dict(p,monotonic=time.monotonic())
        with patch('live_validate.get',get),patch('live_validate.proc',proc):
            out=baseline(1,(5,15,60),.001)
        self.assertEqual(len(calls),3)
        self.assertEqual(out['payload_bytes'],300)
        self.assertEqual(set(out['frames']),{'5','15','60'})

    def test_candidate_multiplex_fixture(self):
        now=time.time()
        def frame(m,stamp):
            s=state(status='RECEIVING',age=0,last_ts=stamp)
            s['timeframe']=m
            return s
        def get(path):
            if 'capability' in path:return {'enabled':False},100
            return frame(int(path.split('=')[-1]),now),100
        messages=[]
        for revision in (1,2):
            for m in (5,15,60):
                messages.append(dict(type='snapshot',timeframe=m,revision=revision,data=frame(m,now+revision/10)))
        class Socket:
            async def __aenter__(self):return self
            async def __aexit__(self,*a):pass
            async def recv(self):
                if messages:return json.dumps(messages.pop(0))
                await asyncio.sleep(1)
        fake=SimpleNamespace(connect=lambda *a,**kw:Socket())
        def proc(pid):return dict(start=1,ticks=1,rss_mib=1,ram_percent=10,swap_used_mib=0,monotonic=time.monotonic())
        with patch.dict(sys.modules,{'websockets':fake}),patch('live_validate.get',get),patch('live_validate.proc',proc):
            out=asyncio.run(candidate(1,(5,15,60),.1))
        self.assertEqual(out['parity']['status'],'PASS')
        self.assertEqual(out['messages'],6)
        self.assertTrue(all(r['advancing_trade_timestamps']==1 for r in out['frames'].values()))

if __name__=='__main__':unittest.main()
