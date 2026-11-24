"""Regression checks against the recorded external observer's attribution boundaries."""
import csv
import json
from pathlib import Path
import shutil
import tempfile
import unittest

from runtime.check_route_observer import ROOT, decisions, probe_rows, verify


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
