"""The release record keeps every deployment the online receipts observed, and can fail while the site is stale."""
import copy
import hashlib
import json
from pathlib import Path
import subprocess
import sys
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
        self.stage(json.dumps({"fleet_orders_application_sha256": self.pages["submission/Fleet-Orders.html"],
                               "files": {"index.html": {"sha256": self.pages["index.html"]},
                                         "submission/Factory-Square.html": {"sha256": "a" * 64},
                                         "submission/Fleet-Orders.html": {"sha256": "b" * 64}}}).encode())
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

    def stage(self, manifest):
        """The stage that both gallery receipts observed; each keeps the manifest beside it, as the recorder saves it."""
        self.manifest = manifest
        for receipt, kept in zip(cpr.GALLERY_RECEIPTS, cpr.MANIFEST_COPIES):
            self.write(receipt, {"staged_manifest_sha256": sha(manifest)})
            (self.root / kept).write_bytes(manifest)

    def record(self, *releases):
        return {"schema": cpr.SCHEMA, "releases": list(releases)}

    def pages_release(self, **changes):
        receipt = "results/endurance-review/factory-square/online/releases/pages-1/first-visit/browser.json"
        self.write(receipt, {"source": PAGES})
        release = {**self.old, "id": "pages-1", "url": PAGES, "applications": dict(self.pages),
                   "manifest_sha256": sha(self.manifest),
                   "manifest_observed": {"fleet_orders_application_sha256": self.pages["submission/Fleet-Orders.html"],
                                         "files": {"index.html": self.pages["index.html"],
                                                   "submission/Factory-Square.html": "a" * 64,
                                                   "submission/Fleet-Orders.html": "b" * 64}},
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

    def test_a_release_records_exactly_the_entries_of_the_manifest_it_served(self):
        cpr.validate(self.record(self.old, self.pages_release()))
        entries = self.pages_release()["manifest_observed"]
        scenery, script = "submission/Factory-Square.html", "submission/open-fleet.js"
        changed, dropped, added = (copy.deepcopy(entries) for count in range(3))
        changed["files"][scenery] = "e" * 64
        del dropped["files"][scenery]
        added["files"][script] = "e" * 64
        for name, observed, entry in (("changed", changed, scenery), ("dropped", dropped, scenery), ("added", added, script)):
            with self.subTest(name), self.assertRaisesRegex(SystemExit, "that the release served: " + entry.replace(".", "[.]") + "$"):
                cpr.validate(self.record(self.old, self.pages_release(manifest_observed=observed)))
        # A checkout that has moved to another stage keeps no copy of that manifest: only --history can compare.
        for kept in cpr.MANIFEST_COPIES:
            (self.root / kept).write_bytes(b"{}")
        cpr.validate(self.record(self.old, self.pages_release(manifest_observed=changed)))

    def test_a_release_names_the_pages_verification_that_its_folder_keeps(self):
        release = self.pages_release()
        kept = "releases/pages-1/" + cpr.VERIFICATION
        self.write(self.online.relative_to(self.root) / kept, {
            "schema": "loadwise-pages-verification/1", "url": PAGES, "checked_utc": "2026-12-08T00:00:00+00:00",
            "staged_manifest_sha256": sha(self.manifest), "served_manifest_sha256": sha(self.manifest),
            "files": 3, "mismatches": [], "status": "PASS"})
        with self.assertRaisesRegex(SystemExit, "must name it as its verification"):
            cpr.validate(self.record(self.old, release))
        named = {**release, "verification": kept}
        cpr.validate(self.record(self.old, named))
        # Named, the verification also holds the release to the manifest digest it verified.
        for name, digest in (("no digest", None), ("another digest", "7" * 64)):
            altered = {key: value for key, value in named.items() if key != "manifest_sha256"}
            if digest:
                altered["manifest_sha256"] = digest
            with self.subTest(name), self.assertRaisesRegex(SystemExit, "did not pass for this site and manifest"):
                cpr.validate(self.record(self.old, altered))

    def coverage_release(self):
        """A release with a coverage receipt of a small index: three entries in two groups, two of them with a replay."""
        page = (b'<p id="coverage-count" data-items="3" data-groups="2"></p>'
                b'<section class="coverage-group" id="control" data-group="control" aria-labelledby="heading-control">'
                b'<article class="coverage-item" data-item="lwfc-shift" id="item-lwfc-shift"></article></section>'
                b'<section class="coverage-group" id="handling" data-group="handling" aria-labelledby="heading-handling">'
                b'<article class="coverage-item" data-item="twin-lifts" id="item-twin-lifts"></article>'
                b'<article class="coverage-item" data-item="shipping-forklift" id="item-shipping-forklift"></article></section>')
        (self.root / cpr.COVERAGE_PAGE).write_bytes(page)
        self.pages[cpr.COVERAGE_PAGE] = sha(page)
        receipt = "results/endurance-review/factory-square/online/releases/pages-1/qnx-coverage/browser.json"
        view = {**{fact: True for fact in cpr.COVERAGE_VIEW}, "factory_control": {}, "shipping_forklift": {}}
        data = {"source": PAGES + cpr.COVERAGE_PAGE, "sources": {}, "groups": ["control", "handling"],
                "items": [{"id": "lwfc-shift", "group": "control"}, {"id": "twin-lifts", "group": "handling"},
                          {"id": "shipping-forklift", "group": "handling"}],
                "views": {"desktop": dict(view), "phone": dict(view)}}
        self.write(receipt, data)
        release = self.pages_release(observed_by={receipt: cpr.RECORDERS["qnx-coverage"][1]},
                                     application_sources=dict(cpr.APPLICATION_SOURCES))
        return release, receipt, data

    def history(self, release):
        def at_revision(revision, path, *, optional=False):
            file = self.root / path
            return file.read_bytes() if file.is_file() or not optional else None
        found = subprocess.CompletedProcess([], 0)
        with mock.patch.object(cpr.subprocess, "run", return_value=found), mock.patch.object(cpr, "at_revision", at_revision):
            return cpr.history(release)

    def test_history_compares_the_manifest_entries_and_the_coverage_receipt_with_the_revision(self):
        release, receipt, data = self.coverage_release()
        self.assertEqual(self.history(release), ["6 published files", "4 manifest entries", "0 cited sources",
                                                 "the coverage index of 3 entries"])
        no_replay, no_entry, another_group, extra = (copy.deepcopy(data) for count in range(4))
        del no_replay["views"]["phone"]["shipping_forklift"]
        no_entry["items"] = [item for item in data["items"] if item["id"] != "lwfc-shift"]
        for view in no_entry["views"].values():
            del view["factory_control"]
        another_group["items"][1]["group"] = "control"
        extra["views"]["desktop"]["west_transfer"] = {}
        for name, altered, message in (("a replay left out of one view", no_replay, "do not record exactly the replays"),
                                       ("an entry and its replay left out", no_entry, "groups and entries differ"),
                                       ("an entry in another group", another_group, "groups and entries differ"),
                                       ("a replay that the index does not link", extra, "do not record exactly the replays")):
            self.write(receipt, altered)
            with self.subTest(name), self.assertRaisesRegex(SystemExit, message):
                self.history(release)
        self.write(receipt, data)
        page = (self.root / cpr.COVERAGE_PAGE).read_bytes()
        (self.root / cpr.COVERAGE_PAGE).write_bytes(page.replace(b'data-items="3"', b'data-items="4"'))
        with self.assertRaisesRegex(SystemExit, "own count"):
            self.history({**release, "applications": {**release["applications"],
                                                      cpr.COVERAGE_PAGE: sha((self.root / cpr.COVERAGE_PAGE).read_bytes())}})
        (self.root / cpr.COVERAGE_PAGE).write_bytes(page)
        entries = copy.deepcopy(release["manifest_observed"])
        entries["files"]["submission/Factory-Square.html"] = "e" * 64
        with self.assertRaisesRegex(SystemExit, "that the release served: submission/Factory-Square.html$"):
            self.history({**release, "manifest_observed": entries})
        for kept in cpr.MANIFEST_COPIES:
            (self.root / kept).unlink()
        with self.assertRaisesRegex(SystemExit, "no gallery receipt at 111111111111 keeps the manifest"):
            self.history(release)

    def test_a_record_of_another_shape_fails_with_a_message(self):
        for name, value in (("null", None), ("a list", ["6" * 64]), ("empty", {})):
            release = self.pages_release()
            release["manifest_observed"]["shared_page_application_sha256"] = value
            with self.subTest(name), self.assertRaisesRegex(SystemExit, "as objects of digests"):
                cpr.validate(self.record(self.old, release))
        (self.online / "release.json").write_text(json.dumps(self.record({**self.old, "manifest_observed": None})),
                                                  encoding="utf-8")
        with mock.patch.object(sys, "argv", ["check_public_release"]), mock.patch("builtins.print"), \
             self.assertRaisesRegex(SystemExit, "^FAIL the release record or one of its receipts lacks the recorded structure"):
            cpr.main()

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
                                  "submission/unread.js": {"sha256": "4" * 64},
                                  "submission/factory-environment.min.js": {"sha256": "8" * 64},
                                  "submission/Factory-Control.html": {"sha256": "9" * 64}})
        manifest["forklift_driving_application_sha256"] = "5" * 64
        manifest["shared_page_application_sha256"] = {"submission/Shipping-Forklift.html": "6" * 64,
                                                      "submission/Shipping-F.html": "7" * 64}
        self.stage(json.dumps(manifest).encode())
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
                      "submission/open-fleet.js": "2" * 64, "submission/Shipping-Forklift.html": "3" * 64,
                      "submission/factory-environment.min.js": "8" * 64, "submission/Factory-Control.html": "9" * 64},
            "shared_page_application_sha256": {"submission/Shipping-Forklift.html": "6" * 64}})
        self.assertEqual(set(added["manifest_observed"]["files"]), {*cpr.MANIFEST_FILES, *cpr.LATER_MANIFEST_FILES})
        for key, value in (("forklift_driving_application_sha256", "not a digest"),
                           ("shared_page_application_sha256", {"submission/Shipping-Forklift.html": "6" * 63})):
            # Each case alters its own copy of the record: the other entries stay as recorded.
            altered = copy.deepcopy(record)
            altered["releases"][1]["manifest_observed"][key] = value
            with self.subTest(key), self.assertRaisesRegex(SystemExit, "every digest must be a SHA-256"):
                cpr.validate(altered)
        cpr.validate(record)

    def test_add_release_needs_the_deployed_manifest_beside_a_gallery_receipt(self):
        (self.online / "release.json").write_text(json.dumps(self.record(self.old)), encoding="utf-8")
        folder = self.online / "releases/pages-4"
        dist = self.root / "build/judge-online/dist"
        dist.mkdir(parents=True)
        (dist / "manifest.json").write_bytes(self.manifest)
        self.write(folder.relative_to(self.root) / cpr.VERIFICATION, {
            "schema": "loadwise-pages-verification/1", "url": PAGES, "checked_utc": "2026-12-08T00:00:00+00:00",
            "staged_manifest_sha256": sha(self.manifest), "served_manifest_sha256": sha(self.manifest),
            "files": 3, "mismatches": [], "status": "PASS"})
        self.write(folder.relative_to(self.root) / "first-visit/browser.json", {"source": PAGES})
        for kept in cpr.MANIFEST_COPIES:
            (self.root / kept).write_bytes(b"{}")
        head = subprocess.CompletedProcess([], 0, stdout="4" * 40 + "\n")
        with mock.patch.object(cpr.subprocess, "run", return_value=head), \
             mock.patch.object(cpr, "at_revision", lambda revision, path: (self.root / path).read_bytes()), \
             mock.patch("builtins.print"), self.assertRaisesRegex(SystemExit, "keeps the deployed manifest beside it"):
            cpr.add_release("pages-4", PAGES, dist)
        self.assertEqual(json.loads((self.online / "release.json").read_bytes()), self.record(self.old))


if __name__ == "__main__":
    unittest.main()
