"""Test receipt correlation using synthetic, temporary metadata; no target is contacted."""
import copy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from operator_ui import target_records as records


class ReceiptChecks(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.suite = self.root / "session"
        self.dock = self.suite / "dock"
        self.dock.mkdir(parents=True)
        self.identity = dict(system="QNX", release="8.0.0", machine="x86pc", processor="x86_64")
        self.mission = dict(run_id="unit-suite", mode="external", scenario="mission", trace="trace.csv",
                            completed=True, checks={"unit_check":True}, final_clearance_m=0.32)
        (self.dock/"trace.csv").write_bytes(b"unit fixture,not a measurement\n")
        self.write(self.dock/"integration.json", self.mission)
        self.binary = hashlib.sha256(b"unit bytes").hexdigest()
        steps = [dict(step=k, exit=0, observations_match=True, stdout="synthetic unit output") for k in
                 ("hello","legacy_decisions","lw1_checks","lw2_checks","route_and_steering",
                  "reply_after_receive","receiver_supervision")]
        steps.extend([dict(step="dock_ready",exit=0,stdout="READY 4321 unit-suite qnx-pulse governor=1 receiver=2"),
                      dict(step="external_dock",exit=0)])
        self.proof = dict(schema="loadwise-target-proof/1", status="passed", native_suite="passed", steps=steps,
                          started_utc="2000-01-01T00:00:00Z", run_id="unit-suite", guest_identity=self.identity,
                          expected_arch="x86_64", build_revision_declared="d"*40,
                          local_bundle_sha256={"governord":self.binary,"route_governord":self.binary},
                          guest_roundtrip_sha256={"governord":self.binary,"route_governord":self.binary},
                          dock=dict(native_governord_sha256=self.binary, checks=self.mission["checks"],
                                    final_clearance_m=self.mission["final_clearance_m"],
                                    sha256={n:records.sha256(self.dock/n) for n in ("trace.csv","integration.json")}))
        self.write(self.suite/"proof.json", self.proof)

    def write(self, path, data):
        path.write_text(json.dumps(data), encoding="utf-8")

    def test_dock_changed_trace_and_incomplete_session(self):
        valid = records.plant_proof(self.root,self.dock,self.mission)
        self.assertEqual(valid["trial"], "dock")
        self.assertEqual(valid["receiver_pid"], 2)
        (self.dock/"trace.csv").write_bytes(b"changed")
        self.assertIsNone(records.plant_proof(self.root,self.dock,self.mission))
        partial = dict(self.proof, status="failed", failure="unit failure")
        self.write(self.suite/"proof.json", partial)
        self.assertEqual(records.session_cards(self.root)[0]["failure"], "unit failure")
        self.assertIsNone(records.plant_proof(self.root,self.dock,self.mission))

    def test_dock_requires_own_session_and_two_processes(self):
        for key, value in (("run_id","other"), ("mode","host-loopback")):
            self.assertIsNone(records.plant_proof(self.root,self.dock,dict(self.mission,**{key:value})))
        p = copy.deepcopy(self.proof)
        p["steps"][-2]["stdout"] = "READY 4321 unit-suite qnx-pulse governor=1 receiver=1"
        self.write(self.suite/"proof.json", p)
        self.assertIsNone(records.plant_proof(self.root,self.dock,self.mission))

    def test_route_requires_exact_capture_trace_binary_and_suite(self):
        route = self.root/"route"
        route.mkdir()
        for n in ("trace.csv", "world.sdf", "packets.csv.gz"):
            (route/n).write_bytes(n.encode())
        run = dict(execution="external-target", run_id="unit-route",profile="raised_offset",policy="adaptive",
                   scenario="mission", trace="trace.csv", world_sha256=records.sha256(route/"world.sdf"),
                   wire_capture={"file":"packets.csv.gz","omitted":0,"sha256":records.sha256(route/"packets.csv.gz")})
        self.write(route/"mission.json",run)
        r = {k:run[k] for k in ("run_id","profile","policy","scenario")}
        r.update(schema="loadwise-native-route/1", protocol="LW2", status="passed", port=4321,
                 governor_pid=10,receiver_pid=20, ready_line="READY 4321 unit-route qnx-pulse governor=10 receiver=20",
                 proof_sha256=records.sha256(self.suite/"proof.json"), proof_run_id=self.proof["run_id"],
                 build_revision_declared=self.proof["build_revision_declared"], guest_identity=self.identity,
                 route_governord_sha256=self.binary, mission_sha256=records.sha256(route/"mission.json"),
                 trace_sha256=records.sha256(route/"trace.csv"), wire_sha256=run["wire_capture"]["sha256"],
                 guest_binary_verified_this_trial=True, world_sha256=run["world_sha256"],
                 packet_audit=dict(run_id=run["run_id"],complete_stream=True,captured_stream_sha256_matches=True,
                                   mismatched_sample_ticks=[],positive_target_samples_joined=1,received_commands=1))
        self.write(route/"native.json",r)
        self.assertEqual(records.route_proof(self.root,route,run)["run_id"], "unit-route")
        for k in ("proof_run_id","proof_sha256","route_governord_sha256","mission_sha256","trace_sha256","wire_sha256"):
            self.write(route/"native.json",dict(r,**{k:"mismatch"}))
            self.assertIsNone(records.route_proof(self.root,route,run), k)


if __name__ == "__main__":
    unittest.main()
