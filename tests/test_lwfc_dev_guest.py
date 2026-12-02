"""results/lwfc-dev-guest/ and runtime/lwfc/image/check_dev_guest.py on the host: no guest, and no SDP needed.

Demonstration, not registered. Checked: the folder passes the checker (SHA256SUMS, privacy, the manifest against the
push records along the timeline and its reboots, the source texts, the copies of the guest's files, every README
figure, the refusals of the registered runs); each negative case, an in-memory copy with one change, fails for its own
reason; a digit in the README outside every claim fails; the checker writes nothing; the compile step says when it
skips (no SDP, a missing text, the licence check), and with a stand-in secpolcompile it compiles each push in a folder
of its own sources and fails on other bytes or on two differing outputs; with the real SDP and every source text in the
checkout (or in the checkout that LWFC_SOURCES_ROOT names) it compiles each pushed policy to its record's bytes. The
folder is outside the sparse checkout of CI's core job, where the folder's tests skip. Host test, standard library only:

  python -m unittest discover -s tests -p test_lwfc_dev_guest.py -v
"""
import contextlib
import gzip
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from runtime.lwfc import guest as guest_mod  # noqa: E402
from runtime.lwfc.image import check_dev_guest as check  # noqa: E402

FOLDER = ROOT / check.FOLDER
SKIP = "results/lwfc-dev-guest is not in this checkout (CI's core job checks out a sparse tree)"
needs_folder = unittest.skipUnless(FOLDER.is_dir(), SKIP)
STAND_IN = (Path("secpolcompile"), "a stand-in")
# This checkout, and (optionally) another one that holds the policy floor's files: check_dev_guest.py --sources-root.
SOURCES = check.Tree(check.ROOT, others=[os.environ["LWFC_SOURCES_ROOT"]] if os.environ.get("LWFC_SOURCES_ROOT") else [])


def snapshot(*folders):
    return {p: (p.stat().st_size, p.stat().st_mtime_ns) for folder in folders for p in Path(folder).rglob("*") if p.is_file()}


def quietly(*argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = check.main(list(argv))
    return code, out.getvalue()


@needs_folder
class TheFolder(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tree = check.Tree(check.ROOT)

    def test_the_folder_passes(self):
        report = check.run_checks(self.tree)
        self.assertEqual(report.failures, [])
        for note in report.notes:  # what this checkout lacks is said, never passed over
            self.assertRegex(note, r"^(source \S+|policy floor receipt): (NOT CHECKED|read from)")

    def test_each_changed_copy_fails_for_its_own_reason(self):
        cases = check.negative_cases(self.tree)
        self.assertGreaterEqual(len(cases), 70)
        self.assertEqual(len({name for name, _, _ in cases}), len(cases), "each case has a name of its own")
        for name, changes, reason in cases:
            with self.subTest(name):
                failures = check.run_checks(self.tree.changed(changes)).failures
                self.assertTrue([line for line in failures if reason in line], (reason, failures[:5]))

    def test_the_modes_exit_codes(self):
        code, out = quietly("--negative")
        self.assertEqual(code, 0, out)
        self.assertIn("every changed copy failed for its own reason", out)
        code, out = quietly("--check")
        self.assertEqual(code, 0, out)
        self.assertIn("demonstration, not registered", out)
        code, out = quietly("--print-claims")
        self.assertEqual(code, 0)
        self.assertNotIn("CANNOT RENDER", out)

    def test_nothing_is_written(self):
        watched = (FOLDER, ROOT / "runtime/lwfc/image", ROOT / "results/lwfc")
        before = snapshot(*watched)
        for mode in ("--check", "--negative", "--print-claims"):
            quietly(mode)
        self.assertEqual(snapshot(*watched), before)

    def test_a_digit_outside_every_claim_fails(self):
        readme = (FOLDER / "README.md").read_text(encoding="utf-8")
        digest = "e96d13e57522cd7239af5f076f548725265c4beff1ef0cbf3dcc1d41d32bea43"  # push 4's, last digit changed
        # A push number counts only inside a claim (the review found "push N" let through for any push of the
        # manifest), and a digest in upper case is no name.
        for added, flagged in (("See commit 7c43863, QNX 8.0 and smoke-1/super.out on x86pc.", False),
                               ("See push 3.", True), ("See push 9.", True), ("The VM used 601.0 s.", True),
                               ("Digest `%s`." % digest, True), ("Digest `%s`." % digest.upper(), True),
                               ("About 94 lines.", True)):
            changes = check.resummed(self.tree, {check.FOLDER + "/README.md": (readme + "\n" + added + "\n").encode("utf-8")})
            failures = check.run_checks(self.tree.changed(changes)).failures
            self.assertEqual([line for line in failures if "a figure outside every claim" in line] != [], flagged, added)
            self.assertEqual([line for line in failures if "a figure outside every claim" not in line], [], added)
        # A run name must be one of the manifest's runs.
        changes = check.resummed(self.tree, {check.FOLDER + "/README.md": (readme + "\nSee smoke-3.\n").encode("utf-8")})
        failures = check.run_checks(self.tree.changed(changes)).failures
        self.assertEqual([line.split(": ", 2)[2] for line in failures], ["smoke-3 is not a run of the manifest"])

    def test_the_manifest_names_the_committed_texts(self):
        manifest = json.loads((FOLDER / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual((manifest["schema"], manifest["label"]), (check.SCHEMA, "demonstration, not registered"))
        self.assertIs(manifest["guest"]["has_address"], False)
        policy = ROOT / "runtime/lwfc/image/policy"
        self.assertEqual(sorted(p.name for p in policy.glob("*.secpol")),
                         sorted(n for n, s in manifest["sources"].items() if s["path"].startswith("runtime/lwfc/image/policy/")))
        self.assertIn("*.secpol text eol=lf", (policy / ".gitattributes").read_text(encoding="utf-8").splitlines())
        self.assertEqual(sorted(p.name for p in (FOLDER / "policy-history").iterdir()),
                         ["sshd-privsep.v1.secpol", "sshd-privsep.v2.secpol"])
        self.assertEqual([s for s, v in manifest["sources"].items() if v.get("branch")], check.BASE)
        self.assertEqual(len(manifest["pushes"]), len(list((FOLDER / "pushes").glob("push-*.json"))))
        for push in manifest["pushes"]:  # each push names its texts in compile order, with their paths and LF digests
            self.assertEqual(check.names(push)[:2], check.BASE)
            self.assertEqual(push["argv"][4:], check.names(push))
            for source in push["sources"]:
                self.assertEqual(sorted(source), ["path", "sha256_lf", "text"])
        self.assertEqual(sorted(item["folder"] for item in manifest["runs"]),
                         sorted(p.name + "/" for p in FOLDER.iterdir() if p.is_dir() and p.name not in ("pushes", "policy-history")))
        self.assertTrue(manifest["reboots"] and all(r["before_push"] > r["after_push"] for r in manifest["reboots"]))
        self.assertIn("-text", (FOLDER / ".gitattributes").read_text(encoding="utf-8").split())
        # The two slog2 captures, whose DUID and IAID were masked after the filter, name the filter's copy.
        masked = [e["file"] for item in manifest["runs"] for e in item["files"] if "masked_from_sha256" in e]
        self.assertEqual(masked, ["checkpoint-a/slog2info.txt.gz", "smoke-2/slog2info.txt.gz"])

    def test_no_file_of_this_work_names_an_address_or_key(self):
        files = [p for p in FOLDER.rglob("*") if p.is_file()] + sorted((ROOT / "runtime/lwfc/image/policy").iterdir()) + [
            ROOT / "runtime/lwfc/image/check_dev_guest.py", Path(__file__)]
        for path in files:
            data = path.read_bytes()
            text = (gzip.decompress(data) if path.suffix == ".gz" else data).decode("utf-8", "replace")
            self.assertFalse(guest_mod.has_address(text), path)
            self.assertIsNone(check.LINK_LAYER.search(text), path)
            self.assertIsNone(check.WORKSTATION_PATH.search(text.encode("utf-8")), path)
            self.assertIsNone(check.FINGERPRINT.search(text), path)
            self.assertIsNone(check.KEY.search(text), path)


@needs_folder
class Compile(unittest.TestCase):
    def setUp(self):
        folder = check.Folder(check.Tree(check.ROOT))
        self.manifest = folder.json("manifest.json")
        self.records = check.load_records(folder, self.manifest, check.Report())
        self.texts = {name: b"type stand_in_t;\n" for name in self.manifest["sources"]}

    def stand_in(self, outputs):
        """A stand-in secpolcompile: each call writes the next of `outputs` (bytes) as -o names, or exits with it."""
        calls = []

        def run(argv, cwd=None, **kw):
            calls.append((list(argv), sorted(p.name for p in Path(cwd).iterdir())))
            out = outputs[min(len(calls), len(outputs)) - 1]
            if isinstance(out, int):
                return subprocess.CompletedProcess(argv, out, b"", b"")
            (Path(cwd) / argv[argv.index("-o") + 1]).write_bytes(out)
            return subprocess.CompletedProcess(argv, 0, b"", b"")
        return run, calls

    def recompile(self, texts, require, run=None, tool=STAND_IN):
        report = check.Report()
        with mock.patch.object(check, "find_tool", return_value=tool), \
                mock.patch.object(check.subprocess, "run", run or self.fail_on_call):
            check.recompile(self.manifest, self.records, texts, report, require)
        return report

    def fail_on_call(self, *args, **kw):
        raise AssertionError("secpolcompile must not run here")

    def test_without_the_sdp_it_says_that_it_skipped(self):
        report = self.recompile(self.texts, False, tool=(None, None))
        self.assertEqual(report.failures, [])
        self.assertRegex(report.notes[0], r"^compile: SKIPPED, secpolcompile of the QNX SDP 8.0 was not found")
        report = self.recompile(self.texts, True, tool=(None, None))
        self.assertRegex(report.failures[0], r"^compile: SKIPPED, secpolcompile of the QNX SDP 8.0 was not found")

    def test_without_a_source_text_it_says_that_it_skipped(self):
        texts = {n: t for n, t in self.texts.items() if n not in check.BASE}
        report = self.recompile(texts, False)
        self.assertEqual(report.failures, [])
        self.assertIn("SKIPPED, default-permissive.secpol, lwfc-single.secpol could not be read", report.notes[0])

    def test_the_licence_check_stops_the_compile(self):
        run, calls = self.stand_in([130])
        report = self.recompile(self.texts, False, run)
        self.assertEqual((report.failures, len(calls)), ([], 1))
        self.assertIn("licence check (exit 130)", report.notes[0])
        self.assertIn("licence check (exit 130)", self.recompile(self.texts, True, self.stand_in([130])[0]).failures[0])

    def test_each_push_compiles_in_a_folder_of_its_own_sources(self):
        run, calls = self.stand_in([b"SECP stand-in output"])
        report = self.recompile(self.texts, True, run)
        pushes = self.manifest["pushes"]
        self.assertEqual(len(calls), 2 * len(pushes))
        firsts = [calls[i] for i in range(0, len(calls), 2)]  # the first of the two compiles of each push
        for (argv, files), push in zip(firsts, pushes):
            self.assertEqual((argv[1:], files), (push["argv"][1:], sorted(check.names(push))))
        self.assertEqual(len(report.failures), len(pushes), "other bytes than every record's")
        self.assertRegex(report.failures[0], r"^compile push 1: compiled \d+ bytes, SHA-256 [0-9a-f]{64}, policy id None;")

    def test_two_differing_outputs_fail(self):
        report = self.recompile(self.texts, True, self.stand_in([b"one", b"two"])[0])
        self.assertIn("compile push 1: the two compiles failed or differ", report.failures)

    @unittest.skipUnless(check.find_tool()[0] and all(SOURCES.find(s["path"])[0] for s in json.loads(
        (FOLDER / "manifest.json").read_text(encoding="utf-8"))["sources"].values()) if FOLDER.is_dir() else False,
        "needs the QNX SDP 8.0 secpolcompile and every source text, in this checkout or in LWFC_SOURCES_ROOT (GitHub CI "
        "has no SDP; the base texts come from branch lwfc/policy-floor)")
    def test_the_sdp_compiles_every_push_to_its_record(self):
        report = check.run_checks(SOURCES, compile_=True, require=True)
        self.assertEqual(report.failures, [])
        self.assertTrue([n for n in report.notes if n.startswith("compile: %d pushed policies" % len(self.manifest["pushes"]))])


class Parsers(unittest.TestCase):
    def test_lwfc_fields(self):
        self.assertEqual(check.lwfc_fields("denied_root_abilities=23,kept=spawn,setuid,result=0"),
                         {"denied_root_abilities": "23", "kept": "spawn,setuid", "result": "0"})
        self.assertEqual(check.lwfc_fields("socket,errno=1"), {"socket": "", "errno": "1"})

    def test_listed_sizes(self):
        line = "-rw-r--r--  1 root root  31654 2026-12-02 00:19 super.out\n"
        self.assertEqual(check.listed_sizes("kill 1; ls -l /tmp/lwfc-a", "total 64\n" + line), {"/tmp/lwfc-a/super.out": 31654})
        both = "/tmp/lwfc-a:\ntotal 64\n" + line + "\n/tmp/lwfc-b:\n" + line.replace("31654", "7")
        self.assertEqual(check.listed_sizes("ls -l /tmp/lwfc-a /tmp/lwfc-b", both),
                         {"/tmp/lwfc-a/super.out": 31654, "/tmp/lwfc-b/super.out": 7})

    def test_pidin_tables_and_sections(self):
        text = ("policy id:0\n     pid type             name      \n  12 lwfc_t  system/bin/lwfc_super\n  13 -  proc/boot/pidin\n"
                " 12   1 lwfc_super  30r RECEIVE  1\n--- probe:\n# id class\nexit=1\ncat_exit=0\n")
        self.assertEqual(check.pidin_tables(text), [[(12, "lwfc_t", "system/bin/lwfc_super"), (13, "-", "proc/boot/pidin")]])
        self.assertEqual(check.sections(text), [("probe", ["# id class"], {"exit": 1, "cat_exit": 0})])

    def test_ranges_and_numbers(self):
        self.assertEqual(check.ranges([1, 2, 3, 5, 6, 8]), "1 to 3, 5, 6, 8")
        self.assertEqual((check.number(375.0), check.number(5.8125)), ("375", "5.8125"))

    def test_find_tool_order(self):
        with tempfile.TemporaryDirectory() as tmp:
            host = Path(tmp) / "host"
            (host / "usr/bin").mkdir(parents=True)
            (host / "usr/bin/secpolcompile").write_bytes(b"")
            with mock.patch.dict(os.environ, {"QNX_HOST": str(host)}):
                self.assertEqual(check.find_tool(), (host / "usr/bin/secpolcompile", "QNX_HOST"))
            home = Path(tmp) / "home"
            home.mkdir()
            with mock.patch.dict(os.environ, {"PATH": str(home)}), mock.patch.object(Path, "home", return_value=home):
                os.environ.pop("QNX_HOST", None)
                self.assertEqual(check.find_tool(), (None, None))
            # Without $QNX_HOST, a secpolcompile on PATH comes next, before the SDP folder in the home folder.
            on_path = Path(tmp) / "bin"
            on_path.mkdir()
            tool = on_path / ("secpolcompile.exe" if sys.platform == "win32" else "secpolcompile")
            tool.write_bytes(b"")
            tool.chmod(0o755)
            with mock.patch.dict(os.environ, {"PATH": str(on_path)}), mock.patch.object(Path, "home", return_value=home):
                os.environ.pop("QNX_HOST", None)
                found, how = check.find_tool()
                self.assertEqual((os.path.normcase(str(found)), how), (os.path.normcase(str(tool)), "PATH"))


if __name__ == "__main__":
    unittest.main()
