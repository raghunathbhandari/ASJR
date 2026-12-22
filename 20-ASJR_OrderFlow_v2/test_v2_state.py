import unittest
from v2_state import MarketState, StateKey


class MarketStateTests(unittest.TestCase):
    def setUp(self):
        self.key = StateKey("FUT:123", "2026-12-08", 5)
        self.state = MarketState()

    def test_snapshot_patch_heartbeat_and_gap(self):
        s, k = self.state, self.key
        self.assertTrue(s.publish(k, 1, {"bars": [1], "quote": 2}))
        first = s.message(k)
        self.assertEqual(first["type"], "snapshot")
        self.assertTrue(s.publish(k, 2, {"bars": [1, 2]}))
        patch = s.message(k, first["epoch"], first["sequence"])
        self.assertEqual(patch["set"], {"bars": [1, 2]})
        self.assertEqual(patch["remove"], ["quote"])
        self.assertEqual(s.message(k, patch["epoch"], patch["sequence"])["type"], "heartbeat")
        s.publish(k, 3, {"bars": [3]})
        self.assertEqual(s.message(k, first["epoch"], 1)["type"], "snapshot")

    def test_stale_and_unchanged(self):
        s, k = self.state, self.key
        s.publish(k, 3, {"a": 1})
        self.assertFalse(s.publish(k, 4, {"a": 1}))
        self.assertFalse(s.publish(k, 2, {"a": 2}))
        self.assertEqual(s.message(k)["sequence"], 1)
        self.assertEqual(s.message(k)["source_revision"], 4)

    def test_immutable(self):
        data = {"bars": [1]}
        self.state.publish(self.key, 1, data)
        data["bars"].append(2)
        self.state.message(self.key)["sections"]["bars"].append(3)
        self.assertEqual(self.state.message(self.key)["sections"], {"bars": [1]})

    def test_eviction_new_epoch_and_missing(self):
        s = MarketState(max_keys=1)
        s.publish(self.key, 1, {"a": 1})
        old = s.message(self.key)
        other = StateKey("FUT:456", "2026-12-08", 5)
        s.publish(other, 1, {"a": 2})
        self.assertIsNone(s.message(self.key))
        s.publish(self.key, 2, {"a": 3})
        new = s.message(self.key, old["epoch"], old["sequence"])
        self.assertEqual(new["type"], "snapshot")
        self.assertNotEqual(old["epoch"], new["epoch"])
        self.assertEqual(s.health()["evicted"], 2)

    def test_invalid_and_oversize_preserve_good_snapshot(self):
        s = MarketState(max_bytes=64)
        s.publish(self.key, 1, {"a": 1})
        for data in ({"a": float("nan")}, {"a": "x" * 100}):
            with self.assertRaises(ValueError):
                s.publish(self.key, 2, data)
        self.assertEqual(s.message(self.key)["sections"], {"a": 1})
        self.assertEqual(s.health()["rejected"], 2)
        self.assertLessEqual(s.health()["payload_bytes"], 64)

    def test_patch_over_budget_falls_back_to_snapshot(self):
        s = MarketState(max_bytes=64)
        s.publish(self.key, 1, {"a": "x" * 35})
        old = s.message(self.key)
        self.assertTrue(s.publish(self.key, 2, {"a": "y" * 35}))
        self.assertEqual(s.message(self.key, old["epoch"], 1)["type"], "snapshot")
        self.assertLessEqual(s.health()["payload_bytes"], 64)

    def test_contract_session_timeframe_isolation(self):
        for i, key in enumerate((self.key, StateKey("FUT:123", "2026-12-09", 5),
                                 StateKey("FUT:123", "2026-12-08", 15))):
            self.state.publish(key, 1, {"i": i})
            self.assertEqual(self.state.message(key)["sections"]["i"], i)
        self.assertEqual(self.state.health()["keys"], 3)


if __name__ == "__main__":
    unittest.main()
