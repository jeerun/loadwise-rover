"""Offline regression checks on intentionally corrupted copies of a real native run."""
import csv
import gzip
import json
from pathlib import Path
import shutil
import tempfile
import unittest

from isaac_bridge.audit import DEFAULT_PROOF, audit, rows


class AuditEvidence(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.folder = Path(self.temp.name)/"native"
        shutil.copytree(Path(__file__).resolve().parents[1]/"results/isaac-feasibility/native-2ms", self.folder)

    def test_original_receipt(self):
        self.assertEqual(audit(self.folder)["positive_target_samples_joined"], 125)

    def test_different_guest_artifact(self):
        proof = json.loads(DEFAULT_PROOF.read_bytes())
        proof["guest_roundtrip_sha256"]["route_governord"] = "0"*64
        changed = self.folder/"wrong-proof.json"
        changed.write_text(json.dumps(proof))
        with self.assertRaisesRegex(ValueError, "target proof"):
            audit(self.folder, changed)

    def test_command_from_different_observation(self):
        records = rows(self.folder/"trace.csv")
        next(row for row in records if float(row["wheel_torque_Nm"]) > .9 and int(row["source_sample"]) > 0)["source_sample"] = "1"
        self.rewrite_trace(records)
        with self.assertRaisesRegex(ValueError, "source-state"):
            audit(self.folder)

    def rewrite_trace(self, records):
        with gzip.open(self.folder/"trace.csv.gz", "wt", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=records[0])
            writer.writeheader()
            writer.writerows(records)

    def test_forged_braking_torque_with_zero_approved_speed(self):
        records = rows(self.folder/"trace.csv")
        row = next(r for r in records if r["reason"] == "CLEAR" and float(r["target_mps"]) == 0 and
                   float(r["wheel_torque_Nm"]) < -1)
        row["wheel_torque_Nm"] = "9999"
        self.rewrite_trace(records)
        with self.assertRaisesRegex(ValueError, "torque"):
            audit(self.folder)

    def test_nonfinite_torque(self):
        records = rows(self.folder/"trace.csv")
        records[70]["wheel_torque_Nm"] = "NaN"
        self.rewrite_trace(records)
        with self.assertRaisesRegex(ValueError, "Non-finite"):
            audit(self.folder)

    def test_fallback_applies_forward_thrust(self):
        records = rows(self.folder/"trace.csv")
        first_expired = next(r for r in records if r["reason"] == "HOST_EXPIRED")
        first_expired.update(wheel_torque_Nm="1",forward_mps="0.5")
        self.rewrite_trace(records)
        with self.assertRaisesRegex(ValueError, "Host fallback"):
            audit(self.folder)

    def test_wrong_mass_tensor(self):
        receipt = self.folder/"report.json"
        report = json.loads(receipt.read_bytes())
        report["instantiated_link_inertias"][0][0][5] *= -1
        receipt.write_text(json.dumps(report))
        with self.assertRaisesRegex(ValueError, "aggregate"):
            audit(self.folder)

    def test_stage_not_from_this_run(self):
        receipt = self.folder/"report.json"
        report = json.loads(receipt.read_bytes())
        report["stage_sha256"] = "f"*64
        receipt.write_text(json.dumps(report))
        with self.assertRaisesRegex(ValueError, "Stage digest"):
            audit(self.folder)


if __name__ == "__main__":
    unittest.main()
