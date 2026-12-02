"""results/lwfc-policy-shift/ and runtime/lwfc/check_policy_shifts.py on the host: no guest.

Demonstration, development pilot under a security policy, not registered. Checked: the folder passes the checker
(SHA256SUMS, privacy, the manifest, the push record against results/lwfc-dev-guest, each run's run.json, check.json and
policy.json, host UTC in order, the policy texts and every README figure); each negative case, an in-memory copy with
one change, fails for its own reason, and a copy whose digests are only refitted passes; each type snapshot lists
exactly the LWFC processes; in the README a digit, a number word or a run name of results/lwfc-dev-guest outside every
claim fails, and so does a name with a digit that no path or record holds; the claims the review found wrong render
from the records as now written; the checker writes nothing; the fault case is read as run_shift.py reads it; a
journal line keeps its checksum when its time is shifted; the re-check accepts a copy only when it reproduces the
committed check.json, with nothing but the fields recheck_lwfc_pilots.py allows to differ. With the host replay build of
the registered build's core (build/lwfc-host-8a62ad5, from python runtime/lwfc/build_lwfc.py --replay-core
results/lwfc/replay-cores/8a62ad5) a copy of the smoke run is re-checked as recorded and tampered copies are rejected,
and a copy whose journal lines are all a millisecond later is reproduced by the re-check and rejected by --check;
without the build those tests skip. The folder is outside the sparse checkout of CI's core job, where the folder's
tests skip.
Host test, standard library only:

  python -m unittest discover -s tests -p test_lwfc_policy_shifts.py -v
"""
import contextlib
import copy
import gzip
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from runtime.lwfc import check_lwfc  # noqa: E402
from runtime.lwfc import check_policy_shifts as check  # noqa: E402
from runtime.lwfc import guest as guest_mod  # noqa: E402
from runtime.lwfc import run_shift  # noqa: E402
from runtime.lwfc.image import check_dev_guest as dev_guest  # noqa: E402
from scripts import recheck_lwfc_pilots as recheck  # noqa: E402

FOLDER = ROOT / check.FOLDER
SKIP = "results/lwfc-policy-shift is not in this checkout (CI's core job checks out a sparse tree)"
needs_folder = unittest.skipUnless(FOLDER.is_dir() and (ROOT / check.DEV_MANIFEST).is_file(), SKIP)
BUILD = ROOT / check.HOST_BUILD
needs_build = unittest.skipUnless(FOLDER.is_dir() and (BUILD / "build.json").is_file(),
                                  "needs the replay build %s (python runtime/lwfc/build_lwfc.py --replay-core %s)" % (
                                      check.HOST_BUILD, check.REPLAY_CORE))


def snapshot(*folders):
    return {p: (p.stat().st_size, p.stat().st_mtime_ns) for folder in folders for p in Path(folder).rglob("*") if p.is_file()}


def quietly(function, *args, **kwargs):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = function(*args, **kwargs)
    return code, out.getvalue()


@needs_folder
class TheFolder(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tree = check.Tree(check.ROOT)
        cls.manifest = json.loads((FOLDER / "manifest.json").read_text(encoding="utf-8"))

    def test_the_folder_passes(self):
        self.assertEqual(check.run_checks(self.tree).failures, [])

    def test_each_changed_copy_fails_for_its_own_reason(self):
        cases = check.negative_cases(self.tree)
        self.assertGreaterEqual(len(cases), 125)
        self.assertEqual(len({name for name, _, _ in cases}), len(cases), "each case has a name of its own")
        # the kinds of change the task names, each among the cases
        for name in ("a changed file", "a wrong policy id after the shift", "a type snapshot with one process untyped",
                     "a marker/START mismatch", "a missing run", "a README figure changed", "an address",
                     "a changed journal", "an extra untyped LWFC row in the type snapshot",
                     "an extra lwfc_probe_t row in the type snapshot", "an extra lwfc_t row in the type snapshot",
                     "a number word outside every claim", "a README count written as a word changed",
                     "a run of results/lwfc-dev-guest named outside every claim", "a guest name that no path or record holds",
                     "smoke-1 under another push", "smoke-2's untyped root shell refused", "a READY line of lwfc_super",
                     "the per-role floor text names network/jailroot",
                     # one for each guard that the review's mutation test found uncovered, among them
                     "a SHA256SUMS line that is not a digest and a name", "a file listed twice in SHA256SUMS",
                     "a run file listed in run.json but missing",
                     "a floor text that the session's manifest binds and its compile receipt does not",
                     "a check.json of another run", "a run.json super_pid that is not the marker's",
                     "a super.ndjson without lwfc_gw's READY", "a snapshot row of another binary",
                     "a fault in the run.json of a fault-free run", "run.json's journal digest not the journal's",
                     "run.json core digests that are not the build receipt's", "a claim that cannot be rendered",
                     "a policy.json note that is not policy_shift.py's"):
            self.assertIn(name, {n for n, _, _ in cases})
        for name, changes, reason in cases:
            with self.subTest(name):
                failures = check.run_checks(self.tree.changed(changes)).failures
                self.assertTrue([line for line in failures if reason in line], (reason, failures[:5]))

    def test_the_modes_exit_codes(self):
        code, out = quietly(check.main, ["--check"])
        self.assertEqual(code, 0, out)
        self.assertIn(check.LABEL, out)
        code, out = quietly(check.main, ["--negative"])
        self.assertEqual(code, 0, out)
        self.assertIn("every changed copy failed for its own reason", out)
        code, out = quietly(check.main, ["--print-claims"])
        self.assertEqual(code, 0)
        self.assertNotIn("CANNOT RENDER", out)
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            check.main([])

    def test_nothing_is_written(self):
        watched = (FOLDER, ROOT / "results/lwfc", ROOT / "results/lwfc-dev-guest", ROOT / "results/lwfc-policy")
        before = snapshot(*watched)
        for mode in (["--check"], ["--negative"], ["--print-claims"]):
            quietly(check.main, mode)
        self.assertEqual(snapshot(*watched), before)

    def test_a_digit_outside_every_claim_fails(self):
        readme = (FOLDER / "README.md").read_text(encoding="utf-8")
        digest = self.manifest["push"]["sha256"][:-1] + ("0" if self.manifest["push"]["sha256"][-1] != "0" else "1")
        figure, name, run, word = ("a figure outside every claim", "is neither a path of this checkout nor a word of the records",
                                   "names a run of results/lwfc-dev-guest outside every claim", "a number word outside every claim")
        for added, flagged in (("See commit 8a62ad5, QNX 8.0 and runs/pilot-shift-a-20261202t061416z/run.json on x86pc.", None),
                               ("The guest booted from `prepared_sha256`, as `loadwise-lwfc-policy-push/1` and `slog2info.txt` say.",
                                None),
                               ("See `lwfc-single.secpol` and `p1-single-sshd3-probes-gw-mutable.bin`.", None),
                               ("See push 3.", figure), ("The VM used 601.0 s.", figure), ("Digest `%s`." % digest, figure),
                               ("Digest `%s`." % digest.upper(), figure), ("About 94 lines.", figure),
                               ("The pid was 1392669.", figure), ("The guest rover-8.0.7-v1 was not used.", name),
                               ("Its schema is loadwise-lwfc-policy-push/2.", name), ("See release/rc4.", name),
                               ("See results/lwfc-dev-guest smoke-2.", run), ("And control-1.", run),
                               ("The set started twice.", word), ("Three shifts ran.", word), ("Both ran.", word),
                               ("The first run.", word), ("A single policy.", word), ("Half of them.", word)):
            changes = check.resummed(self.tree, {check.FOLDER + "/README.md": (readme + "\n" + added + "\n").encode("utf-8")})
            failures = check.run_checks(self.tree.changed(changes)).failures
            self.assertEqual(sorted({kind for kind in (figure, name, run, word) for line in failures if kind in line}),
                             [flagged] if flagged else [], (added, failures))
            self.assertEqual([line for line in failures if not any(kind in line for kind in (figure, name, run, word))], [],
                             added)

    def test_every_claim_is_in_the_readme(self):
        folder = check.Folder(self.tree)
        rendered = check.claims(check.gather(folder, self.tree, self.manifest))
        readme = (FOLDER / "README.md").read_text(encoding="utf-8")
        self.assertGreaterEqual(len(rendered), 45)
        for name, claim, error in rendered:
            self.assertIsNone(error, name)
            self.assertIn(claim, readme, name)
        claims = dict((name, claim) for name, claim, _ in rendered)
        # the statements the review found wrong, as the records now render them
        self.assertIn("all three deployed the QNX build that results/lwfc/plan.json registered for those runs", claims["shared"])
        self.assertEqual(claims["floor-texts"], "Its receipt-bound texts are `lwfc.secpol`, `lwfc-single.secpol` and "
                                                "`default-permissive.secpol`")
        self.assertTrue(claims["jailroot"].startswith("none of them names `network/jailroot`"), claims["jailroot"])
        self.assertIn("`START` line and the `READY` line of each of its six children", claims["snapshot-when"])
        self.assertIn("no `controller/super.ndjson` of the three runs holds a `READY` line of `lwfc_super`", claims["super-ready"])
        self.assertIn("without `lwfc-gw-socket.secpol`), io-sock refused lwfc_gw `network/jailroot` (smoke-1)", claims["smoke-1"])
        self.assertIn("the untyped root shell of smoke-2 read `/dev/lwfc/fleet` (`exit=0`)", claims["smoke-2"])

    def test_a_refit_alone_changes_nothing_the_check_sees(self):
        """refitted() with no edit passes, so a negative case built on it fails only because of its own edit."""
        for item in self.manifest["runs"]:
            changes = check.refitted(self.tree, item["run"])
            self.assertEqual(check.run_checks(self.tree.changed(changes)).failures, [], item["run"])

    def test_the_manifest_names_the_folders(self):
        m = self.manifest
        self.assertEqual((m["schema"], m["label"]), (check.SCHEMA, check.LABEL))
        self.assertEqual(check.LABEL, "demonstration, development pilot under a security policy, not registered")
        self.assertIs(m["guest"]["has_address"], False)
        self.assertEqual(sorted(item["run"] for item in m["runs"]), sorted(p.name for p in (FOLDER / "runs").iterdir()))
        self.assertEqual([p.name for p in (FOLDER / "push").iterdir()], [Path(m["push"]["record"]).name])
        self.assertEqual(sorted(p.name for p in FOLDER.iterdir()),
                         [".gitattributes", "README.md", "SHA256SUMS", "manifest.json", "push", "runs"])
        self.assertEqual((FOLDER / ".gitattributes").read_text(encoding="utf-8").split()[-4:], ["*", "-text", "*.gz", "binary"])
        for item in m["runs"]:  # policy_shift.py's arguments: the run's shift and fault case, and the pushed policy's id
            self.assertEqual(item["argv"], check.expected_argv(item, m["push"]["policy_id"]))
            self.assertIn(item["argv"][item["argv"].index("--shift") + 1], (
                "tests/lwfc/shift_smoke.json", "results/lwfc/shift-a.json", "results/lwfc/shift-f.json"))

    def test_each_type_snapshot_lists_exactly_the_lwfc_processes(self):
        """The rows of pidin's lines are lwfc_super's START pid and the first SPAWN of each role, and nothing else: the
        README's counts of rows are then counts of the LWFC processes."""
        for item in self.manifest["runs"]:
            folder = FOLDER / "runs" / item["run"]
            policy = json.loads((folder / "policy.json").read_text(encoding="utf-8"))
            lines = [json.loads(row)["line"] for row in (folder / "controller/super.ndjson").read_text(encoding="utf-8").splitlines()]
            spawned = check.first_spawns(dev_guest.lwfc_lines("\n".join(lines)))
            wanted = [("lwfc_super", policy["pids"]["start_pid"])] + [(role, spawned[role]) for role in check.contract.ROLES]
            self.assertIsNone(check.snapshot_problem(policy["types"]["lines"], wanted), item["run"])
            table, other = check.snapshot_table(policy["types"]["lines"])
            self.assertEqual((len(table), other, {kind for _, kind, _ in table}), (7, 0, {"lwfc_t"}), item["run"])
            for extra in (" 4000000 -                tmp/x/lwfc_traffic", " 4000001 lwfc_probe_t     proc/boot/cat",
                          policy["types"]["lines"][1], "not a pidin row"):
                self.assertIsNotNone(check.snapshot_problem(policy["types"]["lines"] + [extra], wanted), extra)

    def test_each_run_folder_is_run_shift_output_and_policy_json(self):
        for item in self.manifest["runs"]:
            folder = FOLDER / "runs" / item["run"]
            receipt = json.loads((folder / "run.json").read_text(encoding="utf-8"))
            present = sorted(p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file())
            self.assertEqual(present, sorted(list(receipt["files_sha256"]) + ["check.json", "policy.json", "run.json"]))
            self.assertEqual(recheck.intact(folder), ["policy.json is not listed in run.json files_sha256"],
                             "only policy_shift.py's record is outside run.json's list")
            self.assertEqual((receipt["purpose"], receipt["mode"]), (check.PILOT_PURPOSE, check.MODE))

    def test_no_file_of_this_work_names_an_address_or_key(self):
        files = [p for p in FOLDER.rglob("*") if p.is_file()] + [ROOT / "runtime/lwfc/check_policy_shifts.py", Path(__file__)]
        for path in files:
            data = path.read_bytes()
            text = (gzip.decompress(data) if path.suffix == ".gz" else data).decode("utf-8", "replace")
            self.assertFalse(guest_mod.has_address(text), path)
            self.assertIsNone(check.EMAIL.search(text), path)
            self.assertIsNone(dev_guest.LINK_LAYER.search(text), path)
            self.assertIsNone(check.WORKSTATION_PATH.search(text.encode("utf-8")), path)
            self.assertIsNone(dev_guest.FINGERPRINT.search(text), path)
            self.assertIsNone(dev_guest.KEY.search(text), path)
            self.assertNotIn(b"\r", data if path.suffix != ".gz" else gzip.decompress(data), path)


class JournalRows(unittest.TestCase):
    def test_a_journal_line_keeps_its_checksum_and_shifts_its_time(self):
        row = "LWJ1 1 28126 W BOOT 1 0 *49e1b5a1"
        self.assertEqual(check.journal_row(row, lambda fields: None), row)
        later = check.journal_row(row, check.later(1))
        self.assertEqual(later.split(" ")[:3], ["LWJ1", "1", "28127"])
        body = later[:later.rfind(" *")]
        self.assertEqual(later[-8:], "%08x" % check_lwfc.fnv1a(body.encode("ascii")))


class FaultCase(unittest.TestCase):
    def test_the_fault_case_is_read_as_run_shift_reads_it(self):
        raw = (ROOT / check.FAULTS).read_bytes()
        for case in json.loads(raw)["cases"]:
            self.assertEqual(check.fault_case(raw, case["id"]), run_shift.load_fault(case["id"]))
        self.assertIsNone(check.fault_case(raw, "no-such-case"))


class Assess(unittest.TestCase):
    """The re-check's comparison of a copy's check.json with the committed one, without a build or the folder."""

    CORE = {"include/lwfc/core.hpp": "a" * 64, "include/lwfc/types.hpp": "b" * 64}

    def setUp(self):
        self.recorded = {"verdict": "PASS", "checked_utc": "2026-12-02T06:14:08Z", "run_status": "completed",
                         "checks": {"orders": {"ok": True, "done": 1, "orders": 1},
                                    "replay": {"ok": True, "compared": 3037, "mismatches": 0, "result": "MATCH",
                                               "executable": "build/lwfc-host/lwfc_host.exe", "executable_sha256": "1" * 64,
                                               "provenance": {"ok": True, "core_files": 2, "differing": []}}}}
        self.rechecked = copy.deepcopy(self.recorded)
        self.rechecked["checked_utc"] = "2026-12-02T07:00:00Z"
        self.rechecked["checks"]["replay"].update(executable="build/lwfc-host-8a62ad5/lwfc_host", executable_sha256="2" * 64)
        self.host = {"output_sha256": {"lwfc_host": "2" * 64}, "source_sha256_lf": dict(self.CORE, **{"runtime/lwfc/lwfc_host.cpp": "c" * 64})}
        self.tmp = tempfile.TemporaryDirectory()
        self.retained = Path(self.tmp.name)
        (self.retained / "controller").mkdir()
        self.write_receipt(self.CORE)

    def tearDown(self):
        self.tmp.cleanup()

    def write_receipt(self, core):
        source = dict(core, **{"include/lwfc/qnx/qnx.hpp": "d" * 64, "runtime/lwfc/lwfc_gw.cpp": "e" * 64})
        (self.retained / "controller" / "qnx-build.json").write_text(json.dumps({"source_sha256_lf": source}), encoding="utf-8")

    def assess(self):
        return check.assess(self.recorded, self.rechecked, self.retained, self.host)

    def test_only_the_allowed_fields_may_differ(self):
        problems, explained = self.assess()
        self.assertEqual(problems, [])
        self.assertEqual(sorted(path for path, _, _, _ in explained),
                         ["checked_utc", "checks.replay.executable", "checks.replay.executable_sha256"])
        self.assertTrue(all(path in recheck.LEGITIMATE for path, _, _, _ in explained))

    def test_a_number_that_differs_is_rejected(self):
        self.rechecked["checks"]["replay"]["compared"] = 3036
        self.assertIn("checks.replay.compared: recorded 3037, re-check 3036", self.assess()[0])

    def test_a_field_on_one_side_only_is_rejected(self):
        self.rechecked["checks"]["orders"]["unresolved"] = []
        self.assertIn("checks.orders.unresolved: recorded (absent), re-check []", self.assess()[0])

    def test_a_failing_copy_is_rejected_even_when_recorded(self):
        for doc in (self.recorded, self.rechecked):
            doc["verdict"] = "FAIL"
            doc["checks"]["orders"]["ok"] = False
        problems = self.assess()[0]
        self.assertTrue(problems[0].startswith("verdict FAIL, recorded FAIL"), problems)
        self.assertIn("failing checks checks.orders; recorded checks.orders", problems)

    def test_a_replay_build_that_its_receipt_does_not_record_is_rejected(self):
        self.host["output_sha256"]["lwfc_host"] = "3" * 64
        self.assertIn("the replay executable build/lwfc-host-8a62ad5/lwfc_host is not the one the replay build's "
                      "build.json records", self.assess()[0])

    def test_a_replay_build_of_another_core_is_rejected(self):
        self.write_receipt(dict(self.CORE, **{"include/lwfc/core.hpp": "f" * 64}))
        self.assertIn("the replay build's core differs from the run's build receipt: include/lwfc/core.hpp", self.assess()[0])

    def test_failed_provenance_is_rejected(self):
        self.rechecked["checks"]["replay"]["provenance"]["ok"] = False
        problems = self.assess()[0]
        self.assertIn("replay provenance: the replay build's core is not the one the run's controller was built from", problems)


class Recheck(unittest.TestCase):
    @needs_folder
    def test_without_the_build_it_fails_and_names_the_command(self):
        missing = "build/lwfc-host-not-built-by-this-test"
        self.assertFalse((ROOT / missing).exists())
        saved = check_lwfc.HOST_BUILD
        for function in (check.recheck_all, check.recheck_negatives):
            code, out = quietly(function, missing)
            self.assertEqual(code, 1)
            self.assertIn("RECHECK FAIL: %s/build.json is missing; build it with python runtime/lwfc/build_lwfc.py "
                          "--replay-core results/lwfc/replay-cores/8a62ad5" % missing, out)
            self.assertIs(check_lwfc.HOST_BUILD, saved)
        self.assertFalse((ROOT / missing).exists())

    def test_a_build_outside_the_checkout_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp, self.assertRaises(SystemExit):
            check.build_folder(tmp)

    @needs_build
    def test_the_smoke_run_is_rechecked_as_recorded(self):
        smoke = next(p.name for p in (FOLDER / "runs").iterdir() if "smoke" in p.name)
        before = snapshot(FOLDER, ROOT / "results/lwfc")
        saved = check_lwfc.HOST_BUILD
        lines = []
        self.assertEqual(check.recheck_all(check.HOST_BUILD, runs=[smoke], say=lines.append), 0, "\n".join(lines))
        self.assertIn("RECHECK PASS %s: PASS as recorded, every check and number equal; 3 fields differ, each explained" % smoke,
                      lines)
        self.assertIs(check_lwfc.HOST_BUILD, saved)
        self.assertEqual(snapshot(FOLDER, ROOT / "results/lwfc"), before)

    @needs_build
    def test_tampered_copies_are_rejected(self):
        smoke = next(p.name for p in (FOLDER / "runs").iterdir() if "smoke" in p.name)
        lines = []
        self.assertEqual(check.recheck_negatives(check.HOST_BUILD, runs=[smoke], say=lines.append), 0, "\n".join(lines))
        self.assertIn("recheck negative: every tampered copy was rejected", lines)
        self.assertTrue([line for line in lines if line.startswith("ok   a journal decision changed, run.json's digests made "
                                                                     "to fit: verdict FAIL, recorded PASS")], lines)
        self.assertTrue([line for line in lines if line.startswith("ok   a committed check.json the copy does not reproduce: "
                                                                     "checks.wire_vs_journal.compared: recorded")], lines)
        self.assertTrue([line for line in lines if line.startswith("ok   a journal decision 1 ms later, run.json's digests made "
                                                                     "to fit: verdict FAIL, recorded PASS")], lines)
        # where the replay stops binding the journal, as the README says: its times as such
        self.assertTrue([line for line in lines if line.startswith(
            "ok   every journal line 1 ms later, run.json's digests made to fit: the re-check reproduces check.json") and
            "--check rejects it: %s: policy.json: it names run.json SHA-256" % smoke in line], lines)


if __name__ == "__main__":
    unittest.main()
