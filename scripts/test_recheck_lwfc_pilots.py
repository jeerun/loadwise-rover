"""The acceptance rules of scripts/recheck_lwfc_pilots.py on constructed checker results (no build, no guest), and
the retained registered runs and frozen core they rely on."""
from collections import Counter
import contextlib
import copy
import gzip
import hashlib
import io
import json
from pathlib import Path
import re
import tempfile
import unittest

if __package__:
    from . import recheck_lwfc_pilots as recheck
else:
    import recheck_lwfc_pilots as recheck

SHIFT = "results/lwfc/shift-f.json"
FAULTS = "e5" * 32


def dump(path, record):
    path.parent.mkdir(parents=True, exist_ok=True)
    data = (json.dumps(record, indent=2) + "\n").encode()
    path.write_bytes(data)
    return hashlib.sha256(data).hexdigest()


class Assess(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.root, self.copy, self.retained = base / "root", base / "copy", base / "retained"
        body = {"schema": "loadwise-lwfc-shift/1", "id": "shift-f", "duration_s": 180, "operator": [{"at_ms": 1000, "line": "ORDER F01 a b case"}]}
        self.current = dict(body, title="Fault base shift", status="Draft, to be registered.")
        self.old = dict(body, title="Fault base shift", status="Registered before the first guest run.")
        dump(self.root / SHIFT, self.current)
        self.old_digest = dump(self.copy / "shift.json", self.old)
        dump(self.retained / "shift.json", self.old)
        self.plan = {"registered_sha256": {SHIFT: "ab" * 32, "results/lwfc/faults.json": FAULTS},
                     "superseded_draft_sha256": {SHIFT: [self.old_digest]}}
        registration = dict(shift=SHIFT, shift_sha256=self.old_digest, duration_s=180, registered_duration_s=180,
                            faults_sha256=FAULTS)
        self.result = {"verdict": "FAIL", "run_status": "completed",
                       "checks": {"registration": dict(registration, ok=False), "leases": {"ok": True}, "replay": {"ok": True}}}
        dump(self.retained / "check.json", {"verdict": "PASS", "checks": {"registration": dict(registration, ok=True)}})

    def tearDown(self):
        self.tmp.cleanup()

    def assess(self, result=None, plan=None):
        return recheck.assess(result or self.result, self.copy, self.retained, plan or self.plan, self.root)

    def test_checker_pass_is_accepted(self):
        result = copy.deepcopy(self.result)
        result["verdict"] = "PASS"
        self.assertEqual(self.assess(result), (True, "checker PASS", []))

    def test_superseded_wording_is_accepted_and_named(self):
        accepted, how, problems = self.assess()
        self.assertTrue(accepted, problems)
        self.assertIn("superseded draft", how)
        self.assertIn(self.old_digest[:12], how)

    def test_another_failing_check_is_rejected(self):
        result = copy.deepcopy(self.result)
        result["checks"]["replay"]["ok"] = False
        accepted, _, problems = self.assess(result)
        self.assertFalse(accepted)
        self.assertIn("failed checks: registration, replay", problems)

    def test_incomplete_run_is_rejected(self):
        result = copy.deepcopy(self.result)
        result["run_status"] = "aborted"
        self.assertFalse(self.assess(result)[0])

    def test_unlisted_digest_is_rejected(self):
        plan = copy.deepcopy(self.plan)
        plan["superseded_draft_sha256"][SHIFT] = ["cd" * 32]
        accepted, _, problems = self.assess(plan=plan)
        self.assertFalse(accepted)
        self.assertTrue(any("not a superseded draft" in p for p in problems))

    def test_content_change_beyond_wording_is_rejected(self):
        changed = dict(self.current, duration_s=170)
        dump(self.root / SHIFT, changed)
        accepted, _, problems = self.assess()
        self.assertFalse(accepted)
        self.assertTrue(any("beyond its title and status" in p for p in problems))

    def test_copy_with_other_bytes_is_rejected(self):
        dump(self.copy / "shift.json", dict(self.old, status="edited"))
        accepted, _, problems = self.assess()
        self.assertFalse(accepted)
        self.assertTrue(any("does not have the digest" in p for p in problems))

    def test_shortened_run_and_other_fault_matrix_are_rejected(self):
        result = copy.deepcopy(self.result)
        result["checks"]["registration"].update(duration_s=60, faults_sha256="71" * 32)
        accepted, _, problems = self.assess(result)
        self.assertFalse(accepted)
        self.assertTrue(any("shortened run" in p for p in problems))
        self.assertTrue(any("faults.json digest" in p for p in problems))

    def test_retained_failure_is_rejected(self):
        dump(self.retained / "check.json", {"verdict": "FAIL", "checks": {"registration": {"shift_sha256": self.old_digest}}})
        accepted, _, problems = self.assess()
        self.assertFalse(accepted)
        self.assertIn("the retained check.json verdict is FAIL", problems)

    def test_repository_plan_lists_the_pilot_digests(self):
        """Every retained pilot of shift-a or shift-f ran either the bound draft or a listed superseded draft."""
        plan = recheck.read_json(recheck.ROOT / recheck.PLAN)
        pilots = recheck.ROOT / recheck.PILOTS
        seen = set()
        for shift in sorted(pilots.glob("dev-*/shift.json")):
            sid = recheck.read_json(shift).get("id")
            if sid not in ("shift-a", "shift-f"):
                continue
            path = f"results/lwfc/{sid}.json"
            digest = recheck.sha256(shift)
            allowed = [plan["registered_sha256"][path]] + plan.get("superseded_draft_sha256", {}).get(path, [])
            self.assertIn(digest, allowed, shift.parent.name)
            current = recheck.read_json(recheck.ROOT / path)
            self.assertEqual(recheck.without_wording(recheck.read_json(shift)), recheck.without_wording(current), shift.parent.name)
            seen.add(sid)
        self.assertEqual(seen, {"shift-a", "shift-f"})


REGISTERED_UTC = "2026-12-01T12:02:11Z"
LEASES = "checks.fault.expect.leases_expire_within_ms"
CORE = {"include/lwfc/core.hpp": "c0" * 32, "include/lwfc/traffic.hpp": "7a" * 32}
EXE = hashlib.sha256(b"replay tool").hexdigest()
ELFS = ("lwfc_super", "lwfc_traffic", "lwfc_cell", "lwfc_gw", "lwfc_statusd")
REGISTRATION_FAILED = "registration: the check failed (shift or fault digest, duration, start or build)"


def host_build(folder):
    """The receipt of a replay build of CORE, as build_lwfc.py --replay-core writes it."""
    dump(Path(folder) / "build.json", {"source_sha256_lf": dict(CORE, **{"runtime/lwfc/lwfc_host.cpp": "55" * 32}),
                                       "output_sha256": {"lwfc_host": EXE}})


def registered_run(folder, recorded):
    """A registered run folder as the runner writes it (build receipt, fetched guest journal, slog2 text and run.json
    with their digests) with its recorded check.json. Returns a plan.json that registers its build."""
    folder = Path(folder)
    receipt = dump(folder / "controller/qnx-build.json",
                   {"source_sha256_lf": dict(CORE, **{"include/lwfc/qnx/qnx.hpp": "99" * 32, "runtime/lwfc/lwfc_gw.cpp": "98" * 32})})
    journal = b"LWJ1 1 0 W BOOT 1 0 *00000000\n"
    (folder / "controller/guest").mkdir(parents=True)
    (folder / "controller/guest/traffic.journal.gz").write_bytes(gzip.compress(journal))
    (folder / "controller/slog2info.txt").write_bytes(b"lwfc_traffic READY\n")
    names = ("controller/qnx-build.json", "controller/guest/traffic.journal.gz", "controller/slog2info.txt")
    dump(folder / "run.json", {"purpose": recheck.PURPOSE, "files_sha256": {n: recheck.sha256(folder / n) for n in names}, "controller": {
        "guest_files": {"traffic.journal": {"sha256": hashlib.sha256(journal).hexdigest(), "stored_as": "traffic.journal.gz"}}}})
    dump(folder / "check.json", recorded)
    return {"registered_utc": REGISTERED_UTC, "registered_build": {"build_receipt_sha256": receipt, "elf_sha256": {b: "e1" * 32 for b in ELFS}}}


def recorded_gw_kill():
    """A recorded check.json shaped like batch-1 gw-kill's: FAIL on the lease-expiry measure alone."""
    return {
        "verdict": "FAIL", "run_status": "completed", "checked_utc": "2026-12-01T12:28:35Z",
        "checks": {
            "registration": {"purpose": recheck.PURPOSE, "bound_by_plan_digest": True, "plan_registered_utc": REGISTERED_UTC,
                             "started_after_registration": True, "registered_build": {"ok": True, "binaries": 5, "differing": []}, "ok": True},
            "fault": {"id": "gw-kill", "expect": {
                "leases_expire_within_ms": {"ok": False, "measured_ms": 894.0, "limit_ms": 500, "replies_after_kill_before_ready": 5},
                "re_paired_within_ms": {"ok": True, "measured_ms": 594.0, "limit_ms": 5000}}, "ok": False},
            "replay": {"result": "MATCH", "executable": "build/lwfc-host/lwfc_host.exe", "executable_sha256": "9f" * 32, "ok": True,
                       "provenance": {"ok": True, "controller": "QNX build receipt (controller/qnx-build.json)", "core_files": 2, "differing": []}}}}


def recheck_of(recorded):
    """The same check made again: only the checker's run time and the replay build's path and digest differ."""
    doc = copy.deepcopy(recorded)
    doc["checked_utc"] = "2026-12-01T15:00:05Z"
    doc["checks"]["replay"].update(executable="build/lwfc-host-core/lwfc_host", executable_sha256=EXE)
    return doc


class AssessRegistered(unittest.TestCase):
    """A registered run must reproduce its retained check.json: verdict, failing checks and every measured value."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.retained, self.host = base / "results/lwfc/run-1", base / "build/lwfc-host-core"
        self.exe = EXE
        host_build(self.host)
        self.recorded = recorded_gw_kill()
        self.plan = registered_run(self.retained, self.recorded)
        self.rechecked = self.recheck_of(self.recorded)

    def tearDown(self):
        self.tmp.cleanup()

    def record(self, doc):
        dump(self.retained / "check.json", doc)

    def recheck_of(self, recorded):
        return recheck_of(recorded)

    def passing(self, doc):
        doc = copy.deepcopy(doc)
        doc["verdict"] = "PASS"
        doc["checks"]["fault"]["ok"] = True
        doc["checks"]["fault"]["expect"]["leases_expire_within_ms"].update(ok=True, measured_ms=291.584, replies_after_kill_before_ready=0)
        return doc

    def assess(self, rechecked=None, plan=None):
        return recheck.assess_registered(rechecked or self.rechecked, self.retained, plan or self.plan, self.host)

    def rejected(self, rechecked=None, plan=None):
        accepted, how, problems, _ = self.assess(rechecked, plan)
        self.assertFalse(accepted, how)
        self.assertEqual(how, "FAIL")
        return problems

    def test_recorded_failure_reproduced_is_accepted_as_recorded(self):
        accepted, how, problems, explained = self.assess()
        self.assertTrue(accepted, problems)
        self.assertTrue(how.startswith(f"FAIL as recorded, failing checks.fault, {LEASES};"), how)
        self.assertEqual({e[0] for e in explained}, set(recheck.LEGITIMATE))
        self.assertEqual(recheck.failing_measures(self.rechecked),
                         [f"{LEASES}: measured_ms 894.0, limit_ms 500, replies_after_kill_before_ready 5"])

    def test_recorded_pass_reproduced_is_accepted(self):
        self.record(self.passing(self.recorded))
        accepted, how, problems, explained = self.assess(self.recheck_of(self.passing(self.recorded)))
        self.assertTrue(accepted, problems)
        self.assertTrue(how.startswith("PASS as recorded;"), how)
        self.assertEqual(len(explained), 3)

    def test_legitimate_field_left_equal_is_not_listed(self):
        same = copy.deepcopy(self.recorded)
        same["checks"]["replay"]["executable_sha256"] = self.exe
        self.record(same)
        accepted, _, problems, explained = self.assess(self.recheck_of(same))
        self.assertTrue(accepted, problems)
        self.assertEqual([e[0] for e in explained], ["checked_utc", "checks.replay.executable"])

    def test_run_that_newly_passes_is_rejected(self):
        problems = self.rejected(self.recheck_of(self.passing(self.recorded)))
        self.assertIn("verdict PASS, recorded FAIL: the registered run newly passes", problems)
        self.assertIn(f"failing checks none; recorded checks.fault, {LEASES}", problems)

    def test_run_that_newly_fails_is_rejected(self):
        self.record(self.passing(self.recorded))
        problems = self.rejected()
        self.assertIn("verdict FAIL, recorded PASS: the registered run newly fails", problems)

    def test_other_failing_checks_are_rejected(self):
        doc = copy.deepcopy(self.rechecked)
        doc["checks"]["fault"]["expect"]["leases_expire_within_ms"]["ok"] = True
        doc["checks"]["fault"]["expect"]["re_paired_within_ms"]["ok"] = False
        problems = self.rejected(doc)
        self.assertIn(f"failing checks checks.fault, checks.fault.expect.re_paired_within_ms; recorded checks.fault, {LEASES}", problems)

    def test_changed_measured_value_is_rejected(self):
        for key, value, text in (("measured_ms", 893.999, "893.999"), ("replies_after_kill_before_ready", 4, "4"), ("measured_ms", 894, "894")):
            doc = copy.deepcopy(self.rechecked)
            doc["checks"]["fault"]["expect"]["leases_expire_within_ms"][key] = value
            problems = self.rejected(doc)
            recorded = json.dumps(self.recorded["checks"]["fault"]["expect"]["leases_expire_within_ms"][key])
            self.assertIn(f"{LEASES}.{key}: recorded {recorded}, re-check {text}", problems)

    def test_missing_or_new_field_is_rejected(self):
        doc = copy.deepcopy(self.rechecked)
        del doc["checks"]["fault"]["expect"]["leases_expire_within_ms"]["limit_ms"]
        doc["checks"]["fault"]["expect"]["leases_expire_within_ms"]["fleet_at_rest_ms"] = 152985.0
        doc["checks"]["replay"]["provenance"]["differing"] = ["include/lwfc/core.hpp"]
        problems = self.rejected(doc)
        self.assertIn(f"{LEASES}.limit_ms: recorded 500, re-check (absent)", problems)
        self.assertIn(f"{LEASES}.fleet_at_rest_ms: recorded (absent), re-check 152985.0", problems)
        self.assertIn('checks.replay.provenance.differing[0]: recorded (absent), re-check "include/lwfc/core.hpp"', problems)
        self.assertIn("checks.replay.provenance.differing: recorded [], re-check (absent)", problems)

    def test_registration_must_pass_even_as_recorded(self):
        cases = (({"started_after_registration": False, "ok": False}, "did not start after"),
                 ({"registered_build": {"ok": False, "binaries": 5, "differing": ["lwfc_traffic"]}, "ok": False}, "not the 5 of plan.json registered_build"),
                 ({"purpose": "guest development pilot (not registered evidence)"}, "is not 'registered guest run'"),
                 ({"shift": "tests/lwfc/shift_smoke.json", "bound_by_plan_digest": False}, "tests/lwfc/shift_smoke.json is not a shift plan.json binds"))
        for change, text in cases:
            doc = copy.deepcopy(self.recorded)
            doc["checks"]["registration"].update(change)
            self.record(doc)
            problems = self.rejected(self.recheck_of(doc))
            self.assertTrue(any(text in p for p in problems), (text, problems))
        self.record(self.recorded)
        problems = self.rejected(plan=dict(self.plan, registered_utc=None))
        self.assertTrue(any("plan.json has None" in p for p in problems), problems)

    def test_replay_build_must_be_the_one_its_receipt_records(self):
        doc = copy.deepcopy(self.rechecked)
        doc["checks"]["replay"]["executable_sha256"] = "00" * 32
        self.assertTrue(any("is not the one lwfc-host-core/build.json records" in p for p in self.rejected(doc)))

    def test_host_core_must_be_the_registered_build_receipts(self):
        receipt = recheck.read_json(self.host / "build.json")
        receipt["source_sha256_lf"]["include/lwfc/traffic.hpp"] = "7b" * 32
        dump(self.host / "build.json", receipt)
        self.assertIn("the host build's core differs from the registered build receipt's: include/lwfc/traffic.hpp", self.rejected())
        plan = copy.deepcopy(self.plan)
        plan["registered_build"]["build_receipt_sha256"] = "1a" * 32
        self.assertIn("controller/qnx-build.json is not the build receipt plan.json registered_build names", self.rejected(plan=plan))
        doc = copy.deepcopy(self.rechecked)
        doc["checks"]["replay"]["provenance"]["ok"] = False
        self.assertTrue(any(p.startswith("replay provenance:") for p in self.rejected(doc)))

    def test_retained_files_must_match_run_json(self):
        (self.retained / "controller/guest/traffic.journal.gz").write_bytes(gzip.compress(b"LWJ1 1 0 W BOOT 2 0 *00000000\n"))
        (self.retained / "controller/extra.txt").write_text("added later\n", encoding="utf-8")
        problems = self.rejected()
        self.assertIn("controller/guest/traffic.journal.gz does not match run.json files_sha256", problems)
        self.assertIn("controller/guest/traffic.journal.gz does not hold the guest's traffic.journal as run.json records it", problems)
        self.assertIn("controller/extra.txt is not listed in run.json files_sha256", problems)

    def test_recorded_registration_failure_alone_is_rejected(self):
        """A recorded check that failed registration only on a digest or the duration, with every registration flag the
        rule reads still true: reproducing it exactly must not make it acceptable."""
        for change in ({"shift_sha256": "5e" * 32}, {"faults_sha256": "71" * 32}, {"duration_s": 60, "registered_duration_s": 180}):
            doc = copy.deepcopy(self.recorded)
            doc["checks"]["registration"].update(change, ok=False)
            self.record(doc)
            self.assertEqual(self.rejected(self.recheck_of(doc)), [REGISTRATION_FAILED], change)

    def test_missing_retained_file_is_rejected(self):
        (self.retained / "controller/slog2info.txt").unlink()
        self.assertEqual(self.rejected(), ["controller/slog2info.txt is listed in run.json files_sha256 but missing"])

    def test_no_retained_check_is_rejected(self):
        (self.retained / "check.json").unlink()
        self.assertEqual(self.rejected(), ["the registered run has no retained check.json"])

    def test_differences_keep_empty_containers_and_json_types(self):
        self.assertEqual(recheck.differences({"a": [], "b": {}, "c": 1}, {"c": 1}), [("a", "[]", None), ("b", "{}", None)])
        self.assertEqual(recheck.differences({"a": 5}, {"a": 5.0}), [("a", "5", "5.0")])
        self.assertEqual(recheck.differences({"a": 1}, {"a": True}), [("a", "1", "true")])
        self.assertEqual(recheck.differences({"a": [1, {"b": None}]}, {"a": [1, {"b": None}]}), [])


class MainRegistered(unittest.TestCase):
    """main() --registered in a temporary repository with a stand-in for runtime/lwfc/check_lwfc.py: the guards that act
    across runs (--require-all, the registration negatives, retained folders left unchanged, the folder kind)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.lwfc = self.root / recheck.REGISTERED
        for run in ("run-1", "run-2"):
            plan = registered_run(self.lwfc / run, recorded_gw_kill())
        dump(self.root / recheck.PLAN, plan)
        host_build(self.root / "build/lwfc-host-core")
        self.cases = [{"case": "an altered journal decision", "ok": True, "failed_checks": ["wire_vs_journal", "replay"]}]
        self.cases += [{"case": case, "ok": True, "failed_checks": ["registration"]} for case in recheck.REGISTRATION_NEGATIVES]
        self.writes_retained = False
        test = self

        class Checker:
            """The parts of check_lwfc.py that main() uses. check() checks the copy again; with writes_retained it
            also writes check.json into the retained folder, as checking the retained folder itself would."""
            HOST_BUILD = None

            @staticmethod
            def check(folder):
                doc = recheck_of(recheck.read_json(folder / "check.json"))
                dump(folder / "check.json", doc)
                if test.writes_retained:
                    dump(test.lwfc / folder.name / "check.json", doc)
                return doc

            @staticmethod
            def summary_text(result):
                return f"LWFC CHECK {result['verdict']}"

            @staticmethod
            def negative(folder):
                return copy.deepcopy(test.cases)

        self.checker = Checker

    def tearDown(self):
        self.tmp.cleanup()

    def main(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = recheck.main(["--registered", "--host-build", "build/lwfc-host-core", *args], root=self.root, checker=self.checker)
        return code, out.getvalue()

    def test_reproduced_runs_pass_every_guard(self):
        code, out = self.main("--require-all", "run-1", "run-2", "--negative", "run-1")
        self.assertEqual(code, 0, out)
        for line in ("RECHECK PASS run-1: FAIL as recorded", "RECHECK PASS run-2: FAIL as recorded",
                     "NEGATIVE PASS run-1: 3 of 3 tampered copies rejected", "REQUIRE-ALL PASS: 2 of 2 registered run folders",
                     "RETAINED PASS: 2 of 2 retained folders unchanged", "2 registered runs re-checked, 1 negative sets, 0 failed"):
            self.assertIn(line, out)
        self.assertNotEqual((self.root / recheck.OUT_REGISTERED / "run-1/check.json").read_bytes(),
                            (self.lwfc / "run-1/check.json").read_bytes())  # the copy was checked, not the retained folder

    def test_require_all_rejects_an_unnamed_registered_folder(self):
        code, out = self.main("--require-all", "run-1")
        self.assertEqual(code, 1, out)
        self.assertIn("RECHECK PASS run-1", out)
        self.assertIn("REQUIRE-ALL FAIL: 1 of 2 registered run folders in results/lwfc/ named; not named: run-2", out)

    def test_negatives_without_the_registration_cases_fail(self):
        self.cases = self.cases[:1]
        code, out = self.main("run-1", "--negative", "run-1")
        self.assertEqual(code, 1, out)
        self.assertIn("NEGATIVE FAIL run-1: 1 of 1 tampered copies rejected; registration cases missing: "
                      + ", ".join(recheck.REGISTRATION_NEGATIVES), out)

    def test_tampered_copy_that_is_not_rejected_fails(self):
        self.cases[0] = dict(self.cases[0], ok=False, failed_checks=[])
        code, out = self.main("run-1", "--negative", "run-1")
        self.assertEqual(code, 1, out)
        self.assertIn("NEGATIVE FAIL run-1: 2 of 3 tampered copies rejected", out)
        self.assertIn("1 negative sets, 1 failed", out)

    def test_negative_set_without_cases_fails(self):
        self.cases = []
        code, out = self.main("run-1", "--negative", "run-1")
        self.assertEqual(code, 1, out)
        self.assertIn("NEGATIVE FAIL run-1: 0 of 0 tampered copies rejected", out)

    def test_negative_run_that_was_not_rechecked_fails(self):
        code, out = self.main("run-1", "--negative", "run-2")
        self.assertEqual(code, 1, out)
        self.assertIn("NEGATIVE FAIL run-2: re-check it first (name it among the runs)", out)
        self.assertIn("1 failed", out)

    def test_retained_file_changed_during_the_recheck_fails(self):
        """The overwritten check.json then equals the re-check, so the run itself is accepted: only the comparison
        of the retained folder's digests before and after catches it."""
        self.writes_retained = True
        code, out = self.main("run-1")
        self.assertEqual(code, 1, out)
        self.assertIn("RECHECK PASS run-1: FAIL as recorded", out)
        self.assertIn("RETAINED FAIL: 0 of 1 retained folders unchanged by the re-check; changed: run-1", out)

    def test_folder_that_is_not_a_registered_run_is_refused(self):
        receipt = recheck.read_json(self.lwfc / "run-2/run.json")
        dump(self.lwfc / "run-2/run.json", dict(receipt, purpose="guest development pilot (not registered evidence)"))
        code, out = self.main("run-1", "run-2")
        self.assertEqual(code, 1, out)
        self.assertIn("RECHECK FAIL run-2: not a registered run folder (run.json purpose 'registered guest run')", out)


def lf_sha256(path):
    return hashlib.sha256(Path(path).read_bytes().replace(b"\r\n", b"\n")).hexdigest()


class RegisteredRuns(unittest.TestCase):
    """The 18 retained registered runs and the frozen copy of the core that replays them."""

    def setUp(self):
        self.plan = recheck.read_json(recheck.ROOT / recheck.PLAN)
        self.runs = recheck.registered_runs()

    def test_eighteen_registered_runs_as_recorded(self):
        """shift-a and each fault case of plan.json twice (two batches), each intact and with its recorded verdict."""
        kinds = Counter(re.fullmatch(r"shift-(a|f-.+)-20261201t\d{6}z", r).group(1) for r in self.runs)
        cases = next(r["cases"] for r in self.plan["runs"] if r["id"] == "faults")
        self.assertEqual(kinds, Counter({"a": 2, **{"f-" + c: 2 for c in cases}}))
        for run in self.runs:
            folder = recheck.ROOT / recheck.REGISTERED / run
            check = recheck.read_json(folder / "check.json")
            self.assertGreater(recheck.read_json(folder / "run.json")["started_utc"], self.plan["registered_utc"], run)
            self.assertEqual(recheck.intact(folder), [], run)
            if run == "shift-f-gw-kill-20261201t122530z":
                self.assertEqual(check["verdict"], "FAIL")
                self.assertEqual(recheck.failing_checks(check), ["checks.fault", LEASES])
                self.assertEqual(recheck.failing_measures(check), [f"{LEASES}: measured_ms 894.0, limit_ms 500, "
                                                                   "replies_after_kill_before_ready 5, fleet_at_rest_ms 152985.0"])
            else:
                self.assertEqual((check["verdict"], recheck.failing_checks(check)), ("PASS", []), run)

    def test_frozen_core_is_the_registered_builds(self):
        frozen = recheck.ROOT / "results/lwfc/replay-cores/8a62ad5/lwfc"
        copies = {"include/lwfc/" + p.name: lf_sha256(p) for p in sorted(frozen.iterdir()) if p.is_file()}
        self.assertEqual(len(copies), 10)
        for run in self.runs:
            folder = recheck.ROOT / recheck.REGISTERED / run
            receipt = folder / "controller/qnx-build.json"
            self.assertEqual(recheck.sha256(receipt), self.plan["registered_build"]["build_receipt_sha256"], run)
            self.assertEqual(recheck.core_digests(recheck.read_json(receipt)["source_sha256_lf"]), copies, run)
            controller = recheck.read_json(folder / "run.json")["controller"]
            self.assertEqual(recheck.core_digests(controller["core_sources_sha256_lf"]), copies, run)


if __name__ == "__main__":
    unittest.main()
