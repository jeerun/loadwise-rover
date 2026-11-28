"""CI: build the LWFC host core, run a short shift against the HOST STAND-IN and check it independently.

The stand-in (build/lwfc-host/lwfc_host) runs the portable LWFC core in one host process on the host clock. This test
exercises the host plant, the runner and the checker end to end; it is never QNX evidence.

  python -m unittest discover -s tests -p test_lwfc_stand_in.py
"""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
SMOKE = "tests/lwfc/shift_smoke.json"


class LwfcStandInShift(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        build = subprocess.run([sys.executable, "runtime/lwfc/build_lwfc.py", "--host"], cwd=ROOT, capture_output=True, text=True, timeout=1200)
        if build.returncode:
            raise AssertionError("host build failed:\n" + build.stdout[-3000:] + build.stderr[-3000:])
        cls.tmp = tempfile.TemporaryDirectory(prefix="lwfc-ci-")
        cls.folder = Path(cls.tmp.name) / "run"
        started = time.monotonic()
        run = subprocess.run([sys.executable, "runtime/lwfc/run_shift.py", "--stand-in", "--shift", SMOKE, "--out", str(cls.folder),
                              "--run-id", "ci-smoke"], cwd=ROOT, capture_output=True, text=True, timeout=300)
        cls.wall_s = time.monotonic() - started
        cls.output = run.stdout + run.stderr
        cls.code = run.returncode
        cls.check = json.loads((cls.folder / "check.json").read_text(encoding="utf-8")) if (cls.folder / "check.json").is_file() else None

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_run_passes_the_independent_check(self):
        self.assertIsNotNone(self.check, self.output)
        self.assertEqual(self.code, 0, self.output)
        self.assertEqual(self.check["verdict"], "PASS", self.output)
        self.assertEqual(self.check["mode"], "host-stand-in")
        self.assertIn("NOT QNX", self.check["label"])

    def test_short_wall_time(self):
        self.assertLess(self.wall_s, 60, "the smoke shift must stay under 60 s of wall time")

    def test_measured_outcomes(self):
        c = self.check["checks"]
        self.assertEqual(c["orders"]["done"], 1)
        self.assertEqual(c["orders"]["detail"][0]["evidence"]["vehicle"], "CV1")
        self.assertGreaterEqual(self.check["counts"]["door_f_crossings"], 1)
        self.assertEqual(c["leases"]["violations"], 0)
        self.assertEqual(c["permits"]["violations"], 0)
        self.assertTrue(c["interlocks"]["ok"])
        self.assertTrue(c["estop"]["ok"])
        self.assertLessEqual(c["estop"]["fleet_at_rest_after_ms"], 1500)
        self.assertEqual(c["forged"]["replies_to_forged_seq"] + c["forged"]["second_replies_to_replayed_seq"], 0)
        self.assertEqual(c["closure"]["violations"], 0)
        self.assertEqual(c["replay"]["result"], "MATCH")
        self.assertEqual(c["replay"]["mismatches"], 0)
        self.assertGreater(c["wire_vs_journal"]["compared"], 100)
        self.assertEqual(c["wire_vs_journal"]["mismatched"], 0)
        self.assertTrue(c["plant_replay"]["ok"], c["plant_replay"])

    def test_tampered_copies_are_rejected(self):
        from runtime.lwfc import check_lwfc
        for case in check_lwfc.negative(self.folder):
            with self.subTest(case=case["case"]):
                self.assertTrue(case["ok"], case)


if __name__ == "__main__":
    unittest.main()
