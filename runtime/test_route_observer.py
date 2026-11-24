"""Regression checks against the recorded external observer's attribution boundaries."""
import csv
import json
from pathlib import Path
import shutil
import tempfile
import unittest

from runtime.check_route_observer import ROOT, decisions, probe_rows, producer_loss_outcome, verify


class RouteObserverTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name) / "mission"
        shutil.copytree(ROOT / "results/qnx-route-observer/trials/mission", self.folder)
        self.receipt = json.loads((self.folder / "receipt.json").read_bytes())

    def change_csv(self, name, mutate):
        path = self.folder / name
        with path.open(newline="") as f:
            rows = list(csv.DictReader(f))
        mutate(rows)
        with path.open("w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=rows[0])
            writer.writeheader()
            writer.writerows(rows)

    def test_permission_failure_cannot_confirm_termination(self):
        self.change_csv("threads.csv", lambda rows: rows[-1].update(status_errno="13"))
        with self.assertRaisesRegex(ValueError, "access failure"):
            probe_rows(self.folder, self.receipt)

    def test_unrelated_thread_cannot_supply_cpu(self):
        self.change_csv("threads.csv", lambda rows: rows[0].update(pid=str(self.receipt["receiver_pid"])))
        with self.assertRaisesRegex(ValueError, "PID"):
            probe_rows(self.folder, self.receipt)

    def test_mismatched_command_rejected_independent_of_digests(self):
        self.change_csv("trace.csv", lambda rows: next(r for r in rows if r["reason"] == "TURN").update(target_mps="9.1"))
        mission = json.loads((self.folder / "mission.json").read_bytes())
        with self.assertRaisesRegex(ValueError, "Applied sample"):
            decisions(self.folder, mission, self.receipt)

    def test_replaced_governor_cannot_inherit_proof(self):
        self.receipt["route_governord_sha256"] = "0" * 64
        (self.folder / "receipt.json").write_text(json.dumps(self.receipt))
        with self.assertRaisesRegex(ValueError, "provenance"):
            verify(self.folder)

    def test_false_docking_with_matching_summary_flags_is_rejected(self):
        mission = json.loads((self.folder / "mission.json").read_bytes())
        mission["terminal"]["clearance_m"] = .7
        self.change_csv("trace.csv", lambda rows: rows[-1].update(clearance_m=".7"))
        with self.assertRaisesRegex(ValueError, "docking window"):
            decisions(self.folder, mission, self.receipt)

    def test_fault_time_and_braking_must_match_continuing_plant(self):
        folder = ROOT / "results/qnx-route-observer/trials/producer-loss"
        receipt = json.loads((folder / "receipt.json").read_bytes())
        mission = json.loads((folder / "mission.json").read_bytes())
        with (folder / "trace.csv").open(newline="") as stream:
            rows = list(csv.DictReader(stream))
        with self.subTest("expiry before the request"):
            altered = dict(mission, host_expiry_s=mission["termination"][0]["host_elapsed_s"] - .1)
            with self.assertRaisesRegex(ValueError, "expiry outside"):
                producer_loss_outcome(rows, altered, receipt)
        with self.subTest("resumed controller near the end"):
            altered = [*rows[:-2], dict(rows[-2], reason="DOCK", lease_remaining_ms="25"), rows[-1]]
            with self.assertRaisesRegex(ValueError, "retain authority"):
                producer_loss_outcome(altered, mission, receipt)
        with self.subTest("unsettled rover"):
            altered = [*rows[:-6], dict(rows[-6], speed_mps=".095"), *rows[-5:]]
            with self.assertRaisesRegex(ValueError, "sustained stop"):
                producer_loss_outcome(altered, mission, receipt)
