import copy
import gzip
import json
import math
import struct
import unittest

from isaac_bridge import reach_tire as t
from scripts.check_reach_tire import check_band, gauge, light_band, verify_item, verify_matrix


class Lens(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads(gzip.decompress((t.FOLDER/"motion.json.gz").read_bytes()))["jobs"]
        cls.points = list(struct.iter_unpack("<ddd", gzip.decompress((t.FOLDER/"vertices.bin.gz").read_bytes())))

    def sample(self, key, seq):
        return self.data["direct-"+key]["frames"][seq-267]

    def test_not_a_static_decoration(self):
        self.assertEqual(len(self.points), 2656)
        raised = self.sample("high", 289)
        lowered = self.sample("low", 289)
        self.assertEqual([raised["time"], lowered["time"]], [5.78, 5.78])
        self.assertNotEqual(raised["links"]["wheel_rl"], lowered["links"]["wheel_rl"])
        self.assertNotEqual(raised["links"]["load"][3:], raised["links"]["parcel"][3:])
        self.assertAlmostEqual(raised["mesh_mm"], 2.333956, places=6)
        self.assertAlmostEqual(raised["gap_mm"], 2.306002, places=6)
        self.assertEqual([i for i, x in enumerate(raised["forces"]) if x is not None], [1])
        self.assertIsNone(lowered["forces"][2])

    def test_tread_facets_can_exceed_small_hub_motion(self):
        frames = self.data["direct-low"]["frames"]
        error = max(abs(r["gap_mm"]-t.calibrated_height(r["links"][t.HUB], self.points)) for r in frames)
        self.assertGreater(error, max(r["gap_mm"] for r in frames))
        self.assertLess(error, .062)
        self.assertAlmostEqual(self.sample("low", 277)["gap_mm"], .031217, places=6)

    def test_axis_never_follows_the_vertical_motion(self):
        for i in range(267, 313):
            r = self.sample("high", i)
            self.assertEqual(r["aim"][2], r["eye"][2])
            self.assertEqual(r["aim"][2], .032)
            self.assertAlmostEqual(math.dist(r["eye"], r["aim"]), .4)
            self.assertAlmostEqual(math.dist(r["aim"][:2], r["links"][t.HUB][:2]), 0)
        r = self.sample("high", 289)
        for name in ("mesh_mm", "eye", "links", "forces", "time", "run"):
            bad = copy.deepcopy(r)
            if name == "forces":
                bad["forces"][2] = 0.
            elif name == "eye":
                bad["eye"][2] += .0001
            elif name == "mesh_mm":
                bad[name] = bad["gap_mm"]
            elif name == "links":
                bad[name]["load"] = r[name]["parcel"]
            else:
                bad[name] = "alien"
            with self.subTest(name=name), self.assertRaises(ValueError):
                verify_item(bad, r, self.points)

    def test_level_gauge_and_mirrored_axis(self):
        mat = [[1, 0, 0, 0], [0, 0, 1, 0], [0, -1, 0, 0], [0, -1, .032, 1]]
        verify_matrix(mat, [0, -1, .032], [0, 0, .032])
        mat[0][0] = -1
        with self.assertRaises(ValueError):
            verify_matrix(mat, [0, -1, .032], [0, 0, .032])

    def test_film_shutters_use_identical_positions_and_distinct_sources(self):
        groups = t.program("film")
        self.assertEqual([g["seq"] for g in groups], [list(t.RANGE)]*4)
        self.assertEqual(groups[0]["eye"], groups[1]["eye"])
        self.assertEqual(groups[0]["aim"], groups[1]["aim"])
        self.assertEqual(groups[2]["aperture"], groups[3]["aperture"])
        self.assertNotEqual(groups[2]["key"], groups[3]["key"])

    def test_backlight_is_independent_of_the_source_pose(self):
        import numpy as np
        image = np.zeros((960, 1536, 3), dtype=np.uint8)
        self.assertEqual(light_band(image), 0)
        image[836:864, 650:886] = 225
        count = light_band(image)
        self.assertEqual(count, 28)
        check_band(count, self.sample("high", 289))
        with self.assertRaisesRegex(ValueError, "Visible gap"):
            check_band(count, self.sample("low", 289))
        with self.assertRaisesRegex(ValueError, "Visible gap"):
            check_band(0, self.sample("high", 289))
        image[842:844, 680:805] = 0
        with self.assertRaisesRegex(ValueError, "Discontinuous"):
            light_band(image)
        image[869] = 225
        with self.assertRaisesRegex(ValueError, "Outside"):
            light_band(image)

    def test_gauge_including_both_edges(self):
        import numpy as np
        target = np.zeros((960, 1536, 3), dtype=np.uint8)
        for i in range(0, 960, 120):
            target[i:i+24, 1444:1460] = 255
        start, end = gauge(target)
        self.assertEqual(start, list(range(840, -1, -120)))
        self.assertEqual(end, [v+24 for v in start])
        # Two individually admissible one-pixel displacements do not excuse
        # a two-pixel pitch error between adjacent marks.
        skew = target.copy()
        skew[119, 1444:1460] = 255
        skew[240, 1444:1460] = 0
        with self.assertRaisesRegex(ValueError, "pitch"):
            gauge(skew)
        for cut in (1, 122, 860):
            broken = target.copy()
            broken[cut] = 0
            with self.assertRaisesRegex(ValueError, "Stripe"):
                gauge(broken)


if __name__ == "__main__":
    unittest.main()
