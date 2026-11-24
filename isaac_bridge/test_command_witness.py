"""Source attribution and sample selection at the matched camera boundary."""
import unittest

from isaac_bridge.command_witness import for_frame


class FrameDecision(unittest.TestCase):
    def test_both_policies_at_the_observed_rollover(self):
        adaptive = for_frame("adaptive", 2.64)
        nominal = for_frame("nominal", 2.64)
        self.assertNotEqual(adaptive["run_id"], nominal["run_id"])
        for row in (adaptive, nominal):
            self.assertEqual((row["sequence"], row["source_seq"], row["source_tick"]), (164, 131, 132))
            self.assertEqual(row["requested_speed_mps"], 3.15)
            self.assertEqual(row["authority"], "QNX")
        self.assertEqual(adaptive["reason"], "TURN")
        self.assertAlmostEqual(adaptive["applied_target_mps"], 0.99049275)
        self.assertEqual(nominal["approved_speed_mps"], 3.15)
        self.assertLess(nominal["observed_speed_mps"], nominal["approved_speed_mps"])

    def test_no_future_decision_at_host_to_guest_handover(self):
        fallback = for_frame("adaptive", .039999)
        self.assertEqual((fallback["authority"], fallback["sequence"], fallback["source_seq"]), ("HOST", 0, 0))
        self.assertEqual(fallback["approved_speed_mps"], 0.0)
        native = for_frame("adaptive", .04)
        self.assertEqual((native["authority"], native["reason"], native["approved_speed_mps"]), ("QNX", "REARM", 0.0))
        self.assertGreater(native["sequence"], 0)

    def test_refuses_nontemporal_and_out_of_recording_frames(self):
        for time in (float("nan"), float("inf"), -.01, 2.641):
            with self.subTest(time=time), self.assertRaises(ValueError):
                for_frame("nominal", time)
        with self.assertRaises(ValueError):
            for_frame("conservative", 1.0)
