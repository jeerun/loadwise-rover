"""Negative controls for the recorded wheel loads and the responsive lens."""
from copy import deepcopy
import unittest

from scripts.check_reach_wheels import FOLDER, check, contact_readings, read, reference


class ForceChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.series = contact_readings()
        cls.ledger = reference(cls.series)
        cls.visit = read(FOLDER / "narrow/check.json")
        cls.retry = read(FOLDER / "retry/check.json")

    def verify(self, record, name="narrow"):
        check(record, name, self.ledger, self.visit["manifest"], self.visit["asset"])

    def test_absent_is_not_zero(self):
        sample = self.series[0]["newtons"][289-75]
        self.assertEqual(sample, [None, 944.1119264927227, None, None])
        self.assertTrue(any(v == 0 for r in self.series[0]["newtons"] for v in r))
        false_zero = deepcopy(self.series)
        false_zero[0]["newtons"][289-75][2] = 0
        with self.assertRaisesRegex(ValueError, "camera and graph"):
            reference(false_zero)

    def test_different_clocks_and_sides(self):
        with self.assertRaisesRegex(ValueError, "case or source"):
            reference(self.series[::-1])
        for change in ("clock", "axle"):
            bad = deepcopy(self.series)
            if change == "clock":
                bad[1]["first"] += 1
            else:
                bad[0]["newtons"][289-75].reverse()
            with self.subTest(change=change), self.assertRaises(ValueError):
                reference(bad)

    def test_tamper_outside_camera_window(self):
        bad = deepcopy(self.series)
        bad[0]["newtons"][0][0] = 1325
        with self.assertRaisesRegex(ValueError, "reading changed"):
            check(self.visit, "narrow", reference(bad), self.visit["manifest"], self.visit["asset"])

    def test_view_and_restoration(self):
        self.verify(self.visit)
        self.verify(self.retry, "retry")
        for field, val in {"runs": self.ledger["runs"][::-1], "monitor": "missing",
                           "width": 390, "controls": ["[data-jump]"], "assets": [],
                           "manifest": "0" * 64, "missing": [0, 0]}.items():
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.verify({**self.visit, field: val})
        with self.assertRaisesRegex(ValueError, "request or retry"):
            self.verify({**self.retry, "assets": self.retry["assets"][:1]}, "retry")


if __name__ == "__main__":
    unittest.main()
