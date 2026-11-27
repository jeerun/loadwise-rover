"""Focused failure checks for chart joins, wheel coverage and the QNX command witness."""
import csv
from math import radians
import unittest

from gazebo_bridge.check_shipping_pick import read
from operator_ui.shipping_turn_evidence import (
    BASE, encode, encode_forces, encode_motion, heading_bins, paired_repeat, source_events,
)


class ShippingTurnEvidenceTests(unittest.TestCase):
    def test_no_force_implied_for_missing_wheel(self):
        partial = {"fl": 0., "fr": 300., "rr": 200.}
        four = {**partial, "rl": 100.}
        reactions = [(0.125, partial), (0.15, four)]
        # The sensor recorded an actual zero at FL. A missing RL is a different observation.
        self.assertEqual(encode_forces(reactions)[0], [.125, 0., 300., None, 200.])
        trace = [{"time_s": t, "yaw_delta_rad": radians(deg), "approved_curvature_inv_m": .66,
                  "approved_speed_mps": .65} for t, deg in [(0, 0.), (1, 50.)]]
        bins = heading_bins(trace, reactions)
        self.assertEqual(bins[1], {"lo_deg": 5, "hi_deg": 10, "count": 1,
                                   "mean_inside_n": 100., "mean_outside_n": 500.})
        self.assertEqual(bins[0]["count"], 0)
        self.assertIsNone(bins[0]["mean_inside_n"])
        trace[0]["approved_speed_mps"] = 0.
        self.assertEqual(sum(b["count"] for b in heading_bins(trace, reactions)), 0)

    def test_reject_shifted_pose_and_inconsistent_angle(self):
        trace = [{"seq": 1, "time_s": .02, "yaw_delta_rad": 0., "roll_rad": 0., "pitch_rad": 0.}]
        pose = {"seq": 1, "t": .04, "yaw": 0., "roll": 0., "pitch": 0.}
        trial = {"samples": 1, "control_s": .02}
        with self.assertRaisesRegex(ValueError, "simulation time"):
            encode_motion(trace, [pose], trial)
        pose.update(t=.02, roll=.1)
        with self.assertRaisesRegex(ValueError, "quaternion"):
            encode_motion(trace, [pose], trial)

    def test_native_grant_is_tied_to_the_actual_response(self):
        folder = BASE / "native-high"
        trial = read(folder / "trial.json")
        audit = next(r for r in read(BASE / "report.json")["runs"] if r["run_id"] == trial["run_id"])
        with (folder / "trace.csv").open(newline="", encoding="utf-8") as stream:
            trace = list(csv.DictReader(stream))
        grant = source_events(folder, trial, trace, audit)["first_grant"]
        self.assertEqual((grant["seq"], grant["trace_csv_line"], grant["time_s"]), (686, 687, 13.72))
        self.assertEqual(grant["command"].split()[4], "ADMIT")
        trace[grant["seq"]-1]["approved_speed_mps"] = "0"
        with self.assertRaisesRegex(ValueError, "Native approval"):
            source_events(folder, trial, trace, audit)

    def test_nonfinite_json_is_rejected(self):
        with self.assertRaises(ValueError):
            encode({"wheel_n": float("nan")})

    def test_replication_requires_distinct_visit_to_the_same_world(self):
        baseline = read(BASE / "report.json")["runs"][0]
        trial = read(BASE / "direct-low/trial.json")
        ids = {baseline["run_id"]}
        with self.assertRaisesRegex(ValueError, "reuses"):
            paired_repeat("direct-low", baseline, baseline, trial, ids)
        changed = dict(baseline, run_id="new-acquisition", world_sha256="other")
        with self.assertRaisesRegex(ValueError, "world or timestep"):
            paired_repeat("direct-low", baseline, changed, trial, ids)
        changed.update(world_sha256=baseline["world_sha256"], outcome=dict(baseline["outcome"], stopped=False))
        comparison = paired_repeat("direct-low", baseline, changed, trial, ids)
        self.assertFalse(comparison["outcomes_agree"])
        self.assertFalse(comparison["outcome"]["stopped"])


if __name__ == "__main__":
    unittest.main()
