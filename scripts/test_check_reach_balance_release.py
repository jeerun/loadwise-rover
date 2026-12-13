"""Small negative and geometry checks for the read-only reach truck audits."""
import math
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from operator_ui.export_reach_forces import force_sets
from scripts.check_reach_balance_release import (
    PROOF, SITE, SOURCE, deployment, read, verify_lens, verify_track,
)
from scripts.check_reach_projection import at_frame, get, inward, world_point
from scripts.check_reach_reactions import axle


def wheel_loads(rl=100, rr=160):
    return dict(rl=rl, rr=rr, fl=330, fr=310)


class Geometry(unittest.TestCase):
    def test_off_axis_inertial_frame(self):
        half = math.sqrt(.5)
        p = world_point((12, 2, 4, 0, 0, half, half), (.2, -.3, .5))
        for x, y in zip(p, (12.3, 2.2, 4.5)):
            self.assertAlmostEqual(x, y)
        with self.assertRaisesRegex(ValueError, "quaternion"):
            world_point((12, 2, 4, 0, 0, 0, 0), (.2, -.3, .5))

    def test_signed_distance_and_raised_wheel(self):
        # Right-to-left front edge. Past the axle has a negative distance.
        self.assertAlmostEqual(inward((.34, -.22), (.34, .22), (.40, 0)), -.06)
        def fixed(x, y, z):
            return [x, y, z, 0, 0, 0, 1]
        scene = {"rover": [fixed(.34,-.22,.08), fixed(.34,.22,.08),
                           fixed(-.34,.22,.082), fixed(-.34,-.22,.08), fixed(0,0,1)]}
        z, front, side, gap = at_frame(scene, [("rover", 4, 100, (.1,.04,.1))], [0,1,2,3], 100, .08)
        self.assertAlmostEqual(z, 1.1)
        self.assertAlmostEqual(front, .24)
        self.assertAlmostEqual(side, .18)
        self.assertAlmostEqual(gap, .002)

    def test_changed_source(self):
        with TemporaryDirectory() as folder:
            f = Path(folder)/"trace.csv"
            f.write_bytes(b"seq,time_s\n")
            with self.assertRaisesRegex(ValueError, "Different source"):
                get(f, "0"*64)


class TireLoads(unittest.TestCase):
    def test_minimum_of_pairs_not_sum_of_minima(self):
        report = axle([(.02, wheel_loads(40,145)), (.03, wheel_loads(171,20)),
                       (.04, wheel_loads(90,100))], .02, .04, 900)
        self.assertEqual(report["min_rear_n"], 185)
        self.assertEqual(report["min_rear_time_ns"], 20_000_000)
        self.assertNotEqual(report["min_rear_n"], sum(report["min_wheel_n"][w] for w in ("rl", "rr")))

    def test_partial_and_unobserved_instants_stay_missing(self):
        subset = {"fl": 201., "fr": 201.}
        series = [(.02, wheel_loads()), (.023, subset), (.03, wheel_loads()), (.06, wheel_loads())]
        report = axle(series, .02, .06, 900)
        self.assertEqual((report["complete"], report["incomplete"]), (3, 1))
        self.assertEqual((report["occupied_10ms"], report["expected_10ms"]), (3, 5))
        self.assertEqual(report["min_rear_n"], 260)
        self.assertEqual(report["max_gap_ms"], 30)
        timeline, matches = force_sets(series, 1, 3)
        self.assertEqual(matches, [0, None, 3])
        self.assertEqual(timeline[1], [23_000_000, 201., 201., None, None])

    def test_no_time_snapping(self):
        timeline, matches = force_sets([(.019, wheel_loads()), (.020001, wheel_loads()),
                                        (.039999, wheel_loads()), (.040001, wheel_loads())], 1, 2)
        self.assertEqual([p[0] for p in timeline], [20_001_000, 39_999_000])
        self.assertEqual(matches, [None, None])

    def test_invalid_sign_or_number(self):
        for load in [float("inf"), float("nan"), -4.2]:
            with self.subTest(load=load), self.assertRaisesRegex(ValueError, "Invalid vertical"):
                axle([(.05, wheel_loads(rl=load))], .05, .05, 900)

    def test_duplicate_or_empty(self):
        with self.assertRaisesRegex(ValueError, "Repeated"):
            axle([(.02, wheel_loads()), (.02, wheel_loads())], .02, .02, 900)
        with self.assertRaisesRegex(ValueError, "No simultaneous"):
            axle([(.02, {"rl": 10})], .02, .02, 900)


class PublishedVisits(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.manifest = deployment(PROOF)
        cls.analysis = read(PROOF/"analysis.json")
        radius = read(SOURCE.parent/"shipping-pallet-matrix/plan.json")["wheel_radius_m"]
        cls.traces = {k: verify_track(k, m, radius) for k, m in cls.analysis["recordings"].items()}

    def check(self, note):
        return verify_lens(note, self.manifest, "chromium", (1440, 900), SITE, self.analysis, self.traces)

    def test_different_run_pose_or_wire_refused(self):
        note = read(PROOF/"desktop/lens.json")
        self.assertEqual(self.check(note), len(note["poses"]))
        for k, replacement in [("time",1.51), ("run","wrong"), ("packet",note["poses"][6]["packet"]),
                               ("gaps", [1,0,0,0])]:
            with self.subTest(k=k), self.assertRaisesRegex(ValueError, "Wrong replay"):
                changed = read(PROOF/"desktop/lens.json")
                changed["poses"][5][k] = replacement
                self.check(changed)

    def test_early_handoff_refused(self):
        note = read(PROOF/"desktop/lens.json")
        note["events"][0]["owner"] = "PT1"
        with self.assertRaisesRegex(ValueError, "Carton"):
            self.check(note)


if __name__ == "__main__":
    unittest.main()
