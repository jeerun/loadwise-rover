"""Offline checks for the two public hosts at the recorded wheel release."""
import unittest

from scripts import check_reach_floor, check_reach_wheels
from scripts.check_reach_balance_release import ONLINE, PAGES, PROOF, SITE, check_desk, check_running, read, sha


VISITS = PROOF / "published"
RELEASE = "pages-2026-12-14-wheel-reactions"
REVISION = "b0e79acb1d260db6cc90ccab4e8f700da4d40227"
MANIFEST = "b86c7a3a0f930299a730722748ec29a3d8b2ce773e006c8db0502b21369142d3"
VIEWS = {"footprint": ("desktop", "phone", "narrow"), "axles": ("desktop", "phone", "short")}


class HostedLift(unittest.TestCase):
    def test_release(self):
        release, = (r for r in read(ONLINE / "release.json")["releases"] if r["id"] == RELEASE)
        self.assertEqual(release["repository_revision"], REVISION)
        self.assertEqual(release["manifest_sha256"], MANIFEST)
        for url, receipt in [(PAGES, ONLINE / release["verification"]), (SITE, VISITS / "domain.json")]:
            note = read(receipt)
            with self.subTest(url=url):
                self.assertEqual(note["url"], url)
                self.assertEqual(note["status"], "PASS")
                self.assertEqual(note["files"], 403)
                self.assertEqual(note["mismatches"], [])
                self.assertEqual(note["served_manifest_sha256"], MANIFEST)
                self.assertEqual(note["staged_manifest_sha256"], MANIFEST)

    def test_readings(self):
        # Both local checks rebuild the expected display from the original recordings.
        check_reach_floor.verify()
        check_reach_wheels.verify()
        for area, layouts in VIEWS.items():
            requests = "requests" if area == "footprint" else "assets"
            for layout in layouts:
                reference = read(PROOF / area / layout / "check.json")
                reference.pop("images")
                self.assertEqual(reference["manifest"], MANIFEST)
                for host, url in [("domain", SITE), ("pages", PAGES)]:
                    with self.subTest(layout=layout, area=area, host=host):
                        note = read(VISITS / host / f"{area}-{layout}.json")
                        note.pop("images")
                        wanted = dict(reference, root=url)
                        wanted["url"] = reference["url"].replace(reference["root"], url, 1)
                        wanted[requests] = [p.replace(reference["root"], url, 1) for p in reference[requests]]
                        self.assertEqual(note, wanted)

    def test_same_carton(self):
        ticket, _ = check_desk(VISITS / "desktop", MANIFEST, "chromium", (1440, 900),
                               ["lift", "handoff", "carrier"])
        touch, _ = check_desk(VISITS / "phone", MANIFEST, "webkit", (390, 844), ["release"])
        for field in ("events", "withdrawal", "route_id", "contents", "unit_id", "owner", "deck_edge_margin_m"):
            self.assertEqual(ticket[field], touch[field])
        for host in (SITE, PAGES):
            with self.subTest(host=host):
                self.assertGreater(check_running(VISITS, MANIFEST, host=host), 0)

    def test_frames(self):
        # A rendered JPEG can differ even when the packet, pose and DOM readings match.
        # Keep every distinct public image, reusing exact content only.
        local = {sha(p) for area in VIEWS for p in (PROOF / area).rglob("*.jpg")}
        needed = []
        for host in ("domain", "pages"):
            for area, layouts in VIEWS.items():
                for layout in layouts:
                    captures = read(VISITS / host / f"{area}-{layout}.json")["images"]
                    reference = read(PROOF / area / layout / "check.json")["images"]
                    self.assertEqual(set(captures), set(reference))
                    if area == "footprint":
                        self.assertEqual(captures, reference)
                    needed.extend(captures.values())
        self.assertEqual(len(needed), 66)
        self.assertEqual(len(set(needed)), 34)
        self.assertCountEqual([sha(p) for p in (VISITS / "views").glob("*.jpg")], set(needed) - local)


if __name__ == "__main__":
    unittest.main()
