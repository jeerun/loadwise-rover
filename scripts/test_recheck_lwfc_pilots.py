"""The acceptance rule of scripts/recheck_lwfc_pilots.py on constructed checker results (no build, no guest)."""
import copy
import hashlib
import json
from pathlib import Path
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


if __name__ == "__main__":
    unittest.main()
