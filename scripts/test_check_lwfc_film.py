"""Tests of scripts/check_lwfc_film.py on this checkout (python -m unittest -v scripts.test_check_lwfc_film).

The checks must pass on the committed film record, every tampered in-memory copy must fail the check that covers it, and
every phrase that results/lwfc/film/after-review/living-sources.json lists must be load-bearing: removing it from its
document must change the value scripts/capture_lwfc_edit.py observes for that figure. A missing file must give a FAIL
line, not a traceback; without git or without a repository the provenance step must be skipped with the reason.

The tests need the Python standard library only (no ffmpeg, no git); they run in a repository checkout and in a kit that
ships this file. The tests that need git skip, with the reason, where it or the repository is missing.
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

from scripts import check_lwfc_film as film


class CheckLwfcFilm(unittest.TestCase):
    def test_the_committed_record_passes(self):
        tree = film.Tree()
        for name, check in film.CHECKS:
            with self.subTest(check=name):
                self.assertEqual(film.run_check(check, tree), [])

    def test_tampered_copies_fail(self):
        tree = film.Tree()
        cases = film.negatives(tree)
        self.assertGreaterEqual(len(cases), 9)
        for what, overrides, check in cases:
            with self.subTest(case=what):
                self.assertNotEqual(film.run_check(check, film.Tree(film.ROOT, overrides)), [])

    def test_a_removed_page_is_reported(self):
        gz = film.Tree().json(film.TAKES)["pages"]["traffic-kill"]["gz"]
        problems = film.check_pages(film.Tree(film.ROOT, {gz: None}))
        self.assertTrue(any("is missing" in p for p in problems), problems)

    def test_a_missing_file_is_a_fail_line(self):
        for rel in (film.PAGES_REVIEW, film.LIVING, film.REVIEW + "/check-traffic-kill-reverify.txt", film.REVIEW + "/SHA256SUMS",
                    film.PAGES, film.RECEIPT, film.TAKES, film.FIGURES, film.EDIT, "runtime/lwfc/lwfc_statusd.cpp"):
            with self.subTest(missing=rel):
                lines, failed = film.run(film.Tree(film.ROOT, {rel: None}), provenance=False)
                self.assertTrue(failed)
                self.assertTrue(any(s.startswith("FAIL ") for s in lines), lines)
                self.assertTrue(any(rel in s for s in lines if s.startswith("  ")), lines)

    def test_the_negative_run_reports_a_missing_file(self):
        lines, failed = film.run(film.Tree(film.ROOT, {film.LIVING: None}), negative=True, provenance=False)
        self.assertTrue(failed)
        self.assertIn(f"FAIL negative: the tampered copies cannot be made: {film.LIVING} is missing", lines)

    def test_provenance_is_skipped_without_git(self):
        report = []
        self.assertEqual(film.check_living(film.Tree(film.ROOT, git="lwfc-film-test-no-such-git"), report, provenance=True), [])
        self.assertIn("(provenance not checked: ", report[0])

    def test_provenance_is_skipped_without_a_repository(self):
        tree = film.Tree(film.ROOT, {".git": None})
        report = []
        self.assertEqual(film.check_living(tree, report, provenance=True), [])
        self.assertIn("(provenance not checked: no git repository here)", report[0])

    def test_provenance_notes_a_commit_not_in_this_clone(self):
        tree = film.Tree()
        shown, why = film.git(tree, "rev-parse", "HEAD")
        if why:
            self.skipTest(f"git rev-parse HEAD: {why}")
        marker = tree.json(film.LIVING)
        for doc in marker["documents"]:
            doc["build_commit"] = "0" * 40           # as in a shallow clone without the build commit
        report = []
        self.assertEqual(film.check_living(film.Tree(film.ROOT, {film.LIVING: json.dumps(marker).encode()}), report, provenance=True), [])
        self.assertEqual(report[0].count("(commit 0000000 not in this clone)"), len(marker["documents"]))

    def test_provenance_finds_another_build_version(self):
        tree = film.Tree()
        marker = tree.json(film.LIVING)
        for doc in marker["documents"]:
            shown, why = film.git(tree, "show", f"HEAD:{doc['path']}")
            if why:
                self.skipTest(f"git show HEAD: {why}")
            if film.sha(shown) != doc["build_sha256"]:
                doc["build_commit"] = "HEAD"
                break
        else:
            self.skipTest("every living document is unchanged since the build")
        problems = film.check_living(film.Tree(film.ROOT, {film.LIVING: json.dumps(marker).encode()}), provenance=True)
        self.assertTrue(any(" at HEAD is not " in p for p in problems), problems)

    def test_the_command_runs_without_git(self):
        with tempfile.TemporaryDirectory() as empty:
            done = subprocess.run([sys.executable, "-B", "-m", "scripts.check_lwfc_film", "--check"], cwd=film.ROOT,
                                  env=dict(os.environ, PATH=empty), capture_output=True, text=True, errors="replace")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertNotIn("Traceback", done.stderr)
        self.assertIn("PASS living: ", done.stdout)
        self.assertIn("(provenance not checked: ", done.stdout)
        self.assertIn("PASS limits: ", done.stdout)

    def test_marker_phrases_bind_the_edit_figures(self):
        from scripts import capture_lwfc_edit as edit
        specs = edit.figure_specs()
        expect = {f["id"]: f["expect"] for f in json.loads((film.ROOT / film.FIGURES).read_bytes())["figures"]}
        marker = film.Tree().json(film.LIVING)
        removed = 0
        try:
            for doc in marker["documents"]:
                original = (film.ROOT / doc["path"]).read_bytes()
                for fig in doc["figures"]:
                    edit._cache.clear()
                    self.assertEqual(edit.observe(specs[fig["id"]]), expect[fig["id"]], fig["id"])
                    for phrase in fig["phrases"]:
                        with self.subTest(document=doc["path"], figure=fig["id"], phrase=phrase):
                            edit._cache.clear()
                            edit._cache[("raw", doc["path"])] = original.replace(phrase.encode("utf-8"), b"")
                            self.assertNotEqual(edit.observe(specs[fig["id"]]), expect[fig["id"]])
                            removed += 1
        finally:
            edit._cache.clear()
        self.assertEqual(removed, sum(len(f["phrases"]) for d in marker["documents"] for f in d["figures"]))
        self.assertEqual(sorted(d["path"] for d in marker["documents"]), sorted(edit.LIVING))


if __name__ == "__main__":
    unittest.main()
