"""Regressions for high-lift gravity, left and right signs, and synchronous readings."""
from copy import deepcopy
import math
import unittest

from operator_ui.reach_balance import native_footprint
from scripts.check_reach_floor import FOLDER, display, expected, read, transformed


class FootprintTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.archive = expected()
        cls.rows = cls.archive["rows"]
        cls.note = read(FOLDER / "desktop/check.json")

    def test_gravity_and_sign(self):
        first = self.rows[0]
        self.assertEqual(first["seq"], 75)
        self.assertAlmostEqual(first["cg"][2], 1.076059, 6)
        self.assertAlmostEqual(first["margins"][0], .2213694, 7)
        self.assertAlmostEqual(sum(first["forces"][2:]), 319.251606, 5)
        self.assertTrue(all(n > 0 for n in first["forces"]))
        grant = self.rows[686-75]
        self.assertAlmostEqual(first["cg"][2] - grant["cg"][2], .5228967, 6)
        self.assertEqual([first["speeds"][1], grant["speeds"][1]], [0., .65])
        asymmetric = self.rows[888-75]
        self.assertEqual([round(n*1000) for n in asymmetric["margins"]], [221, 221, 219, 459])
        self.assertLess(asymmetric["plan"][0][0], 120)

    def test_rotated_mass_offset(self):
        half = math.sqrt(.5)
        pos = transformed((2, 3, 4, 0, 0, half, half), (.5, .2, 0))
        self.assertLess(math.dist(pos, (1.8, 3.5, 4)), 1e-10)
        with self.assertRaisesRegex(ValueError, "quaternion"):
            transformed((0, 0, 0, 0, 0, 0, .1), (0, 0, 1))

    def test_binary_binding(self):
        data = native_footprint()
        self.assertEqual(data["run"], self.archive["run"])
        self.assertEqual((data["first"], data["last"]), (75, 961))
        self.assertEqual(data["kg"], 100)
        self.assertEqual(sum(len(g) for g in data["links"].values()), 13)
        for row, channel in zip(self.rows, data["newtons"], strict=True):
            for sample, force in zip(channel, row["forces"], strict=True):
                if force is None:
                    self.assertIsNone(sample)
                else:
                    self.assertAlmostEqual(sample, force, delta=5.01e-7)
        self.assertEqual(self.rows[888-75]["forces"].count(None), 3)
        self.assertEqual(self.rows[889-75]["forces"].count(0), 3)

    def test_tampering(self):
        digest = self.note["display"]
        self.assertEqual(display(self.rows), digest)
        for field, n, wrong in (("wire", 686, self.rows[685-75]["wire"]),
                                ("forces", 888, [0, 796.3, 0, 0]),
                                ("margins", 888, [.221, .219, .221, .459]),
                                ("cg", 75, [0, 0, 1.0746]),
                                ("seq", 75, 76)):
            with self.subTest(field=field):
                bad = deepcopy(self.rows)
                bad[n-75][field] = wrong
                self.assertNotEqual(display(bad), digest)


if __name__ == "__main__":
    unittest.main()
