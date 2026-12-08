"""Exact V2 memo parity, including same-length history and recovered corrections."""
import unittest
from engine import Flow, FlowSnapshotCache
from swingprofile import full_swing_profile
from sessionprofiles import current_profile, previous_profile

class ProfileMemoTests(unittest.TestCase):
    def setUp(self):
        self.flow=Flow(25,20)
        self.flow.add(1700000040,100,4,'buy')
        self.cache=FlowSnapshotCache()
        self.rows=[(102,99,12),(101,100,8),(100,100,2)]

    def test_previous_profile_shared_and_detached(self):
        bars=[dict(high=h,low=l,volume=v) for h,l,v in self.rows]
        expected=previous_profile('D-1',bars,.25,'Previous CME session')
        with self.cache.activate(self.flow):
            first=previous_profile('D-1',bars,.25,'Previous CME session')
            second=previous_profile('D-1',bars,.25,'Previous CME session',True)
        self.assertEqual(first,expected)
        self.assertEqual(second['coverage'],'checkpoint complete')
        self.assertEqual(self.cache.memo_hits,1)
        self.assertEqual(self.cache.memo_misses,1)
        first['rows'][0]=999
        with self.cache.activate(self.flow):
            self.assertEqual(previous_profile('D-1',bars,.25,'Previous CME session'),expected)

    def test_same_length_correction(self):
        with self.cache.activate(self.flow):
            first=full_swing_profile(self.rows)
            self.rows[0]=(102,99,120)
            second=full_swing_profile(self.rows)
        self.assertNotEqual(first,second)
        self.assertEqual(second,full_swing_profile(self.rows))
        self.assertEqual(self.cache.memo_misses,2)

    def test_parameter_and_order_changes(self):
        with self.cache.activate(self.flow):
            values=[full_swing_profile(rows,tick=tick) for rows,tick in
                    [(self.rows,.01),(self.rows,.25),(self.rows[::-1],.25)]]
        self.assertEqual(self.cache.memo_misses,3)
        self.assertEqual(values[1],full_swing_profile(self.rows,tick=.25))

    def test_recovered_correction_and_live_precedence(self):
        ts=1700000100
        ready={ts:dict(profile=[dict(price=100.25,buy=2,sell=3,unknown=1)])}
        def calc():return current_profile('D0',self.flow,ready,lambda _:True)
        expected=calc()
        with self.cache.activate(self.flow):
            self.assertEqual(calc(),expected)
            result=calc()
            self.assertEqual(result,expected)
            result['rows'][0]['volume']=999
            self.assertEqual(calc(),expected)
            ready[ts]['profile'][0]['sell']=10
            changed=calc()
        self.assertEqual(changed,calc())
        self.assertNotEqual(changed,expected)
        self.flow.add(ts,100.25,6,'unknown')
        with self.cache.activate(self.flow):
            final=calc()
        self.assertEqual(final,calc())
        self.assertEqual(final['recovered_minutes'],0)
        self.assertEqual(final['live_minutes'],2)

    def test_session_filter_and_empty(self):
        ready={}
        with self.cache.activate(self.flow):
            first=current_profile('D0',self.flow,ready,lambda _:True)
            second=current_profile('D0',self.flow,ready,lambda _:False)
            self.assertIsNone(full_swing_profile([]))
            self.assertIsNone(full_swing_profile([]))
        self.assertEqual(first['live_minutes'],1)
        self.assertEqual(second['live_minutes'],0)
        self.assertEqual(second['rows'],[])
        self.assertEqual(self.cache.memo_hits,1)

    def test_bounded_and_detach(self):
        with self.cache.activate(self.flow):
            for i in range(10):
                full_swing_profile([(101,100,i+1)]*5000)
            self.assertLessEqual(self.cache.memo_weight,24000)
            self.assertLessEqual(len(self.cache.profile_memo),6)
            large=full_swing_profile([(101,100,1)]*12001)
        self.assertEqual(large,full_swing_profile([(101,100,1)]*12001))
        self.assertEqual(self.cache.memo_bypasses,1)
        self.cache.clear()
        self.assertEqual(self.cache.memo_weight,0)
        self.assertFalse(self.cache.profile_memo)

    def test_normal_path_does_not_use_memo(self):
        with self.cache.activate(self.flow):full_swing_profile(self.rows)
        full_swing_profile(self.rows)
        self.assertEqual(self.cache.memo_hits,0)

if __name__=='__main__':unittest.main()
