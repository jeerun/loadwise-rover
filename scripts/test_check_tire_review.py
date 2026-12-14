"""Negative tests for the self-contained browser package, without an RTX runtime."""
from copy import deepcopy
import unittest

from scripts.check_tire_review import (CAPTURES, FILE, MEDIA, ROOT, VISITS, encoded, inputs, inspection,
                                        ledger, read, review_motion)


class BrowserLedger(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tape = review_motion()
        cls.inputs = inputs(cls.tape, read(FILE))
        cls.frames = read(CAPTURES)
        cls.package = read(MEDIA)
        cls.visit = read(ROOT/"desktop/check.json")
        ledger(cls.tape, cls.frames)
        encoded(cls.frames, cls.package)
        inspection(cls.inputs, cls.visit, VISITS["desktop"], cls.visit["source"])

    def test_camera_mount(self):
        for field, replacement in (("original", "f"*64), ("timeline", .02), ("inputs", {})):
            with self.subTest(field=field):
                roll = deepcopy(self.frames)
                roll["equipment"][field] = replacement
                with self.assertRaisesRegex(ValueError, "Capture inputs"):
                    ledger(self.tape, roll)

    def test_duplicate_frame(self):
        roll = deepcopy(self.frames)
        pair = roll["groups"][1]["photos"]
        pair[2]["image"] = pair[1]["image"]
        with self.assertRaisesRegex(ValueError, "Repeated exposure"):
            ledger(self.tape, roll)

    def test_wrong_scale(self):
        roll = deepcopy(self.frames)
        roll["groups"][2]["photos"][0]["gauge"][0][1] += 2
        with self.assertRaisesRegex(ValueError, "Calibration target"):
            ledger(self.tape, roll)

    def test_replaced_camera(self):
        for what in ("order", "time", "duplicate", "size", "source"):
            with self.subTest(what=what):
                edit = deepcopy(self.package)
                pictures = edit["frames"][0]["samples"]
                if what == "order":
                    edit["frames"].reverse()
                if what == "time":
                    pictures[0][0] += 1
                if what == "duplicate":
                    pictures[0][2] = pictures[1][2]
                if what == "size":
                    pictures[0][3] -= 1
                if what == "source":
                    pictures[0][1] = pictures[1][1]
                with self.assertRaises(ValueError):
                    encoded(self.frames, edit)

    def test_post_brake_comparison(self):
        for field in ("readings", "curve"):
            visit = deepcopy(self.visit)
            if field == "readings":
                visit["rest"][1][0][5] = "0.0 N"
            else:
                visit["rest"][1][1] = visit["rest"][0][1]
            with self.assertRaisesRegex(ValueError, "post-brake"):
                inspection(self.inputs, visit, VISITS["desktop"], self.visit["source"])

    def test_unmatched_browser_measurements(self):
        for field in ("held", "peak", "zoom", "frames", "source", "mode", "force", "swap", "swing"):
            with self.subTest(field=field):
                visit = deepcopy(self.visit)
                if field in ("held", "peak", "zoom"):
                    visit[field] = visit["frames"][0]
                if field == "frames":
                    visit["frames"][22][2].reverse()
                if field == "swap":
                    visit["frames"][22][4][0].reverse()
                if field == "swing":
                    visit["swing"] = visit["frames"][13]
                if field == "source":
                    visit[field] = "a"*64
                if field == "mode":
                    visit[field] = "layout"
                if field == "force":
                    # No packet at the raised peak. Never replace it with zero.
                    self.assertEqual(visit["frames"][22][3][0], "—")
                    visit["frames"][22][3][0] = "0.0 N"
                with self.assertRaises(ValueError):
                    inspection(self.inputs, visit, VISITS["desktop"], self.visit["source"])


if __name__ == "__main__":
    unittest.main()
