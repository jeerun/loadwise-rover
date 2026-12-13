"""Small failed-proof checks, independent of the optical scene."""
import copy
import csv
import unittest

from gazebo_bridge.check_shipping_loaded_turn import BASE, compressed, read
from operator_ui.export_reach_stop import aligned_window, clock, wire_row
from scripts.check_reach_stop import STOP, check_pair


class Registration(unittest.TestCase):
    def test_rejected_mixed_clocks(self):
        self.assertEqual(clock(18), 900)
        self.assertEqual(clock(5.78), 289)
        for stamp in (5.79, 5.7801):
            with self.assertRaisesRegex(ValueError, "control instant"):
                clock(stamp)
        with self.assertRaisesRegex(ValueError, "turn length"):
            aligned_window({"stop_request_s": 17.72, "first_curve_approval_s": 1.50})

    def test_wire_swap(self):
        d = BASE/"native-high"
        trial = read(d/"trial.json")
        data = compressed(d/"wire.json.gz")
        with (d/"trace.csv").open(encoding="utf8", newline="") as stream:
            row = list(csv.DictReader(stream))[685]
        self.assertIn("ADMIT", wire_row(data[685], trial, row)[1])
        with self.assertRaisesRegex(ValueError, "native reply"):
            wire_row(data[684], trial, row)

    def test_missing_is_not_zero(self):
        cases = read(STOP/"cases.json")
        source = {name: {i["marker_seq"]: {"t": i["marker_s"], "gap": i["marker_gaps_mm"],
                                           "forces": i["marker_forces_n"]}} for name, i in cases["runs"].items()}
        visit = next(row for row in read(STOP/"desktop.json")["checks"]
                     if row["source"][0][0] == "native-high" and row["offset"] == 14 and row["tire"] == 2)
        check_pair(visit, cases, source)
        bad = copy.deepcopy(visit)
        self.assertIsNone(bad["source"][1][4])
        bad["source"][1][4] = 0.
        with self.assertRaisesRegex(ValueError, "force"):
            check_pair(bad, cases, source)
        bad = copy.deepcopy(visit)
        bad["source"][0][1] = bad["source"][1][1]
        with self.assertRaisesRegex(ValueError, "event clocks"):
            check_pair(bad, cases, source)
        bad = copy.deepcopy(visit)
        bad["source"][1][0] = "direct-low"
        with self.assertRaisesRegex(ValueError, "policies"):
            check_pair(bad, cases, source)


if __name__ == "__main__":
    unittest.main()
