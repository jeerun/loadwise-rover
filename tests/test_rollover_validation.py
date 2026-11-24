"""Offline regression checks for the exported four-wheel stress campaign."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "sim"))
from validate_rollover_case import observations, verify


class TestRolloverValidation(unittest.TestCase):
    def test_settling_excluded_and_last_pose_counts(self):
        spec = {"sim_duration_s": 0.06, "drive_start_s": 0.04}
        data = (b"time_s,roll_deg,pitch_deg,max_wheel_gap_m\n"
                b"0.02,79,0,0.13\n0.04,0,-59.999,0.004\n0.06,1,-60,0.02\n")
        metrics = observations(data, spec)
        self.assertEqual(metrics["first_crossing_sim_s"], 0.06)
        self.assertEqual(metrics["peak_wheel_gap_m"], 0.02)
        self.assertEqual(metrics["peak_abs_roll_or_pitch_deg"], 60.)

    def test_rejects_duplicate_timestamp_and_nonfinite_pose(self):
        spec = {"sim_duration_s": 0.04, "drive_start_s": 0.}
        header = b"time_s,roll_deg,pitch_deg,max_wheel_gap_m\n0.02,0,0,0.0\n"
        for last in (b"0.02,0,0,0\n", b"0.04,nan,0,0\n"):
            with self.subTest(last=last), self.assertRaises(ValueError):
                observations(header + last, spec)

    def test_published_outcomes_recompute_from_all_archived_poses(self):
        verify(ROOT / "results/rollover_validation")

    def test_missing_trial_is_an_incomplete_experiment(self):
        source = ROOT / "results/rollover_validation"
        with tempfile.TemporaryDirectory() as folder:
            destination = Path(folder)
            (destination / "plan.json").write_bytes((source / "plan.json").read_bytes())
            summary = json.loads((source / "summary.json").read_text(encoding="utf-8"))
            summary["records"].pop()
            (destination / "summary.json").write_text(json.dumps(summary), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Incomplete experiment matrix"):
                verify(destination)


if __name__ == "__main__":
    unittest.main()
