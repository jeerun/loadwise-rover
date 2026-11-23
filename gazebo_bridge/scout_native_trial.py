"""Repeat the loaded fall and recovery with each wheel torque and lever reference issued by a native scout governor."""
import gzip
import hashlib
import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from gazebo_bridge.combined_recovery_trial import SOURCES, STUDY, CombinedPhysics
from gazebo_bridge.righting_trial import up_vector
from gazebo_bridge.scout_combined_flush import combined_world_flush_trim
from gazebo_bridge.scout_floor_live import stream_fixture
from gazebo_bridge.scout_live import json_bytes, replace_json
from runtime.check_scout_qnx import bits, registered_config
from scripts.provenance import source_sha256

NATIVE_SOURCES = ("gazebo_bridge/scout_native_trial.py", "gazebo_bridge/scout_combined_flush.py", "runtime/check_scout_qnx.py")
PRODUCER = "QNX scout governor issues wheel torque and lever reference at 100 Hz; host measures, schedules travel and servos hands and hinges"
EVENTS = ("settled_s", "wheel_catch_s", "recovered_s")


class Tap:
    """Hold the one record that the unmodified host law writes on a control tick."""

    def __init__(self):
        self.pending = None

    def write(self, data):
        if self.pending is not None:
            raise RuntimeError("The previous host record was not consumed")
        self.pending = data

    def take(self):
        data, self.pending = self.pending, None
        if data is None:
            raise RuntimeError("The host law wrote no record on this control tick")
        return json.loads(data)


class NativeCombinedPhysics(CombinedPhysics):
    """The registered host law still runs on every tick as a shadow. The native reply is what reaches the joints."""

    def __init__(self, path, dt, policy, study, log, session):
        self.native_log, self.session, self.tap = log, session, Tap()
        self.native_ticks = self.bitwise_equal = 0
        super().__init__(path, dt, policy, study, self.tap)
        gate, servo = self.lever["gate"], self.lever["servo"]
        held = [*self.gain, self.limit, study["control_s"], study["disturbance"]["start_s"], gate["fallen_deg"], gate["rest_rate_radps"],
                gate["rest_gap_m"], gate["rest_dwell_s"], gate["upright_deg"], gate["stop_mps"], gate["folded_rad"],
                gate["body_clearance_m"], gate["pad_clearance_m"], gate["tire_gap_abs_m"], gate["hold_s"],
                servo["angle_limit_rad"], servo["swing_rate_radps"], servo["catch_deg"], servo["retract_rate_radps"]]
        self.config = registered_config()
        if [bits(v) for v in self.config] != [bits(v) for v in held]:
            raise ValueError("The registered scout configuration differs from the numbers the host law holds")
        session.configure(policy, self.config)

    def control(self, t, ecm, measure):
        # The same reading that Physics.control takes for the travel and handling torque.
        euler = self.links["body"].world_pose(ecm).rot().pitch()
        super().control(t, ecm, measure)
        record = self.tap.take()
        tele = record["telemetry"]
        up = up_vector(dict(zip(record["links"], record["poses"], strict=True))["body"])
        pitch = math.atan2(-up[0], up[2])
        tick = round(t/self.study["control_s"])
        reply = self.session.decide(tick, (t, tele["axle_x_m"], tele["axle_vx_mps"], euler, tele["pitch_rate_radps"],
                                           tele["target_x_m"], tele["target_vx_mps"], pitch, tele["shell_gap_m"],
                                           tele["lever_tip_gap_m"], tele["wheel_gap_abs_m"], tele["left_hinge_rad"],
                                           tele["right_hinge_rad"]))
        shadow = dict(wheel_torque_nm=tele["left_torque_nm"], hinge_target_rad=tele["hinge_target_rad"],
                      anchor_m=tele["recovery_anchor_m"], phase=self.phase, **self.events)
        if tele["left_torque_nm"] != tele["right_torque_nm"] or any(reply[k] != shadow[k] for k in shadow):
            raise RuntimeError(f"The native reply differs from the host law at control tick {tick}")
        self.bitwise_equal += all(bits(reply[k]) == bits(shadow[k]) for k in ("wheel_torque_nm", "hinge_target_rad", "anchor_m"))
        self.efforts["left_drive"] = self.efforts["right_drive"] = reply["wheel_torque_nm"]
        self.angle = reply["hinge_target_rad"]
        self.native_ticks += 1
        record["native"] = dict(tick=tick, pitch_euler_rad=euler, pitch_rad=pitch, wheel_torque_nm=reply["wheel_torque_nm"],
                                hinge_target_rad=reply["hinge_target_rad"], phase=reply["phase"])
        self.native_log.write(json_bytes(record))


def run_native(out, policy, step, session):
    """One continuous Gazebo world. Returns the companion record, also on failure."""
    study = json.loads(STUDY.read_bytes())
    world = combined_world_flush_trim(step, mass_g=study["mass_g"])
    log = worker = None
    companion = None

    def build(path):
        nonlocal worker, log
        log = gzip.open(out/"control.ndjson.gz", "xb")
        worker = NativeCombinedPhysics(path, step, policy, study, log, session)
        return worker

    try:
        stream_fixture(out, "combined-"+policy, step, False, study["horizon_s"], world, build)
    finally:
        if log is not None:
            log.close()
        if worker is not None and (out/"frames.ndjson").is_file():
            contact = worker.recorder.finish(out)
            summaries = {}
            for event in contact.pop("contacts"):
                if not event["points"]:
                    continue
                key = " / ".join(sorted(event[k]["name"] for k in ("collision1", "collision2")))
                val = summaries.setdefault(key, dict(first_s=event["sim_s"], last_s=event["sim_s"], records=0))
                val["records"] += 1
                val["first_s"] = min(val["first_s"], event["sim_s"])
                val["last_s"] = max(val["last_s"], event["sim_s"])
            contact["pairs"] = summaries
            replace_json(out/"contacts.json", contact)
            receipt = json.loads((out/"receipt.json").read_bytes())
            # stream_fixture labels every run "host 100 Hz". State who decided in this one.
            receipt["producer"] = PRODUCER
            replace_json(out/"receipt.json", receipt)
            replace_json(out/"scale.json", worker.scale.report())
            (out/"frames.ndjson.gz").write_bytes(gzip.compress((out/"frames.ndjson").read_bytes(), mtime=0))
            files = ("world.sdf", "geometry.json", "control.ndjson.gz", "frames.ndjson.gz", "contacts.json",
                     "contact-packets.json.gz", "receipt.json", "scale.json")
            companion = dict(schema="factory-combined-recovery-native/1", session_id=receipt["session_id"], mode=policy,
                             step_s=step, mass_g=study["mass_g"], status=receipt["status"], events=worker.events,
                             trim="recessed", decision_producer=PRODUCER, native_ticks=worker.native_ticks,
                             bitwise_equal_ticks=worker.bitwise_equal,
                             trim_registration_sha256_lf=source_sha256(STUDY.with_name("recessed-trim.json")),
                             source_sha256_lf={f: source_sha256(ROOT/f) for f in (*SOURCES, *NATIVE_SOURCES)},
                             plan_sha256_lf=source_sha256(STUDY),
                             artifact_sha256={f: hashlib.sha256((out/f).read_bytes()).hexdigest() for f in files})
            replace_json(out/"combined.json", companion)
            (out/"frames.ndjson").unlink()
            (out/"latest.json").unlink(missing_ok=True)
    return companion
