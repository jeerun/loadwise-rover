"""Guard the film-to-factory handoff using copies of the archived JSON in memory."""
from unittest import TestCase
from unittest.mock import patch

from scripts import check_one_map as film


class FilmChecks(TestCase):
    def test_saved_handoff(self):
        film.check_prints()
        film.check_dispatch()
        film.check_camera_release()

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
