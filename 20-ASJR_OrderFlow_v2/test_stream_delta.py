import unittest
from stream_delta import delta, select_message, encode


def packet(revision, **changes):
    data = dict(symbol='MES', contract='MESZ6', day='2026-12-08', timeframe=5,
                bars=[dict(time=i*300, close=100, footprint=[dict(cents=10000,buy=2,sell=1,unknown=0)]) for i in range(310)],
                age=1, profile=[dict(price=100,volume=930)])
    data.update(changes)
    return dict(type='snapshot', revision=revision, data=data)


class Tests(unittest.TestCase):
    def test_latest_bar(self):
        a,b=packet(1),packet(2)
        b['data']['bars'][-1]['close']=101
        p=delta(a,b)
        self.assertEqual(p['bars']['start'],309)
        self.assertEqual(p['bars']['tail'],b['data']['bars'][-1:])
        self.assertLess(len(encode(p)),len(encode(b))/10)
        self.assertIs(select_message(b,p,1),p)

    def test_historical_correction(self):
        a,b=packet(1),packet(2)
        b['data']['bars'][100]['footprint'][0]['buy']=99
        p=delta(a,b)
        self.assertEqual(p['bars']['start'],100)
        self.assertEqual(a['data']['bars'][:100]+p['bars']['tail'],b['data']['bars'])

    def test_append_and_truncate(self):
        a,b=packet(1),packet(2)
        b['data']['bars'].append(dict(time=310*300,close=101))
        self.assertEqual(delta(a,b)['bars']['start'],310)
        b['data']['bars']=b['data']['bars'][:300]
        self.assertEqual(delta(a,b)['bars'],dict(start=300,tail=[]))

    def test_identity_and_resync(self):
        a,b=packet(1),packet(2)
        p=delta(a,b)
        self.assertIs(select_message(b,p,None),b)
        self.assertIs(select_message(b,p,0),b)
        self.assertEqual(select_message(b,p,2)['type'],'heartbeat')
        for change in (dict(contract='MESH7'),dict(symbol='MNQ'),dict(day='2026-12-09'),dict(timeframe=15)):
            self.assertIsNone(delta(a,packet(2,**change)))

    def test_metadata_and_removal(self):
        a,b=packet(1),packet(2,age=2)
        del b['data']['profile']
        p=delta(a,b)
        self.assertEqual(p['set'],{'age':2})
        self.assertEqual(p['remove'],['profile'])
        self.assertNotIn('bars',p)

    def test_large_change_uses_snapshot(self):
        a,b=packet(1),packet(2)
        b['data']['bars']=[dict(time=1,close=1)]
        # Either representation is valid; never send a larger patch.
        p=delta(a,b)
        if p is not None:self.assertLess(len(encode(p)),len(encode(b)))

if __name__=='__main__':unittest.main()
