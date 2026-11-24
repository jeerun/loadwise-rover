import csv
import gzip
import tempfile
import unittest
from pathlib import Path

from gazebo_bridge.step_pacing import StepPacing


class StepPacingTests(unittest.TestCase):
    def test_work_overrun_and_wake_delay_are_distinct(self):
        pacing = StepPacing(0.002)
        # First wake arrives 1 ms after its deadline even though entry was early.
        # Next entry is itself 3 ms late and starts immediately.
        for row in ((10, 15.0, 15.0), (11, 15.001, 15.003), (12, 15.008, 15.008)):
            pacing.observe(*row)
        report = pacing.summary()
        self.assertEqual(report["entry_after_previous_start_plus_period"], 1)
        self.assertEqual(report["starts_more_than_one_period_apart"], 2)
        self.assertEqual(report["starts_more_than_two_periods_apart"], 1)
        self.assertEqual(report["host_interval_ms"], {"p50": 3, "p95": 5, "p99": 5, "max": 5})
        self.assertAlmostEqual(report["achieved_sim_to_wall"], 0.5)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "intervals.csv.gz"
            pacing.write_intervals(path)
            with gzip.open(path, "rt", newline="") as stream:
                rows = list(csv.reader(stream))
        self.assertEqual(rows[1:], [["11", "3000000", "1000000"], ["12", "5000000", "5000000"]])

    def test_discontinuous_iteration_sequence_does_not_imply_a_complete_simulation_span(self):
        pacing = StepPacing(0.002)
        pacing.observe(1, 2.0, 2.0)
        self.assertIsNone(pacing.summary()["achieved_sim_to_wall"])
        pacing.observe(3, 2.002, 2.002)
        self.assertEqual(pacing.summary()["nonconsecutive_iteration_transitions"], 1)
        self.assertIsNone(pacing.summary()["simulation_span_s"])
