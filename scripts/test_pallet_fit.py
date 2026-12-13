"""Geometric sensitivity only. All mutations use copies of the stored samples."""
import math
import unittest

from operator_ui.pallet_fit import fit_report, margins
from operator_ui.export_delivery_review import GATE, OUT, RECEIPT, studio


class RegistrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ticket = studio.read(RECEIPT)
        cls.job = studio.read(OUT/"delivery.json.gz")
        cls.spec = fit_report(cls.job, cls.ticket)

    def test_reference(self):
        self.assertEqual(self.spec["deck"], [1200, 800])
        self.assertEqual(self.spec["edges"], [257.5, 257.5, 5, 5])
        self.assertEqual(self.spec["stack_z"], 495)
        self.assertEqual(self.spec["samples"], 995)
        self.assertEqual(margins(self.spec, 0, 8), [257.5, 257.5, 13, -3])

    def test_worst_corner_includes_outside_runner(self):
        deck = {**self.spec, "boards": self.spec["boards"][:1]}
        # At this angle a test of the deck alone misses a protruding runner.
        self.assertGreater(min(margins(deck, 0, 0, .846)), 0)
        self.assertLess(min(margins(self.spec, 0, 0, .846)), 0)
        self.assertAlmostEqual(min(margins(self.spec, 0, 0, 1)), -.91728879154, places=8)

    def test_sweep_against_extent_formula(self):
        for n in range(-20, 21):
            a = math.radians(n/10)
            for y in range(-12, 13):
                actual = margins(self.spec, 0, y, n/10)
                expected = 400-abs(y)-395*math.cos(a)-342.5*abs(math.sin(a))
                self.assertAlmostEqual(min(actual), expected, places=9)

    def test_nonfinite_or_changed_transfer(self):
        with self.assertRaises(ValueError):
            margins(self.spec, 0, math.nan)
        for key, diff in [(0, .001), (2, .001), (6, .001)]:
            job = studio.read(OUT/"delivery.json.gz")
            job["frames"][GATE]["poses"]["package"][key] += diff
            with self.assertRaises(ValueError):
                fit_report(job, self.ticket)


if __name__ == "__main__":
    unittest.main()
