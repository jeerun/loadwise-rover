"""The Factory Control page states for each group of linked sources only what the exporter compared, and refuses otherwise.

These tests build the page from the registered run that operator_ui/export_factory_control.py replays (RUN). They read
the committed run folders and plan.json and write nothing.

  python -m unittest -v operator_ui.test_export_factory_control
"""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from operator_ui import export_factory_control as fc


class SourceClaims(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.payload, _ = fc.build(fc.RUN)

    def test_each_group_is_stated_as_compared(self):
        run = self.payload["run"]
        self.assertTrue(run["registered"])
        groups = {row["path"]: row["group"] for row in self.payload["sources"]}
        self.assertEqual(groups["runtime/lwfc/lwfc_traffic.cpp"], "build")
        self.assertEqual(groups["include/lwfc/traffic.hpp"], "build")
        self.assertEqual(groups["runtime/lwfc/run_shift.py"], "run")
        self.assertEqual(groups["results/lwfc/plan.json"], "plan")
        self.assertEqual(groups["operator_ui/export_factory_control.py"], "tree")
        note = run["registered_build"]["claims"]["note"]
        for claim in ("Programs and headers: identical to the registered build, release/rc2 8a62ad5", "Host scripts: as run",
                      "plan.json: as registered", "Page tools and notes: this tree"):
            self.assertIn(claim, note)
        self.assertNotIn("tree at the registered build", note)
        # Batch 2 ran the runner with the host-clock record; batch 1 ran the copy before it.
        runner = next(row for row in self.payload["sources"] if row["path"] == fc.RUNNER)
        self.assertEqual(runner["after_registration"], {"commit": "20e7fbd", "earlier_batch": 1})
        self.assertIn("run_shift.py includes 20e7fbd", note)

    def test_a_host_script_that_differs_from_run_json_is_refused(self):
        plant = (fc.ROOT / "runtime/lwfc/plant.py").read_bytes().replace(b"\r\n", b"\n")
        real = fc.sha256
        with mock.patch.object(fc, "sha256", lambda data: "0" * 64 if data == plant else real(data)):
            with self.assertRaisesRegex(ValueError, "differs from run.json"):
                fc.build(fc.RUN)

    def test_a_program_that_differs_from_the_build_receipt_is_refused(self):
        program = (fc.ROOT / "runtime/lwfc/lwfc_gw.cpp").read_bytes().replace(b"\r\n", b"\n")
        real = fc.sha256
        with mock.patch.object(fc, "sha256", lambda data: "0" * 64 if data == program else real(data)):
            with self.assertRaisesRegex(ValueError, "differs from the build receipt"):
                fc.build(fc.RUN)

    def test_a_plan_that_binds_another_shift_is_refused(self):
        plan = json.loads(fc.PLAN.read_bytes())
        plan["registered_sha256"]["results/lwfc/shift-a.json"] = hashlib.sha256(b"another shift").hexdigest()
        with tempfile.TemporaryDirectory() as folder:
            changed = Path(folder) / "plan.json"
            changed.write_text(json.dumps(plan), encoding="utf-8")
            with mock.patch.object(fc, "PLAN", changed):
                with self.assertRaisesRegex(ValueError, "plan.json does not hold the registration"):
                    fc.build(fc.RUN)


if __name__ == "__main__":
    unittest.main()
