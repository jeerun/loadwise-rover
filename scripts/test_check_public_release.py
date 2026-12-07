"""The release record keeps every deployment the online receipts observed, and can fail while the site is stale."""
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest import mock

from scripts import check_public_release as cpr

OLD = "https://old.example.site"
PAGES = "https://owner.github.io/loadwise-rover/"


def sha(data):
    return hashlib.sha256(data).hexdigest()


class ReleaseRecord(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.online = self.root / "results/endurance-review/factory-square/online"
        self.online.mkdir(parents=True)
        for name, value in (("ROOT", self.root), ("ONLINE", self.online), ("RECORD", self.online / "release.json")):
            patch = mock.patch.object(cpr, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        self.pages = {}
        for page in cpr.PAGES:
            source = self.root / cpr.APPLICATION_SOURCES.get(page, page)
            source.parent.mkdir(parents=True, exist_ok=True)
            raw = ("<p>" + page + "</p>\r\n").encode()
            source.write_bytes(raw)
            self.pages[page] = sha(raw.replace(b"\r\n", b"\n") if page == "index.html" else raw)
        self.manifest = json.dumps({"fleet_orders_application_sha256": self.pages["submission/Fleet-Orders.html"],
                                    "files": {"index.html": {"sha256": self.pages["index.html"]},
                                              "submission/Factory-Square.html": {"sha256": "a" * 64},
                                              "submission/Fleet-Orders.html": {"sha256": "b" * 64}}}).encode()
        for receipt in cpr.GALLERY_RECEIPTS:
            self.write(receipt, {"staged_manifest_sha256": sha(self.manifest)})
        self.write("results/old/first-visit/browser.json", {"source": OLD + "/"})
        self.write("results/old/practice/check.json", {"source": OLD + "/submission/Fleet-Orders.html"})
        self.old = {"id": "old-site", "url": OLD, "repository_revision": "1" * 40,
                    "applications": {page: "c" * 64 for page in cpr.PAGES},
                    "manifest_observed": {"fleet_orders_application_sha256": "c" * 64,
                                          "files": {"index.html": "c" * 64, "submission/Fleet-Orders.html": "d" * 64}},
                    "observed_by": {"results/old/first-visit/browser.json": cpr.RECORDERS["first-visit"][1],
                                    "results/old/practice/check.json": cpr.RECORDERS["practice-visibility"][1]}}

    def write(self, relative, data):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data), encoding="utf-8")
        return path

    def record(self, *releases):
        return {"schema": cpr.SCHEMA, "releases": list(releases)}

    def pages_release(self, **changes):
        receipt = "results/endurance-review/factory-square/online/releases/pages-1/first-visit/browser.json"
        self.write(receipt, {"source": PAGES})
        release = {**self.old, "id": "pages-1", "url": PAGES, "applications": dict(self.pages),
                   "manifest_sha256": sha(self.manifest),
                   "manifest_observed": {"fleet_orders_application_sha256": self.pages["submission/Fleet-Orders.html"],
                                         "files": {"index.html": self.pages["index.html"]}},
                   "observed_by": {receipt: cpr.RECORDERS["first-visit"][1]}}
        release.update(changes)
        return release

    def test_keeps_the_earlier_release_beside_a_project_path_release(self):
        releases = cpr.validate(self.record(self.old, self.pages_release()))
        self.assertEqual([r["id"] for r in releases], ["old-site", "pages-1"])
        self.assertTrue(cpr.contains(releases[1], PAGES + "submission/Fleet-Orders.html"))
        self.assertFalse(cpr.contains(releases[1], "https://owner.github.io/other/"))

    def test_each_receipt_belongs_to_one_release_on_its_own_site(self):
        twice = self.pages_release(observed_by={**self.old["observed_by"], **self.pages_release()["observed_by"]})
        for name, record in (("registered twice", self.record(self.old, twice)),
                             ("plain http", self.record({**self.old, "url": "http://old.example.site"})),
                             ("v1 schema", {**self.record(self.old), "schema": "loadwise-public-release/1"})):
            with self.subTest(name), self.assertRaises(SystemExit):
                cpr.validate(record)
        elsewhere = self.pages_release()
        self.write(next(iter(elsewhere["observed_by"])), {"source": "https://owner.github.io/loadwise-rover-old/"})
        with self.assertRaisesRegex(SystemExit, "another site"):
            cpr.validate(self.record(self.old, elsewhere))

    def test_require_current_names_every_difference(self):
        self.assertEqual(len(cpr.behind(self.old)), len(cpr.PAGES) + 1)
        self.assertEqual(cpr.behind(self.pages_release()), [])
        (self.root / "submission/Fleet-Orders.html").write_bytes(b"<p>a newer desk</p>")
        problems = cpr.behind(self.pages_release())
        self.assertEqual(len(problems), 1)
        self.assertIn("submission/Fleet-Orders.html", problems[0])

    def test_redaction_keeps_the_original_measurements_and_digest(self):
        alias = "https://historical.invalid"
        receipt = self.online / "publication.json"
        name = receipt.relative_to(self.root).as_posix()
        original = json.dumps({"url": OLD, "observed": 12}).encode()
        copy = original.replace(OLD.encode(), alias.encode())
        receipt.write_bytes(copy)
        release = {"url": alias, "publication_record": receipt.name, "origin_redaction": "origin.json", "observed_by": {}}
        hashes = {"original_sha256": sha(original), "copy_sha256": sha(copy)}
        info = {"schema": "loadwise-origin-redaction/1", "source_revision": "a" * 40, "alias": alias,
                "origin_sha256": sha(OLD.encode()), "files": {name: hashes}}
        record = self.online / release["origin_redaction"]
        record.write_text(json.dumps(info), encoding="utf-8")
        with mock.patch.object(cpr, "at_revision", return_value=original):
            cpr.check_redacted_origin(release, compare_originals=True)
            altered = copy.replace(b'"observed": 12', b'"observed": 13')
            receipt.write_bytes(altered)
            with self.assertRaisesRegex(SystemExit, "redacted copy differs"):
                cpr.check_redacted_origin(release)
            hashes["copy_sha256"] = sha(altered)
            record.write_text(json.dumps(info), encoding="utf-8")
            with self.assertRaisesRegex(SystemExit, "origin-only redaction"):
                cpr.check_redacted_origin(release, compare_originals=True)

    def test_add_release_records_the_verified_deployment_and_its_receipts(self):
        (self.online / "release.json").write_text(json.dumps(self.record(self.old)), encoding="utf-8")
        folder = self.online / "releases/pages-2"
        dist = self.root / "build/judge-online/dist"
        dist.mkdir(parents=True)
        (dist / "manifest.json").write_bytes(self.manifest)
        self.write(folder.relative_to(self.root) / cpr.VERIFICATION, {
            "schema": "loadwise-pages-verification/1", "url": PAGES, "checked_utc": "2026-12-01T00:00:00+00:00",
            "staged_manifest_sha256": sha(self.manifest), "served_manifest_sha256": sha(self.manifest),
            "files": 3, "mismatches": [], "status": "PASS"})
        self.write(folder.relative_to(self.root) / "first-visit/browser.json", {"source": PAGES})
        self.write(folder.relative_to(self.root) / "practice-visibility/check.json",
                   {"source": PAGES + "submission/Fleet-Orders.html"})
        head = subprocess.CompletedProcess([], 0, stdout="2" * 40 + "\n")
        with mock.patch.object(cpr.subprocess, "run", return_value=head), \
             mock.patch.object(cpr, "at_revision", lambda revision, path: (self.root / path).read_bytes()), \
             mock.patch("builtins.print"):
            cpr.add_release("pages-2", PAGES, dist)
            with self.assertRaises(SystemExit):
                cpr.add_release("pages-2", PAGES, dist)
        releases = cpr.validate(json.loads((self.online / "release.json").read_bytes()))
        self.assertEqual([r["id"] for r in releases], ["old-site", "pages-2"])
        self.assertEqual(releases[0], self.old)
        added = releases[1]
        self.assertEqual((added["repository_revision"], added["manifest_sha256"]), ("2" * 40, sha(self.manifest)))
        self.assertEqual(set(added["observed_by"].values()),
                         {cpr.RECORDERS["first-visit"][1], cpr.RECORDERS["practice-visibility"][1]})
        self.assertEqual(cpr.behind(added), [])
        # This manifest lists none of the later entries, so the release records the three first ones only.
        self.assertEqual(added["manifest_observed"], {
            "fleet_orders_application_sha256": self.pages["submission/Fleet-Orders.html"],
            "files": {"index.html": self.pages["index.html"], "submission/Factory-Square.html": "a" * 64,
                      "submission/Fleet-Orders.html": "b" * 64}})

    def test_add_release_records_the_later_manifest_entries_that_the_online_checks_read(self):
        manifest = json.loads(self.manifest)
        manifest["files"].update({"submission/forklift-drive.min.js": {"sha256": "1" * 64},
                                  "submission/open-fleet.js": {"sha256": "2" * 64},
                                  "submission/Shipping-Forklift.html": {"sha256": "3" * 64},
                                  "submission/unread.js": {"sha256": "4" * 64}})
        manifest["forklift_driving_application_sha256"] = "5" * 64
        manifest["shared_page_application_sha256"] = {"submission/Shipping-Forklift.html": "6" * 64,
                                                      "submission/Shipping-F.html": "7" * 64}
        self.manifest = json.dumps(manifest).encode()
        for receipt in cpr.GALLERY_RECEIPTS:
            self.write(receipt, {"staged_manifest_sha256": sha(self.manifest)})
        (self.online / "release.json").write_text(json.dumps(self.record(self.old)), encoding="utf-8")
        folder = self.online / "releases/pages-3"
        dist = self.root / "build/judge-online/dist"
        dist.mkdir(parents=True)
        (dist / "manifest.json").write_bytes(self.manifest)
        self.write(folder.relative_to(self.root) / cpr.VERIFICATION, {
            "schema": "loadwise-pages-verification/1", "url": PAGES, "checked_utc": "2026-12-07T00:00:00+00:00",
            "staged_manifest_sha256": sha(self.manifest), "served_manifest_sha256": sha(self.manifest),
            "files": 6, "mismatches": [], "status": "PASS"})
        self.write(folder.relative_to(self.root) / "qnx-coverage/browser.json", {"source": PAGES + "submission/QNX-Coverage.html"})
        head = subprocess.CompletedProcess([], 0, stdout="3" * 40 + "\n")
        with mock.patch.object(cpr.subprocess, "run", return_value=head), \
             mock.patch.object(cpr, "at_revision", lambda revision, path: (self.root / path).read_bytes()), \
             mock.patch("builtins.print"):
            cpr.add_release("pages-3", PAGES, dist)
        record = json.loads((self.online / "release.json").read_bytes())
        added = cpr.validate(record)[1]
        self.assertEqual(added["manifest_observed"], {
            "fleet_orders_application_sha256": self.pages["submission/Fleet-Orders.html"],
            "forklift_driving_application_sha256": "5" * 64,
            "files": {"index.html": self.pages["index.html"], "submission/Factory-Square.html": "a" * 64,
                      "submission/Fleet-Orders.html": "b" * 64, "submission/forklift-drive.min.js": "1" * 64,
                      "submission/open-fleet.js": "2" * 64, "submission/Shipping-Forklift.html": "3" * 64},
            "shared_page_application_sha256": {"submission/Shipping-Forklift.html": "6" * 64}})
        for key, value in (("forklift_driving_application_sha256", "not a digest"),
                           ("shared_page_application_sha256", {"submission/Shipping-Forklift.html": "6" * 63})):
            record["releases"][1]["manifest_observed"][key] = value
            with self.subTest(key), self.assertRaisesRegex(SystemExit, "every digest must be a SHA-256"):
                cpr.validate(record)
            record["releases"][1]["manifest_observed"][key] = added["manifest_observed"][key]


if __name__ == "__main__":
    unittest.main()
