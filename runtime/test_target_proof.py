"""Offline rejection tests for the native proof recorder. No guest or network is used."""
import argparse
import base64
import ipaddress
import json
import math
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from runtime import target_proof as proof


class TargetProofTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.runner = proof.Proof(argparse.Namespace(
            out=self.folder, guest=ipaddress.IPv4Address("127.0.0.1"), user="offline_fixture",
            arch="x86_64", bundle=self.folder, source_revision="0" * 40, ssh_port=22,
            identity_file=None, known_hosts=None, qnx_ssh_sha2=False, build_log=None, starter_suite=False, dock=False, faults=False))

    def test_ipc_witness_must_match_requested_blocking_state(self):
        row = "received_before_stall=0 send_rc=-1 errno=260 ETIMEDOUT=260 elapsed_ms=101"
        self.assertTrue(proof.stall_ok(row, False))
        self.assertFalse(proof.stall_ok(row, True))
        self.assertFalse(proof.stall_ok(row.replace("errno=260", "errno=4"), False))
        self.assertFalse(proof.stall_ok(row.replace("elapsed_ms=101", "elapsed_ms=3000"), False))

    def test_missing_and_empty_pin_rejected_before_network(self):
        pin = self.folder / "known hosts"
        self.runner.args.known_hosts = pin
        with patch.object(subprocess, "run", side_effect=AssertionError("unexpected subprocess")):
            for empty in (False, True):
                if empty:
                    pin.touch()
                with self.assertRaisesRegex(proof.ProofFailure, "missing_or_empty"):
                    self.runner.configure_trust()

    @unittest.skipUnless(shutil.which("ssh-keygen") and shutil.which("ssh"), "OpenSSH not installed")
    def test_pin_must_match_actual_ip_and_port(self):
        # A format fixture with public bytes only. -F and -G operate entirely offline.
        algorithm = b"ssh-ed25519"
        key = len(algorithm).to_bytes(4, "big") + algorithm + (32).to_bytes(4, "big") + bytes(range(32))
        pin = self.folder / "pin with spaces"
        pin.write_text("[127.0.0.1]:2222 ssh-ed25519 " + base64.b64encode(key).decode() + "\n",
                       encoding="ascii")
        self.runner.args.known_hosts = pin
        with self.assertRaisesRegex(proof.ProofFailure, "validate_supplied_known_hosts_entry"):
            self.runner.configure_trust()
        self.runner.args.ssh_port = 2222
        self.runner.args.qnx_ssh_sha2 = True
        self.runner = proof.Proof(self.runner.args)
        self.runner.configure_trust()
        argv = self.runner.ssh("uname -s")
        configured = subprocess.run([argv[0], "-G", *argv[1:]], check=True, capture_output=True, text=True)
        self.assertIn("userknownhostsfile " + pin.resolve().as_posix(), configured.stdout)
        self.assertIn("globalknownhostsfile none", configured.stdout)
        self.assertIn("ciphers aes256-ctr", configured.stdout)
        self.assertIn("macs hmac-sha2-256-etm@openssh.com", configured.stdout)
        self.assertNotIn(str(pin), (self.folder / "proof.json").read_text())

    def test_windows_binary_rejected_before_any_command(self):
        (self.folder / "hello_qnx").write_bytes(b"MZ" + bytes(62))
        with patch.object(subprocess, "run", side_effect=AssertionError("unexpected subprocess")):
            self.assertFalse(self.runner.run())
        self.assertIn("incorrect_elf_class_or_arch", self.runner.report["failure"])
        self.assertEqual([], self.runner.report["steps"])

    def test_other_system_rejected_before_remote_mutation(self):
        def local_stub(argv, **kwargs):
            if argv[0] == "git":
                answers = {"rev-parse": "0" * 40, "ls-tree": "\n".join(proof.SOURCE), "diff": ""}
                return subprocess.CompletedProcess(argv, 0, answers[argv[1]].encode(), b"")
            self.assertEqual("ssh", argv[0])
            self.assertIn("StrictHostKeyChecking=yes", argv)
            self.assertIn("BatchMode=yes", argv)
            self.assertEqual("uname -s && uname -r && uname -m && uname -p", argv[-1])
            return subprocess.CompletedProcess(argv, 0, b"Linux\n6.0\nx86_64\nx86_64\n", b"")

        with patch.object(proof, "bundle_info", return_value={}), patch.object(subprocess, "run", local_stub):
            self.assertFalse(self.runner.run())
        self.assertEqual(self.runner.report["failure"], "target_os_is_not_verified_qnx")
        receipt = (self.folder / "proof.json").read_text()
        self.assertNotIn("offline_fixture", receipt)
        self.assertNotIn("127.0.0.1", receipt)
        self.assertEqual("guest_identity", json.loads(receipt)["steps"][-1]["step"])

    def test_incompatible_arch_or_release_rejected(self):
        with self.assertRaisesRegex(proof.ProofFailure, "arch_mismatch"):
            proof.trusted_identity("QNX\n8.0.0\nboard\naarch64", "x86_64")
        with self.assertRaisesRegex(proof.ProofFailure, "release"):
            proof.trusted_identity("QNX\n7.1.0\nboard\nx86_64", "x86_64")

    def test_unexpected_host_error_finalizes_receipt_before_propagation(self):
        with patch.object(self.runner, "deploy", side_effect=RuntimeError("private diagnostic")):
            with self.assertRaises(RuntimeError):
                self.runner.run()
        receipt = json.loads((self.folder / "proof.json").read_text())
        self.assertEqual("failed", receipt["status"])
        self.assertEqual("unexpected_host_RuntimeError", receipt["failure"])
        self.assertIn("finished_utc", receipt)
        self.assertNotIn("private diagnostic", str(receipt))

    def test_no_transport_diagnostics_or_login_in_receipt(self):
        fake = subprocess.CompletedProcess(["ssh"], 255, b"", b"offline_fixture@127.0.0.1: Permission denied")
        with patch.object(subprocess, "run", return_value=fake), self.assertRaises(proof.ProofFailure):
            self.runner.launch("guest_identity", self.runner.ssh("uname -s"), output=True)
        step = self.runner.report["steps"][-1]
        self.assertEqual(255, step["exit"])
        self.assertEqual("account_or_file_access_denied", step["transport_error"])
        self.assertNotIn("stderr", step)
        self.assertNotIn("offline_fixture", (self.folder / "proof.json").read_text())

    def test_decision_comparison_rejects_truncated_or_nonfinite_outputs(self):
        self.assertFalse(proof.legacy_ok("0 0 0 0 INVALID"))
        actual = proof.ROUTE_REF.read_text()
        self.assertTrue(proof.route_ok(actual))
        self.assertFalse(proof.route_ok(actual.replace("2.0136671448", "nan")))
        self.assertFalse(proof.route_ok(actual.replace("TURN 0", "TURN 1")))

    def test_clear_tolerates_decimal_roundtrip_but_stops_are_exact(self):
        rows = ["1.2 0 2 4.166666666666666 CLEAR", "0.7 0 0.7 4.166666666666666 LIMIT",
                "0 1 0.7 4.166666666666666 BRAKE", "0 1 0 4.166666666666666 STALE_SENSOR",
                "0 1 0 4.166666666666666 STALE_PLANNER", "0 1 0 0 INVALID"]
        rows[0] = rows[0].replace("1.2", repr(math.nextafter(1.2, math.inf)), 1)
        self.assertTrue(proof.legacy_ok("\n".join(rows)))
        shifted = math.nextafter(math.nextafter(math.nextafter(1.2, math.inf), math.inf), math.inf)
        self.assertFalse(proof.legacy_ok("\n".join(rows).replace(rows[0].split()[0], repr(shifted), 1)))
        rows[2] = rows[2].replace("0 ", "1e-20 ", 1)
        self.assertFalse(proof.legacy_ok("\n".join(rows)))


if __name__ == "__main__":
    unittest.main()
