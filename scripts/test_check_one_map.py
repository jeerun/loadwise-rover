"""Guard the film-to-factory handoff using copies of the archived JSON in memory."""
from unittest import TestCase
from unittest.mock import patch

from scripts import check_one_map as film


class FilmChecks(TestCase):
    def test_saved_handoff(self):
        film.check_prints()
        film.check_dispatch()
        film.check_camera_release()

    def test_public_shift(self):
        film.check_shift_results()

    def test_changed_shift_rejected(self):
        folder = film.RESULTS / "web-sweep/shift-results"
        tests = [
            ("production", lambda d: d.update(files=395), "deployment"),
            ("chromium", lambda d: d["commands"].reverse(), "recorded bytes"),
            ("webkit", lambda d: d.update(log="0" * 64), "download"),
            ("firefox", lambda d: d["delayed"].update(elapsed="5.0 s"), "idle time"),
            ("shift", lambda d: d["orders"][2]["qnx"]["evidence"].update(guest_decision_ns=1), "Route evidence"),
            ("shift", lambda d: d["orders"][4]["manifest"].update(mass_kg=30), "cargo"),
            ("running", lambda d: d["totals"].__setitem__(3, "63.2 s"), "elapsed time"),
            ("running", lambda d: d["duringHold"].update(second_m=0), "camera and map"),
        ]
        read = film.read
        for name, change, reason in tests:
            path = folder / (name + ".json")
            data = read(path)
            change(data)
            with self.subTest(name=name, expected=reason), patch.object(
                film, "read", side_effect=lambda p: data if p == path else read(p)
            ), self.assertRaisesRegex(ValueError, reason):
                film.check_shift_results()

    def test_wrong_movie_rejected(self):
        with self.assertRaisesRegex(ValueError, "Wrong upload"):
            film.check_prints(film.REVIEW / "LoadWise-One-Map.srt")

    def test_mismatched_mobile_records(self):
        root = film.REVIEW / "mobile"
        tests = [
            ("scan-through.json", lambda d: d.update(qr_url="https://example.invalid/"), "QR scan"),
            ("scan-through.json", lambda d: d.update(frame=0, film_seconds=0), "QR scan"),
            ("scan-through.json", lambda d: d["responses"][0].update(sha256="0" * 64), "Unexpected response"),
            ("domain-session.json", lambda d: d["orders"].reverse(), "published shift"),
            ("domain-session.json", lambda d: d["summary"][0].update(placed_at=None), "published shift"),
            ("domain-session.json", lambda d: d["match"].update(frames=587), "published shift"),
            ("domain-chrome.json", lambda d: d["views"][0]["targets"].pop(), "Camera or dispatch"),
            ("webkit.json", lambda d: d["views"][0]["views"][0].update(time=0), "Camera or dispatch"),
            ("turn-chromium.json", lambda d: d["views"][0]["rotation"]["held"].update(time=15), "Stop timing"),
            ("turn-webkit.json", lambda d: d["views"][0]["rotation"]["later"].update(peer=[0, 0]), "Truck motion"),
            ("firefox.json", lambda d: d["views"].pop(), "camera report"),
            ("chromium.json", lambda d: d["views"][0]["pictures"]["320x640-floor"].update(light=0), "painted view"),
        ]
        read = film.read
        for name, change, reason in tests:
            path = root / name
            data = read(path)
            change(data)
            with self.subTest(name=name, expected=reason), patch.object(
                film, "read", side_effect=lambda p: data if p == path else read(p)
            ), self.assertRaisesRegex(ValueError, reason):
                film.check_camera_release()
