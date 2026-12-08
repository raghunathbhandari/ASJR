"""Exact parity of optional V2 live aggregation against V1 full computation."""
import random
import unittest
from engine import Flow, FlowSnapshotCache

START=1700000040

class IncrementalFlowTests(unittest.TestCase):
    def setUp(self):
        self.f=Flow(25,20,day_fn=lambda ts:str(ts//86400))
        self.c=FlowSnapshotCache()
        for i in range(90):
            for j in range(4):
                self.f.add(START+i*60+j,100+(i%10)*.25+j*.25,j+1,('buy','sell','unknown')[j%3])

    def check(self,minutes):
        expected=self.f.full_snapshot(minutes)
        with self.c.activate(self.f):
            got=self.f.snapshot(minutes)
        self.assertEqual(got,expected)
        return got

    def test_all_timeframes(self):
        for m in (1,5,15,60,240):
            self.check(m)
        self.assertLessEqual(self.c.metrics()['frames'],3)

    def test_tail_and_late_trade(self):
        self.check(5)
        before=self.c.metrics()
        self.f.add(START+89*60+5,102,7,'buy')
        self.check(5)
        self.assertEqual(self.c.rebuilt_buckets-before['rebuilt_buckets'],1)
        self.assertGreater(self.c.reused_buckets,before['reused_buckets'])
        before=self.c.rebuilt_buckets
        self.f.add(START+2,103,3,'sell')
        self.check(5)
        self.assertEqual(self.c.rebuilt_buckets-before,1)

    def test_profile_shared_between_frames(self):
        self.check(5);self.check(15);self.check(60)
        self.assertEqual(self.c.profile_builds,1)
        self.f.add(START+89*60+5,100,2,'unknown')
        for m in (5,15,60):self.check(m)
        self.assertEqual(self.c.profile_builds,2)

    def test_caller_mutation_cannot_poison_cache(self):
        s=self.check(5)
        s['bars'][0]['close']=999
        s['bars'][0]['footprint'][0]['buy']=999
        s['profile'][0]['volume']=999
        s['volumes']['buy']=999
        s['levels']['poc']=999
        self.check(5)

    def test_rollover_and_replacement(self):
        self.check(5)
        self.f.add(START+86400,99,5,'sell')
        self.check(5)
        other=Flow(25,20);other.add(START,100,1,'buy')
        old=self.f;self.f=other
        self.check(5)
        self.assertFalse(hasattr(old,'_v2_observer'))
        self.c.clear()
        self.assertFalse(hasattr(other,'_v2_observer'))
        self.assertEqual(self.c.metrics()['frames'],0)

    def test_memory_bound(self):
        self.c=FlowSnapshotCache(max_cells=1)
        self.check(5)
        self.assertEqual(self.c.metrics()['frames'],0)
        self.assertEqual(self.c.fallbacks,1)

    def test_v1_path_unchanged(self):
        self.check(5)
        count=self.c.rebuilt_buckets
        self.f.add(START+89*60+8,105,1,'buy')
        self.assertEqual(self.f.snapshot(5),self.f.full_snapshot(5))
        self.assertEqual(self.c.rebuilt_buckets,count)
        self.check(5)

    def test_random_late_trades(self):
        rng=random.Random(12)
        for _ in range(40):
            self.f.add(START+rng.randrange(90*60),100+rng.randrange(20)*.25,rng.randrange(1,20)/3, rng.choice(('buy','sell','unknown')))
            for m in (1,5,15):self.check(m)

if __name__=='__main__':unittest.main()
