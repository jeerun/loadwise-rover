"""Exercise the LW1 qualification oracle with real host lease and command-ingestion semantics."""
import unittest

from runtime.integration import expiry_latch_held
from runtime.wire import Actuator


class ExpiryLatchTest(unittest.TestCase):
    def setUp(self):
        self.actuator = Actuator()
        self.generation = 3
        self.feed(1, 1.0, 1.2, "CLEAR")
        self.actuator.speed = 1.2
        self.before = self.sample(1)
        self.actuator.expire(1.11)
        self.delayed = [self.sample(2)]
        self.actuator.speed = 0.0
        self.actuator.expire(1.25)

    def sample(self, sent):
        a = self.actuator
        return dict(authorization=self.generation, host_blocked_through=a.floor, accepted_authorization=a.accepted_generation,
                    observed_mps=a.speed, target_mps=a.target, reason=a.reason, state_seq=a.source_seq, sent_state_seq=sent)

    def feed(self, seq, stamp, target, reason):
        self.actuator.sent[seq] = (stamp, seq, self.generation, 1.2)
        fields = f"LW1 C unit {seq} {seq} {seq} 10 100 {target} {reason} 0".split()
        self.assertEqual(self.actuator.ingest(fields, stamp + .005), "APPLIED")

    def test_fresh_positive_request_blocked_until_rearm(self):
        restored = [self.sample(3)]
        self.feed(3, 1.26, 1.2, "CLEAR")
        restored.append(self.sample(4))
        self.assertEqual(restored[-1]["reason"], "HOST_REARM")
        self.assertEqual(restored[-1]["target_mps"], 0)
        self.assertTrue(expiry_latch_held(self.before, self.delayed, restored))
        self.generation += 1
        self.feed(4, 1.28, 1.2, "CLEAR")
        self.assertEqual(self.actuator.target, 1.2)

    def test_independent_governor_rearm_can_mask_held_host_latch(self):
        restored = [self.sample(3)]
        self.assertFalse(expiry_latch_held(self.before, self.delayed, restored))  # No restored traffic.
        self.feed(3, 1.26, 0, "REARM")
        restored.append(self.sample(4))
        self.assertEqual(restored[-1]["reason"], "REARM")
        self.assertTrue(expiry_latch_held(self.before, self.delayed, restored))
        for key, value in (("host_blocked_through", 2), ("target_mps", 1e-9),
                           ("accepted_authorization", 2), ("state_seq", 2)):
            with self.subTest(key=key):
                changed = [restored[0], dict(restored[1], **{key:value})]
                self.assertFalse(expiry_latch_held(self.before, self.delayed, changed))


if __name__ == "__main__":
    unittest.main()
