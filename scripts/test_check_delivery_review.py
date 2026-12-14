"""Adversarial receipt edits should invalidate the offline delivery review."""
import unittest
from hashlib import sha256

from operator_ui.export_delivery_review import export
from scripts.check_delivery_review import (STUDY, deployment, inputs, movie, photographs, player,
                                           read, visit)


class DeliveryReviewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.job, cls.route = inputs()
        cls.page = sha256(export()).hexdigest()
        cls.media = [read(name)["sha256"] for name in ("1080.json", "4k.json")]

    def test_order_and_gate(self):
        case = read("desktop.json")
        parameters = [self.job, case, deployment(STUDY), ["chromium", 1440, 900]]
        visit(*parameters)
        case["first_gate_time"] -= .01
        with self.assertRaisesRegex(ValueError, "release"):
            visit(*parameters)

    def test_wrong_shutter(self):
        report = read("film.json")
        photographs(self.job, self.route, report, "film")
        for i in (457, 995, 1238, 2106):
            report = read("film.json")
            report["frames"][i][1] -= .133
            with self.assertRaisesRegex(ValueError, "shared frame|exposure"):
                photographs(self.job, self.route, report, "film")

    def test_corrupt_lens(self):
        report = read("gallery.json")
        photographs(self.job, self.route, report, "gallery")
        report["cameras"]["hero2_receive"] = report["cameras"]["hero2_team"]
        with self.assertRaisesRegex(ValueError, "lens"):
            photographs(self.job, self.route, report, "gallery")

    def test_narration_or_movie_swap(self):
        report = read("1080.json")
        ordered = read("film.json")["ordered_sha256"]
        movie(report, 0, ordered)
        with self.assertRaisesRegex(ValueError, "streams"):
            movie(report, 1, ordered)
        report["inputs"]["narration"] = report["inputs"]["clock"]
        with self.assertRaisesRegex(ValueError, "narration"):
            movie(report, 0, ordered)

    def test_wrong_frame_or_ballast(self):
        for k, v in [("stamp", "0.00 s"), ("marker", [1, 2]), ("ballast", False), ("total", "F-RT total 99 kg")]:
            report = read("review.json")
            report["balance"]["cases"][0][k] = v
            with self.assertRaisesRegex(ValueError, "side view"):
                player(report, self.job, self.page, self.media, True)

    def test_wrong_owner_weight_position_permission(self):
        report = read("review.json")
        player(report, self.job, self.page, self.media, True)
        report["fit"]["states"][2]["edge"] = "in"
        with self.assertRaisesRegex(ValueError, "fit reading"):
            player(report, self.job, self.page, self.media, True)
        for name, key, value in [
            ("pickup", "owner", "On PT1"),
            ("on-board", "weight", "16 kg"),
            ("gate", "phase", "pause"),
            ("moving", "pt", "translate(47.75 -3.33)rotate(0)"),
            ("arrived", "paused", False),
        ]:
            case = read("review.json")
            step = next(s for s in case["observations"] if s["label"] == name)
            step[key] = value
            with self.assertRaises(ValueError):
                player(case, self.job, self.page, self.media, True)


if __name__ == "__main__":
    unittest.main()
