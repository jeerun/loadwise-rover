"""Tests of scripts/check_lwfc_film.py on this checkout (python -m unittest -v scripts.test_check_lwfc_film).

The checks must pass on the committed film record, every tampered in-memory copy must fail the check that covers it, and
every phrase that results/lwfc/film/after-review/living-sources.json lists must be load-bearing: removing it from its
document must change the value scripts/capture_lwfc_edit.py observes for that figure. A missing or unreadable file (a
gzip that does not decompress, a file that is not UTF-8 or JSON, a receipt value the check cannot use) must give a FAIL
line, not a traceback, and each check's lines must be out before the next check starts; without git or without a
repository the provenance steps must be skipped with the reason. Every number and quotation in the README's known
limits, and every cited line, exit status, row and plant-time count in the review records, must be load-bearing:
changing any one of them in memory must fail the check, and so must a number in a continuation line, a number word or a
quotation that the check does not derive, or an item repeated, left out or out of order.

The tests need the Python standard library only (no ffmpeg, no git) and the files of the film record; the tests that need
git skip, with the reason, where it or the repository is missing.
"""
import gzip
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest

from scripts import check_lwfc_film as film


def other(token):
    """A different number of the same kind: the last digit changed, or the next number word with the same case."""
    if token[-1] in "0123456789":
        return token[:-1] + str((int(token[-1]) + 1) % 10)
    words = film.NUMBER_WORDS
    if token.lower() not in words:
        return "9"
    swapped = words[(words.index(token.lower()) + 1) % len(words)]
    return swapped.capitalize() if token[0].isupper() else swapped


class CheckLwfcFilm(unittest.TestCase):
    def test_the_committed_record_passes(self):
        tree = film.Tree()
        for name, check in film.CHECKS:
            with self.subTest(check=name):
                self.assertEqual(film.run_check(check, tree), [])

    def test_tampered_copies_fail(self):
        tree = film.Tree()
        cases = film.negatives(tree)
        self.assertGreaterEqual(len(cases), 24)
        for what, overrides, check in cases:
            with self.subTest(case=what):
                self.assertNotEqual(film.run_check(check, film.Tree(film.ROOT, overrides)), [])

    def test_a_removed_page_is_reported(self):
        gz = film.Tree().json(film.TAKES)["pages"]["traffic-kill"]["gz"]
        problems = film.check_pages(film.Tree(film.ROOT, {gz: None}))
        self.assertTrue(any("is missing" in p for p in problems), problems)

    def test_a_missing_file_is_a_fail_line(self):
        for rel in (film.PAGES_REVIEW, film.LIVING, film.TRANSCRIPT, film.REVIEW + "/SHA256SUMS", film.README, film.PAGES, film.RECEIPT,
                    film.TAKES, film.FIGURES, film.EDIT, film.CFC, film.DEDUP_DIFF, film.STATUSD):
            with self.subTest(missing=rel):
                lines, failed = film.run(film.Tree(film.ROOT, {rel: None}), provenance=False)
                self.assertTrue(failed)
                self.assertTrue(any(s.startswith("FAIL ") for s in lines), lines)
                self.assertTrue(any(rel in s for s in lines if s.startswith("  ")), lines)

    def test_the_negative_run_reports_a_missing_file(self):
        lines, failed = film.run(film.Tree(film.ROOT, {film.LIVING: None}), negative=True, provenance=False)
        self.assertTrue(failed)
        self.assertIn(f"FAIL negative: the tampered copies cannot be made: {film.LIVING} is missing", lines)

    def test_an_unreadable_file_is_a_fail_line(self):
        tree = film.Tree()
        gz = tree.json(film.TAKES)["pages"]["traffic-kill"]["gz"]
        receipt, readme, plant = tree.read(film.RECEIPT), tree.read(film.README), tree.read(film.PLANT_A)
        cases = {      # what: (overrides, the start of a problem line it must give, whether the tampered copies can be made)
            "an invalid deflate block in the film-source page": ({gz: film.bad_deflate(tree.read(gz))}, f"  {gz} (filmed by ", False),
            "a truncated film-source page": ({gz: tree.read(gz)[:4096]}, f"  {gz} (filmed by ", False),
            "an invalid deflate block in the shift-a plant log": ({film.PLANT_A: film.bad_deflate(plant)},
                                                                  f"  {film.PLANT_A} is unreadable: not a whole gzip", True),
            "a truncated shift-a plant log": ({film.PLANT_A: plant[:4096]}, f"  {film.PLANT_A} is unreadable: not a whole gzip", True),
            "a shift-a plant log with a vehicle line that is not JSON":
                ({film.PLANT_A: gzip.compress(b'{"kind":"veh",\n' + gzip.decompress(plant), mtime=0)},
                 f"  {film.PLANT_A} is unreadable: line 1 is not JSON", True),
            "a receipt that is not JSON": ({film.RECEIPT: receipt[:100]}, f"  {film.RECEIPT} is unreadable: not JSON", True),
            "a README that is not UTF-8": ({film.README: film.swap(readme, "–".encode(), b"\x96")}, f"  {film.README} is unreadable: not UTF-8", True),
            "a receipt with frame_rate 0": ({film.RECEIPT: film.swap(receipt, b'"frame_rate": 25', b'"frame_rate": 0')},
                                            f"  {film.RECEIPT} is unreadable: frame_rate 0 is not a positive number", True),
        }
        for what, (overrides, first, made) in cases.items():
            for negative in (False, True):
                with self.subTest(case=what, negative=negative):
                    lines, failed = film.run(film.Tree(film.ROOT, overrides), negative=negative, provenance=False)
                    self.assertTrue(failed)
                    self.assertEqual(len([s for s in lines if s.startswith(("PASS ", "FAIL "))]), len(film.CHECKS) + (negative and not made), lines)
                    self.assertTrue(any(s.startswith(first) for s in lines), lines)
                    if negative and not made:
                        self.assertTrue(lines[-1].startswith(f"FAIL negative: the tampered copies cannot be made: {gz} is unreadable: not a whole gzip"), lines)

    def test_any_other_error_is_a_fail_line_naming_this_script(self):
        problems = film.run_check(lambda tree, report: json.loads("{"), film.Tree())
        self.assertEqual(len(problems), 1, problems)
        self.assertRegex(problems[0], r"^JSONDecodeError: .* \(check_lwfc_film\.py line \d+\)$")
        receipt = json.loads(film.Tree().read(film.RECEIPT))
        del receipt["cuts"]
        problems = film.run_check(film.check_limits, film.Tree(film.ROOT, {film.RECEIPT: json.dumps(receipt).encode()}))
        self.assertRegex(problems[0], r"^KeyError: 'cuts' \(check_lwfc_film\.py line \d+\)$")

    def test_each_check_is_reported_as_it_finishes(self):
        class Interrupted(film.Tree):
            def read(self, rel):
                if rel == film.CFC:             # read by the last check alone
                    raise KeyboardInterrupt
                return super().read(rel)

        emitted = []
        with self.assertRaises(KeyboardInterrupt):
            film.run(Interrupted(), provenance=False, emit=emitted.append)
        self.assertEqual([s.split(":")[0] for s in emitted], ["PASS " + name for name, _ in film.CHECKS[:-1]])
        self.assertEqual(film.CHECKS[-1][0], "records")

    def test_provenance_is_skipped_without_git(self):
        report = []
        self.assertEqual(film.check_living(film.Tree(film.ROOT, git="lwfc-film-test-no-such-git"), report, provenance=True), [])
        self.assertIn("(provenance not checked: ", report[0])

    def test_provenance_is_skipped_without_a_repository(self):
        tree = film.Tree(film.ROOT, {".git": None})
        report = []
        self.assertEqual(film.check_living(tree, report, provenance=True), [])
        self.assertIn("(provenance not checked: no git repository here)", report[0])
        report = []
        self.assertEqual(film.check_limits(tree, report), [])
        self.assertIn("not checked: no git repository here", report[0])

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
        self.assertIn("PASS records: ", done.stdout)

    def test_every_number_in_the_known_limits_is_derived(self):
        tree = film.Tree()
        claims, _ = film.limit_claims(tree)
        items = film.known_limits(tree)
        self.assertEqual(film.readme_problems(items, claims), [])
        changed = 0
        for k, (n, text) in enumerate(items):
            for m in film.numbers_in(text, len(f"{n}. ")):
                mutated = list(items)
                mutated[k] = (n, text[:m.start()] + other(m[0]) + text[m.end():])
                with self.subTest(item=n, number=m[0], at=m.start()):
                    self.assertNotEqual(film.readme_problems(mutated, claims), [])
                changed += 1
        self.assertGreaterEqual(changed, 115)

    def test_every_number_in_the_tag_paragraph_is_derived(self):
        tree = film.Tree()
        claims, _ = film.limit_claims(tree)
        paragraph = film.tag_paragraph(tree)
        self.assertEqual(film.paragraph_problems(paragraph, claims), [])
        changed = 0
        for m in film.numbers_in(paragraph):
            with self.subTest(number=m[0], at=m.start()):
                self.assertNotEqual(film.paragraph_problems(paragraph[:m.start()] + other(m[0]) + paragraph[m.end():], claims), [])
            changed += 1
        self.assertGreaterEqual(changed, 17)
        readme = tree.text(film.README)
        for what, text in {"no tag paragraph": readme.replace(film.TAG_PARAGRAPH, "Every cut carries one tag", 1),
                           "two tag paragraphs": readme.replace(paragraph, paragraph + "\n\n" + paragraph, 1),
                           "a quotation in the tag paragraph": readme.replace("the separate image", 'the "separate image"', 1),
                           "a number word in the tag paragraph": readme.replace("but not all:", "but not all, nor twice:", 1)}.items():
            with self.subTest(case=what):
                self.assertNotEqual(text, readme)
                changed_tree = film.Tree(film.ROOT, {film.README: text.encode("utf-8")})
                self.assertNotEqual(film.run_check(film.check_limits, changed_tree), [])

    def test_every_quotation_in_the_known_limits_is_checked(self):
        tree = film.Tree()
        claims, _ = film.limit_claims(tree)
        items = film.known_limits(tree)
        changed = 0
        for k, (n, text) in enumerate(items):
            for m in film.QUOTATION.finditer(text):
                at = m.start() + 1
                mutated = list(items)
                mutated[k] = (n, text[:at] + ("x" if text[at] != "x" else "y") + text[at + 1:])
                with self.subTest(item=n, quotation=m[0]):
                    self.assertNotEqual(film.readme_problems(mutated, claims), [])
                changed += 1
        self.assertGreaterEqual(changed, 20)

    def test_an_item_runs_to_the_next_and_is_numbered_once(self):
        tree = film.Tree()
        claims, _ = film.limit_claims(tree)
        readme = tree.text(film.README)
        lines = readme.split("\n## Known limits kept in the film\n", 1)[1].split("\n")
        item7, item8, last = (next(s for s in lines if s.startswith(f"{n}. ")) for n in (7, 8, 9))
        cases = {
            "a continuation line with a number": readme.replace(item7, item7 + "\n   The chip is 7 px too high."),
            "a continuation paragraph with a number": readme.replace(item7, item7 + "\n\n   It covers 3 rows of the table."),
            "a paragraph after the last item with a number": readme.replace(last, last + "\n\nThe film has 18 cuts."),
            "an item repeated under its number": readme.replace(item7, item7 + "\n" + item7),
            "another item under a used number": readme.replace(item7, "7. **The S11 chip covers a row.**\n" + item7),
            "an item left out": readme.replace(item7 + "\n", ""),
            "two items out of order": readme.replace(item7 + "\n" + item8, item8 + "\n" + item7),
            "an ordinal": readme.replace("The chip's own figures are unaffected.", "The chip's own figures are unaffected; the third row is not."),
            "a plural number word": readme.replace("The chip's own figures are unaffected.", "The chip's own figures are unaffected in hundreds of frames."),
            "a dozen": readme.replace("The chip's own figures are unaffected.", "The chip's own dozen figures are unaffected."),
            "a multiplicative": readme.replace("The chip's own figures are unaffected.", "The chip's own figures are drawn twice."),
            "a fraction": readme.replace("The chip's own figures are unaffected.", "The chip's own figures are ½ covered."),
            "a quotation without digits": readme.replace("serve any local process that the file modes allow", 'serve "only the supervisor"'),
            "a curly quotation": readme.replace("serve any local process that the file modes allow", "serve “only the supervisor”"),
            "a single-quoted quotation": readme.replace("serve any local process that the file modes allow", "serve 'only the supervisor'"),
            "a curly single-quoted quotation": readme.replace("serve any local process that the file modes allow", "serve ‘only the supervisor’"),
        }
        for what, text in cases.items():
            with self.subTest(case=what):
                self.assertNotEqual(text, readme)
                changed = film.Tree(film.ROOT, {film.README: text.encode("utf-8")})
                self.assertNotEqual(film.readme_problems(film.known_limits(changed), claims), [])
                self.assertNotEqual(film.run_check(film.check_limits, changed), [])

    def test_every_cited_line_and_count_in_the_review_records_is_checked(self):
        tree = film.Tree()
        numbers = re.compile(r"(?<=line\s)\d+|(?<=\.mjs:)\d+:\d+|(?<=\[exit status )\d+|(?<=\(exit )\d+|(?<=\"exit_status\": )\d+"
                             r"|\d+(?= rows and)|\d+(?= sampled plant times| plant times)")
        changed = 0
        for rel in (film.TRANSCRIPT, film.PAGES_REVIEW):
            body = tree.text(rel)
            for m in numbers.finditer(body):
                mutated = body[:m.start()] + other(m[0]) + body[m.end():]
                with self.subTest(file=rel, number=m[0], at=m.start()):
                    self.assertNotEqual(film.run_check(film.check_records, film.Tree(film.ROOT, {rel: mutated.encode("utf-8")})), [])
                changed += 1
        self.assertGreaterEqual(changed, 20)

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
