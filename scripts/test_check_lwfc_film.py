"""Tests of scripts/check_lwfc_film.py on this checkout (python -m unittest -v scripts.test_check_lwfc_film).

The checks must pass on the committed film record, every tampered in-memory copy must fail the check that covers it, and
every phrase that results/lwfc/film/after-review/living-sources.json lists must be load-bearing: removing it from its
document must change the value scripts/capture_lwfc_edit.py observes for that figure.
"""
import json
import unittest

from scripts import check_lwfc_film as film


class CheckLwfcFilm(unittest.TestCase):
    def test_the_committed_record_passes(self):
        tree = film.Tree()
        for name, check in film.CHECKS:
            with self.subTest(check=name):
                self.assertEqual(check(tree), [])

    def test_tampered_copies_fail(self):
        tree = film.Tree()
        cases = film.negatives(tree)
        self.assertGreaterEqual(len(cases), 8)
        for what, overrides, check in cases:
            with self.subTest(case=what):
                self.assertNotEqual(check(film.Tree(film.ROOT, overrides)), [])

    def test_a_removed_page_is_reported(self):
        gz = film.Tree().json(film.TAKES)["pages"]["traffic-kill"]["gz"]
        problems = film.check_pages(film.Tree(film.ROOT, {gz: None}))
        self.assertTrue(any("is missing" in p for p in problems), problems)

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
