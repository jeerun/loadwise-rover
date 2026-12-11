"""The release record keeps every deployment the online receipts observed, and can fail while the site is stale."""
import copy
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from scripts import check_public_release as cpr

OLD = "https://old.example.site"
PAGES = "https://owner.github.io/loadwise-rover/"
RELEASES = "results/endurance-review/factory-square/online/releases/"


def sha(data):
    return hashlib.sha256(data).hexdigest()


class ReleaseRecord(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.online = self.root / "results/endurance-review/factory-square/online"
        self.online.mkdir(parents=True)
        for name, value in (("ROOT", self.root), ("ONLINE", self.online), ("RECORD", self.online / "release.json"),
                            ("RECORDED", ("old-site",))):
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
        # An earlier release on another site. This checkout keeps no copy of the manifest that it served.
        self.old = {"id": "old-site", "url": OLD, "repository_revision": "1" * 40,
                    "verification": self.verification("old-site", OLD, "f" * 64, 3), "manifest_sha256": "f" * 64,
                    "applications": {page: "c" * 64 for page in cpr.PAGES},
                    "manifest_observed": {"fleet_orders_application_sha256": "c" * 64,
                                          "files": {"index.html": "c" * 64, "submission/Fleet-Orders.html": "d" * 64}},
                    "observed_by": self.receipts(RELEASES + "old-site", OLD + "/")}

    def write(self, relative, data):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data), encoding="utf-8")
        return path

    def receipts(self, folder, site):
        """One receipt of each online check in a folder, named as the recorders name them, each of the address that
        its check opens on the site; what a release registers."""
        observed_by = {}
        for name, (file, command) in cpr.RECORDERS.items():
            self.write(f"{folder}/{name}/{file}", {"source": site + cpr.OPENED[name]})
            observed_by[f"{folder}/{name}/{file}"] = command
        return observed_by

    def verification(self, release_id, url, manifest_sha256, files):
        """A passing Pages verification in the release's folder; returns the name by which the release names it."""
        name = f"releases/{release_id}/{cpr.VERIFICATION}"
        self.write(self.online.relative_to(self.root) / name, {
            "schema": "loadwise-pages-verification/1", "url": url, "checked_utc": "2026-12-08T00:00:00+00:00",
            "staged_manifest_sha256": manifest_sha256, "served_manifest_sha256": manifest_sha256,
            "files": files, "mismatches": [], "status": "PASS"})
        return name

    def stage(self, manifest):
        """The stage that both gallery receipts observed; each keeps the manifest beside it, as the recorder saves it."""
        self.manifest = manifest
        for receipt, kept in zip(cpr.GALLERY_RECEIPTS, cpr.MANIFEST_COPIES):
            self.write(receipt, {"staged_manifest_sha256": sha(manifest)})
            (self.root / kept).write_bytes(manifest)

    def record(self, *releases):
        return {"schema": cpr.SCHEMA, "releases": list(releases)}

    def pages_release(self, **changes):
        observed_by = self.receipts(RELEASES + "pages-1", PAGES)
        release = {**self.old, "id": "pages-1", "url": PAGES, "applications": dict(self.pages),
                   "verification": self.verification("pages-1", PAGES, sha(self.manifest),
                                                     len(json.loads(self.manifest)["files"])),
                   "manifest_sha256": sha(self.manifest),
                   "manifest_observed": {"fleet_orders_application_sha256": self.pages["submission/Fleet-Orders.html"],
                                         "files": {"index.html": self.pages["index.html"],
                                                   "submission/Factory-Square.html": "a" * 64,
                                                   "submission/Fleet-Orders.html": "b" * 64}},
                   "observed_by": observed_by}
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

    def test_a_receipt_records_the_address_that_its_check_opens(self):
        release = self.pages_release()
        coverage = RELEASES + "pages-1/qnx-coverage/browser.json"
        page = PAGES + cpr.COVERAGE_PAGE
        for name, receipt in (("another page of the site", {"source": PAGES + "submission/Fleet-Orders.html"}),
                              ("the site itself", {"source": PAGES}),
                              ("the page with a query", {"source": page + "?edition=2"}),
                              ("a second address", {"source": page, "url": PAGES})):
            self.write(coverage, receipt)
            with self.subTest(name), self.assertRaisesRegex(
                    SystemExit, "qnx-coverage/browser.json: recorded at another address than " + re.escape(page)
                                + ", which its check opens on release pages-1$"):
                cpr.validate(self.record(self.old, release))
        self.write(coverage, {"source": page})
        cpr.validate(self.record(self.old, release))

    def test_the_record_lists_exactly_the_releases_that_the_checker_names(self):
        old, pages = self.old, self.pages_release()
        # A release is never removed from the record, and none is put before an earlier one.
        for name, record in (("the first release left out", self.record(pages)), ("another order", self.record(pages, old))):
            with self.subTest(name), self.assertRaisesRegex(
                    SystemExit, "the record begins with the releases old-site, which RECORDED in scripts/check_public_release.py"):
                cpr.validate(record)
        with mock.patch.object(cpr, "RECORDED", ("old-site", "pages-1")):
            cpr.validate(self.record(old, pages))
            with self.assertRaisesRegex(SystemExit, "the record begins with the releases old-site, pages-1, which RECORDED"):
                cpr.validate(self.record(pages, old))
            # The checker may name a release before --add-release appends it.
            cpr.validate(self.record(old), adding="pages-1")
            # Its folder removed with it, the release is still missing.
            for kept in sorted((self.online / "releases/pages-1").rglob("*"), reverse=True):
                kept.rmdir() if kept.is_dir() else kept.unlink()
            (self.online / "releases/pages-1").rmdir()
            with self.assertRaisesRegex(SystemExit, "the record begins with the releases old-site, pages-1, which RECORDED"):
                cpr.validate(self.record(old))
        cpr.validate(self.record(old))
        # --add-release appends a release. The check then fails until the checker names that release too.
        pages = self.pages_release()
        (self.online / "release.json").write_text(json.dumps(self.record(old, pages)), encoding="utf-8")
        with mock.patch.object(sys, "argv", ["check_public_release"]), mock.patch("builtins.print"):
            with self.assertRaisesRegex(SystemExit, "^FAIL RECORDED in scripts/check_public_release.py does not name yet: "
                                                    "pages-1[.] Name every recorded release there"):
                cpr.main()
            with mock.patch.object(cpr, "RECORDED", ("old-site", "pages-1")):
                self.assertEqual(cpr.main(), 0)

    def test_a_release_registers_one_receipt_for_each_online_check(self):
        cpr.validate(self.record(self.old))
        registered = self.old["observed_by"]
        first, second = list(registered)[:2]
        extra = "results/old/extra/browser.json"
        self.write(extra, {"source": OLD + "/"})
        for name, observed_by, problem in (
                ("a receipt left out", {key: value for key, value in registered.items() if key != first},
                 "it does not for first-visit$"),
                ("another check named for a receipt", {**registered, first: "node operator_ui/check_nothing.mjs"},
                 "it does not for first-visit$"),
                ("two receipts of one check", {**registered, first: registered[second]},
                 "it does not for first-visit, usability$"),
                ("a receipt of another check", {**registered, extra: "node operator_ui/check_nothing.mjs"},
                 "it also registers a receipt of another check$")):
            with self.subTest(name), self.assertRaisesRegex(SystemExit, "one receipt for each of the five online checks; " + problem):
                cpr.validate(self.record({**self.old, "observed_by": observed_by}))

    def test_what_a_release_keeps_on_disk_has_its_release_in_the_record(self):
        release = self.pages_release()
        cpr.validate(self.record(self.old, release))
        # A receipt in the release's folder is the one that the release registers for its check: for each check.
        registered = release["observed_by"]
        moved = self.receipts("results/elsewhere", PAGES)
        for kept, other in zip(registered, [*registered][1:] + [*registered][:1]):
            folder, file = kept.split("/")[-2:]
            elsewhere = {f"results/elsewhere/{folder}/{file}" if receipt == kept else receipt: command
                         for receipt, command in registered.items()}
            swapped = {**registered, kept: registered[other], other: registered[kept]}
            # Of two receipts that changed places, the message names the one whose check comes first.
            first = "/".join(min(kept, other, key=[*registered].index).split("/")[-2:])
            for name, observed_by, named in (("registered at another path", elsewhere, f"{folder}/{file}"),
                                             ("registered for another check", swapped, first)):
                with self.subTest(name, receipt=folder), self.assertRaisesRegex(
                        SystemExit, f"its folder keeps {named}; the release must register it for its check$"):
                    cpr.validate(self.record(self.old, {**release, "observed_by": observed_by}))
        # Receipts that the folder no longer keeps are missing: a release registers the five of its folder.
        for kept in registered:
            (self.root / kept).unlink()
        with self.assertRaisesRegex(SystemExit, "release pages-1: a release names releases/pages-1/" + cpr.VERIFICATION
                                    + " as its verification and registers the five receipts of its folder " + RELEASES + "pages-1/$"):
            cpr.validate(self.record(self.old, {**release, "observed_by": moved}))
        release = self.pages_release()
        cpr.validate(self.record(self.old, release))
        # A folder under releases/ has its release.
        with self.assertRaisesRegex(SystemExit, "no release for the folder releases/pages-1; record it with --add-release"):
            cpr.validate(self.record(self.old))
        # --add-release validates the record before it appends the release whose folder already exists.
        cpr.validate(self.record(self.old), adding="pages-1")
        # So has the inventory of the November archive.
        (self.online / cpr.ARCHIVE_REDACTION).write_text("{}", encoding="utf-8")
        with self.assertRaisesRegex(SystemExit, cpr.ARCHIVE_REDACTION + " is kept, and no release of the record names it$"):
            cpr.validate(self.record(self.old, release))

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
        # The release record names the alias as the inventory does; neither is an archived copy.
        (self.online / "release.json").write_text(json.dumps(self.record({"url": alias})), encoding="utf-8")
        with mock.patch.object(cpr, "at_revision", return_value=original):
            cpr.check_redacted_origin(release, compare_originals=True)
            altered = copy.replace(b'"observed": 12', b'"observed": 13')
            receipt.write_bytes(altered)
            with self.assertRaisesRegex(SystemExit, "redacted copy differs"):
                cpr.check_redacted_origin(release)
            # Another archived copy in the checkout, which the inventory does not list.
            receipt.write_bytes(copy)
            # Most archived copies lie outside the factory square. A folder is not a copy, whatever its name.
            (self.root / "results/endurance-review/pallet-rack/online/frames.json").mkdir(parents=True)
            unlisted = self.write("results/endurance-review/pallet-rack/online/browser.json", {"source": alias + "/"})
            with self.assertRaisesRegex(SystemExit, "inventory leaves out results/endurance-review/pallet-rack/online/browser.json$"):
                cpr.check_redacted_origin(release)
            unlisted.unlink()
            cpr.check_redacted_origin(release)
            receipt.write_bytes(altered)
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
        named = self.pages_release()
        kept = "releases/pages-1/" + cpr.VERIFICATION
        self.assertEqual(named["verification"], kept)
        cpr.validate(self.record(self.old, named))
        release = {key: value for key, value in named.items() if key != "verification"}
        with self.assertRaisesRegex(SystemExit, "must name it as its verification"):
            cpr.validate(self.record(self.old, release))
        # Removed from the folder together with its name, and with the manifest digest, it is still missing.
        check = (self.online / kept).read_bytes()
        (self.online / kept).unlink()
        for name, bare in (("the verification", release),
                           ("and the manifest digest", {key: value for key, value in release.items() if key != "manifest_sha256"})):
            with self.subTest(name), self.assertRaisesRegex(
                    SystemExit, "release pages-1: a release names " + kept + " as its verification and registers"):
                cpr.validate(self.record(self.old, bare))
        (self.online / kept).write_bytes(check)
        cpr.validate(self.record(self.old, named))
        # Named, the verification also holds the release to the manifest digest it verified.
        for name, digest in (("no digest", None), ("another digest", "7" * 64)):
            altered = {key: value for key, value in named.items() if key != "manifest_sha256"}
            if digest:
                altered["manifest_sha256"] = digest
            with self.subTest(name), self.assertRaisesRegex(SystemExit, "did not pass for this site and manifest"):
                cpr.validate(self.record(self.old, altered))
        # A passing verification lists no mismatch, and it counts the files of the manifest it verified.
        check = json.loads((self.online / kept).read_bytes())
        for name, altered, message in (
                ("no list of mismatches", {key: value for key, value in check.items() if key != "mismatches"},
                 "did not pass for this site and manifest"),
                ("a mismatch", {**check, "mismatches": [{"path": "index.html", "problem": "HTTP 404"}]},
                 "did not pass for this site and manifest"),
                ("no count of files", {key: value for key, value in check.items() if key != "files"},
                 "counts another number of files than the 3 that the manifest"),
                ("another count of files", {**check, "files": 4},
                 "counts another number of files than the 3 that the manifest")):
            self.write(self.online.relative_to(self.root) / kept, altered)
            with self.subTest(name), self.assertRaisesRegex(SystemExit, message):
                cpr.validate(self.record(self.old, named))
        self.write(self.online.relative_to(self.root) / kept, check)
        cpr.validate(self.record(self.old, named))

    def coverage_release(self):
        """A release with a coverage receipt of a small index: three entries in two groups, two of them with a replay.
        The entries cite three sources, one of them twice; a citation outside an entry is not part of the index."""
        cited = {"results/shift/check.json": b'{"status": "PASS"}\n', "docs/NOTE.md": b"A note.\n",
                 "results/lift/report.json": b"{}\n"}
        for path, content in cited.items():
            (self.root / path).parent.mkdir(parents=True, exist_ok=True)
            (self.root / path).write_bytes(content)
        digests = {path: sha(content) for path, content in cited.items()}

        def cite(*paths):
            return b"".join(b'<code data-source="%s" data-sha256="%s">%s</code>'
                            % (path.encode(), digests[path].encode(), path.encode()) for path in paths)
        page = (b'<p id="coverage-count" data-items="3" data-groups="2"></p>'
                b'<section class="coverage-group" id="control" data-group="control" aria-labelledby="heading-control">'
                b'<article class="coverage-item" data-item="lwfc-shift" id="item-lwfc-shift">'
                + cite("results/shift/check.json", "docs/NOTE.md") + b'</article></section>'
                b'<section class="coverage-group" id="handling" data-group="handling" aria-labelledby="heading-handling">'
                b'<article class="coverage-item" data-item="twin-lifts" id="item-twin-lifts">' + cite("docs/NOTE.md")
                + b'</article><article class="coverage-item" data-item="shipping-forklift" id="item-shipping-forklift">'
                + cite("results/lift/report.json") + b'</article></section>'
                b'<footer><code data-source="docs/OUTSIDE.md" data-sha256="' + b"9" * 64 + b'">no entry</code></footer>')
        (self.root / cpr.COVERAGE_PAGE).write_bytes(page)
        self.pages[cpr.COVERAGE_PAGE] = sha(page)
        receipt = "results/endurance-review/factory-square/online/releases/pages-1/qnx-coverage/browser.json"
        view = {**{fact: True for fact in cpr.COVERAGE_VIEW}, "factory_control": {}, "shipping_forklift": {}}
        data = {"source": PAGES + cpr.COVERAGE_PAGE, "sources": digests, "groups": ["control", "handling"],
                "items": [{"id": "lwfc-shift", "group": "control", "sources": ["results/shift/check.json", "docs/NOTE.md"]},
                          {"id": "twin-lifts", "group": "handling", "sources": ["docs/NOTE.md"]},
                          {"id": "shipping-forklift", "group": "handling", "sources": ["results/lift/report.json"]}],
                "views": {"desktop": dict(view), "phone": dict(view)}}
        release = self.pages_release(application_sources=dict(cpr.APPLICATION_SOURCES))
        self.assertEqual(release["observed_by"][receipt], cpr.RECORDERS["qnx-coverage"][1])
        self.write(receipt, data)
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
        self.assertEqual(self.history(release), ["6 published files", "4 manifest entries", "3 cited sources",
                                                 "the coverage index of 3 entries"])
        # The number of files that the release's Pages verification counted is compared with the manifest as well.
        kept = self.online.relative_to(self.root) / release["verification"]
        check = json.loads((self.root / kept).read_bytes())
        self.write(kept, {**check, "files": 4})
        with self.assertRaisesRegex(SystemExit, "counts another number of files than the 3 that the manifest"):
            self.history(release)
        self.write(kept, check)
        self.assertEqual(len(self.history(release)), 4)
        no_replay, no_entry, another_group, extra, no_citation, no_source = (copy.deepcopy(data) for count in range(6))
        # A source that another entry still cites, and a source that no entry cites any longer with its digest.
        no_citation["items"][0]["sources"].remove("docs/NOTE.md")
        no_source["items"][0]["sources"].remove("results/shift/check.json")
        del no_source["sources"]["results/shift/check.json"]
        del no_replay["views"]["phone"]["shipping_forklift"]
        no_entry["items"] = [item for item in data["items"] if item["id"] != "lwfc-shift"]
        for view in no_entry["views"].values():
            del view["factory_control"]
        another_group["items"][1]["group"] = "control"
        extra["views"]["desktop"]["west_transfer"] = {}
        for name, altered, message in (("a replay left out of one view", no_replay, "do not record exactly the replays"),
                                       ("an entry and its replay left out", no_entry, "groups and entries differ"),
                                       ("an entry in another group", another_group, "groups and entries differ"),
                                       ("a replay that the index does not link", extra, "do not record exactly the replays"),
                                       ("a citation left out of an entry", no_citation, "do not cite exactly the sources"),
                                       ("a source left out with its digest", no_source, "do not cite exactly the sources")):
            self.write(receipt, altered)
            with self.subTest(name), self.assertRaisesRegex(SystemExit, message):
                self.history(release)
        self.write(receipt, data)
        page = (self.root / cpr.COVERAGE_PAGE).read_bytes()
        # The digest a receipt records for a source is the one its page cites; a page cites a source with one digest.
        another_digest = copy.deepcopy(data)
        another_digest["sources"]["docs/NOTE.md"] = "8" * 64
        with self.assertRaisesRegex(SystemExit, "do not cite exactly the sources"):
            cpr.coverage_receipt(receipt, another_digest, page, "here")
        with self.assertRaisesRegex(SystemExit, "cites docs/NOTE.md with two digests"):
            cpr.coverage_index(page.replace(data["sources"]["docs/NOTE.md"].encode(), b"8" * 64, 1))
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
        # So does a receipt that is not JSON, a named record that is missing, and a file that only the comparison
        # with the checkout reads: a gallery receipt, a page.
        release = self.pages_release()
        (self.online / "release.json").write_text(json.dumps(self.record(self.old, release)), encoding="utf-8")
        named = mock.patch.object(cpr, "RECORDED", ("old-site", "pages-1"))
        named.start()
        self.addCleanup(named.stop)
        for name, file in (("not JSON", self.root / next(iter(release["observed_by"]))),
                           ("missing", self.online / release["verification"]),
                           ("gallery receipt not JSON", self.root / cpr.GALLERY_RECEIPTS[0]),
                           ("gallery receipt missing", self.root / cpr.GALLERY_RECEIPTS[1]),
                           ("page missing", self.root / "submission/Fleet-Orders.html")):
            raw = file.read_bytes()
            file.write_bytes(b"<html>") if name.endswith("not JSON") else file.unlink()
            with self.subTest(name), mock.patch.object(sys, "argv", ["check_public_release"]), mock.patch("builtins.print"), \
                 self.assertRaisesRegex(SystemExit, "^FAIL a file that the check reads is missing or is not JSON"):
                cpr.main()
            file.write_bytes(raw)
        with mock.patch.object(sys, "argv", ["check_public_release"]), mock.patch("builtins.print"):
            self.assertEqual(cpr.main(), 0)
        # --add-release for a folder that holds nothing fails the same way and records nothing.
        before = (self.online / "release.json").read_bytes()
        with mock.patch.object(sys, "argv", ["check_public_release", "--add-release", "pages-9", "--url", PAGES]), \
             mock.patch("builtins.print"), \
             self.assertRaisesRegex(SystemExit, "^FAIL a file that the check reads is missing or is not JSON"):
            cpr.main()
        self.assertEqual((self.online / "release.json").read_bytes(), before)

    def test_the_archive_names_the_inventory_that_the_checker_names_by_its_digest(self):
        """An archive as the November one is kept: a publication record, five receipts outside releases/, another
        archived copy, and the inventory of all of them."""
        alias = "https://archive.example.invalid"
        observed_by = self.receipts("results/endurance-review/archive", alias + "/")
        publication = self.write(self.online.relative_to(self.root) / "publication.json",
                                 {"schema": "loadwise-publication/1", "url": alias})
        other = self.write("results/endurance-review/pallet-rack/online/browser.json", {"source": alias + "/"})
        copies = [publication.relative_to(self.root).as_posix(), other.relative_to(self.root).as_posix(), *observed_by]
        inventory = {"schema": "loadwise-origin-redaction/1", "source_revision": "a" * 40, "alias": alias,
                     "origin_sha256": "0" * 64,
                     "files": {name: {"original_sha256": "0" * 64, "copy_sha256": sha((self.root / name).read_bytes())}
                               for name in copies}}
        kept = self.write(self.online.relative_to(self.root) / cpr.ARCHIVE_REDACTION, inventory)
        for name, value in (("ARCHIVE", "archive"), ("RECORDED", ("archive",)),
                            ("ARCHIVE_REDACTION_SHA256", sha(kept.read_bytes()))):
            patch = mock.patch.object(cpr, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        archive = {**{key: value for key, value in self.old.items() if key not in ("verification", "manifest_sha256")},
                   "id": "archive", "url": alias, "publication_record": "publication.json",
                   "origin_redaction": cpr.ARCHIVE_REDACTION, "observed_by": observed_by}
        cpr.validate(self.record(archive, self.old))
        # The archive names its inventory whatever else it states, and no later release is an archive.
        for name, record in (
                ("no inventory named", self.record({key: value for key, value in archive.items() if key != "origin_redaction"}, self.old)),
                ("a later release names it", self.record(archive, {**self.old, "origin_redaction": cpr.ARCHIVE_REDACTION}))):
            with self.subTest(name), self.assertRaisesRegex(SystemExit, "unknown or missing historical origin-redaction record$"):
                cpr.validate(record)
        # An entry cannot leave the inventory. Without its entry a copy would not be compared, and a copy that
        # writes the alias in another way would not be found either.
        del inventory["files"][other.relative_to(self.root).as_posix()]
        self.write(kept.relative_to(self.root), inventory)
        other.write_bytes(json.dumps({"source": alias + "/", "observed": 13}).replace("/", "\\/").encode())
        self.assertNotIn(alias.encode(), other.read_bytes())
        self.assertEqual(json.loads(other.read_bytes())["source"], alias + "/")
        with self.assertRaisesRegex(SystemExit, cpr.ARCHIVE_REDACTION + " differs from the inventory that "
                                                "scripts/check_public_release.py names by its SHA-256$"):
            cpr.validate(self.record(archive, self.old))
        with mock.patch.object(cpr, "ARCHIVE_REDACTION_SHA256", sha(kept.read_bytes())):
            cpr.validate(self.record(archive, self.old))
            # A later release on a non-resolving alias of its own is no archive either.
            later = "https://later.example.invalid"
            on_alias = {**self.old, "id": "later", "url": later, "verification": self.verification("later", later, "f" * 64, 3),
                        "observed_by": self.receipts(RELEASES + "later", later + "/")}
            with self.assertRaisesRegex(SystemExit, "release later: unknown or missing historical origin-redaction record$"):
                cpr.validate(self.record(archive, self.old, on_alias))
            # Nor does the archive stop being one: recorded on another address and without its inventory, it still
            # has to name that inventory.
            plain = "https://plain.example.site"
            self.write(publication.relative_to(self.root), {"schema": "loadwise-publication/1", "url": plain})
            moved = {**{key: value for key, value in archive.items() if key != "origin_redaction"}, "url": plain,
                     "observed_by": self.receipts("results/endurance-review/archive", plain + "/")}
            with self.assertRaisesRegex(SystemExit, "release archive: unknown or missing historical origin-redaction record$"):
                cpr.validate(self.record(moved, self.old))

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
        head = subprocess.CompletedProcess([], 0, stdout="2" * 40 + "\n")
        with mock.patch.object(cpr.subprocess, "run", return_value=head), \
             mock.patch.object(cpr, "at_revision", lambda revision, path: (self.root / path).read_bytes()), \
             mock.patch("builtins.print") as printed:
            # A release needs a receipt of each of the five checks: with one of them it is not recorded.
            with self.assertRaisesRegex(SystemExit, "no online receipt of practice-visibility, qnx-coverage, "
                                                    "rack-slot-orders, usability in "):
                cpr.add_release("pages-2", PAGES, dist)
            self.assertEqual(json.loads((self.online / "release.json").read_bytes()), self.record(self.old))
            self.receipts(folder.relative_to(self.root).as_posix(), PAGES)
            cpr.add_release("pages-2", PAGES, dist)
            # It tells the operator to name the new release in the checker, which the record cannot do itself.
            self.assertTrue(any("RECORDED" in str(line) and '"pages-2"' in str(line) for line in printed.call_args_list))
            with self.assertRaises(SystemExit):
                cpr.add_release("pages-2", PAGES, dist)
            # A release that RECORDED names already is recorded without that reminder.
            (self.online / "release.json").write_text(json.dumps(self.record(self.old)), encoding="utf-8")
            printed.reset_mock()
            with mock.patch.object(cpr, "RECORDED", ("old-site", "pages-2")):
                cpr.add_release("pages-2", PAGES, dist)
            self.assertTrue(any("recorded release pages-2" in str(line) for line in printed.call_args_list))
            self.assertFalse(any("RECORDED" in str(line) for line in printed.call_args_list))
        releases = cpr.validate(json.loads((self.online / "release.json").read_bytes()))
        self.assertEqual([r["id"] for r in releases], ["old-site", "pages-2"])
        self.assertEqual(releases[0], self.old)
        added = releases[1]
        self.assertEqual((added["repository_revision"], added["manifest_sha256"]), ("2" * 40, sha(self.manifest)))
        self.assertEqual(added["observed_by"], {
            f"{folder.relative_to(self.root).as_posix()}/{name}/{file}": command
            for name, (file, command) in cpr.RECORDERS.items()})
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
                                  "submission/fleet-tour.css": {"sha256": "d" * 64},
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
            "files": len(manifest["files"]), "mismatches": [], "status": "PASS"})
        self.receipts(folder.relative_to(self.root).as_posix(), PAGES)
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
                      "submission/fleet-tour.css": "d" * 64,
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
        self.receipts(folder.relative_to(self.root).as_posix(), PAGES)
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
