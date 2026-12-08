import unittest
from live_validate import compare, apply, resource_summary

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

if __name__=='__main__':unittest.main()
