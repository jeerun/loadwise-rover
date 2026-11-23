"""Run a continuous factory pickup, carry disturbance and two-wheel recovery in Gazebo."""
import argparse
import gzip
import hashlib
import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from gazebo_bridge.crossing_contacts import ContactRecorder
from gazebo_bridge.forklift_trial import gz, pose_vector
from gazebo_bridge.leveling_trial import joint_handle
from gazebo_bridge.mission import math7
from gazebo_bridge.righting_trial import bound, up_vector
from gazebo_bridge.scout_combined_model import combined_world, hinge_effort, righting_plan
from gazebo_bridge.scout_combined_flush import combined_world_flush_trim
from gazebo_bridge.scout_floor_live import stream_fixture
from gazebo_bridge.scout_handling_live import FactoryHands
from gazebo_bridge.scout_live import LINKS, Physics, json_bytes, replace_json
from scripts.provenance import source_sha256
from sim.scout_floor_handling import PLAN as FACTORY_PLAN
from sim.scout_hands import BASE
from sim.scout_scale import PlatformScale

STUDY = ROOT/"results/scout-combined/plan.json"
SOURCES = ("gazebo_bridge/combined_recovery_trial.py", "gazebo_bridge/scout_combined_model.py",
           "gazebo_bridge/scout_live.py", "gazebo_bridge/scout_handling_live.py", "gazebo_bridge/scout_floor_live.py",
           "gazebo_bridge/scout_place_trial.py", "gazebo_bridge/balance_trial.py", "gazebo_bridge/righting_trial.py",
           "sim/scout_floor_handling.py", "sim/scout_scale.py", "sim/scout_righting.py")


class CombinedPhysics(Physics):
    def __init__(self, path, dt, policy, study, log):
        self.sdf = path.read_bytes()
        self.policy, self.study, self.log = policy, study, log
        self.lever = righting_plan()
        self.chassis = json.loads(BASE.read_bytes())["geometry"]
        self.recorder = ContactRecorder()
        self.scale = PlatformScale(9.81)
        self.phase = "handling"
        self.angle = self.anchor = 0.
        self.sign = -1
        self.rest_ticks = self.hold_ticks = 0
        self.events = dict.fromkeys(("settled_s", "wheel_catch_s", "recovered_s"))
        self.zero = math7.Vector3d(0, 0, 0)
        self.pulse = math7.Vector3d(0, study["disturbance"]["torque_world_y_nm"], 0)
        super().__init__(path, dt, "both", json.loads(FACTORY_PLAN.read_bytes()))

    def connect(self, ecm):
        FactoryHands.connect(self, ecm)
        scene = gz.World(gz.world_entity(ecm))
        robot = gz.Model(scene.model_by_name(ecm, "balance_scout"))
        for s in ("left", "right"):
            key = s+"_hinge"
            self.joints[key] = joint_handle(robot, key, ecm)
            self.efforts[key] = 0.

    def during_pulse(self, tick):
        pulse = self.study["disturbance"]
        start = round(pulse["start_s"]/self.step)
        return start <= tick < start + round(pulse["duration_s"]/self.step)

    def update(self, info, ecm):
        super().update(info, ecm)
        if self.error or not self.links:
            return
        try:
            if self.during_pulse(int(info.iterations)-1):
                self.links["body"].add_world_wrench(ecm, self.zero, self.pulse)
            # Like the standalone physical linkage, close the finite hinge-effort servo
            # at the integrator step; all reference changes remain on the 100 Hz tick.
            for s in ("left", "right"):
                key = s+"_hinge"
                joint = self.joints[key]
                q, qd = joint.position(ecm), joint.velocity(ecm)
                if q and qd:
                    self.efforts[key] = self.arm_effort(q[0], qd[0])
                    joint.set_force(ecm, [self.efforts[key]])
        except Exception as exc:
            self.error = exc

    def arm_effort(self, position, rate):
        return hinge_effort(self.angle, position, rate)

    def control(self, t, ecm, measure):
        super().control(t, ecm, True)
        record = self.observation
        tele = record["telemetry"]
        poses = dict(zip(LINKS, record["poses"], strict=True))
        for key, handle in self.links.items():
            if key not in poses:
                poses[key] = pose_vector(handle, ecm)
        record["links"] = list(self.links)
        record["poses"] = [poses[k] for k in self.links]
        body = poses["body"]
        up = up_vector(body)
        pitch = math.atan2(-up[0], up[2])
        angle = math.degrees(pitch)
        shell = (body[2] + up[2]*self.chassis["com_above_axle_m"]
                 - sum(abs(x)*y/2 for x,y in zip(up, self.chassis["body_size_m"])))
        pad = min(poses[s+"_lever"][2]+self.lever["geometry"]["arm_length_m"]*up_vector(poses[s+"_lever"])[2]
                  - self.lever["geometry"]["tip_radius_m"] for s in ("left", "right"))
        wheel_gap = max(abs(poses[s][2]-self.chassis["wheel_radius_m"]) for s in ("left","right"))
        q = [self.joints[s+"_hinge"].position(ecm)[0] for s in ("left","right")]
        omega = tele["pitch_rate_radps"]
        speed, x = tele["axle_vx_mps"], tele["axle_x_m"]
        g = self.lever["gate"]
        servo = self.lever["servo"]
        dt = self.study["control_s"]
        if t >= self.study["disturbance"]["start_s"] and self.phase == "handling":
            self.phase = "fall"
        if self.phase == "fall":
            resting = abs(angle)>=g["fallen_deg"] and abs(omega)<=g["rest_rate_radps"] and shell<=g["rest_gap_m"]
            self.rest_ticks = self.rest_ticks+1 if resting else 0
            if self.rest_ticks >= math.ceil(g["rest_dwell_s"]/dt)+1:
                self.events["settled_s"] = t
                self.anchor = x
                self.sign = 1 if angle>=0 else -1
                self.phase = "deploy" if self.policy=="lever" else "wheel_only"
        if self.phase == "deploy":
            self.angle = self.sign*min(servo["angle_limit_rad"],abs(self.angle)+dt*servo["swing_rate_radps"])
            if self.sign*angle <= servo["catch_deg"]:
                self.events["wheel_catch_s"] = t
                self.phase, self.anchor = "wheel_catch", x
        if self.phase in ("wheel_catch", "recovered"):
            self.angle = self.sign*max(0.,abs(self.angle)-dt*servo["retract_rate_radps"])
        if self.phase != "handling":
            wheel = 0.
            if self.phase in ("wheel_catch","wheel_only","recovered"):
                wheel = bound(-sum(k*v for k,v in zip(self.gain,(x-self.anchor,speed,pitch,omega)))/2,self.limit)
            for s in ("left","right"):
                self.efforts[s+"_drive"] = wheel
                tele[s+"_torque_nm"] = wheel
            upright = (abs(angle)<=g["upright_deg"] and abs(speed)<=g["stop_mps"] and max(map(abs,q))<=g["folded_rad"]
                       and shell>=g["body_clearance_m"] and pad>=g["pad_clearance_m"] and wheel_gap<=g["tire_gap_abs_m"])
            self.hold_ticks = self.hold_ticks+1 if upright and self.events["settled_s"] is not None else 0
            if self.hold_ticks >= math.ceil(g["hold_s"]/dt)+1 and self.events["recovered_s"] is None:
                self.events["recovered_s"] = t
                self.phase = "recovered"
            record["phase"] = self.phase
        tele.update(pitch_deg=angle, shell_gap_m=shell, lever_tip_gap_m=pad, wheel_gap_abs_m=wheel_gap,
                    axle_y_m=(poses["left"][1]+poses["right"][1])/2, recovery_anchor_m=self.anchor,
                    hinge_target_rad=self.angle, pulse_torque_y_nm=self.pulse.y() if self.during_pulse(round(t/self.step)) else 0.)
        for s, pos in zip(("left","right"), q):
            rate = self.joints[s+"_hinge"].velocity(ecm)[0]
            tele[s+"_hinge_rad"] = pos
            tele[s+"_hinge_nm"] = self.arm_effort(pos, rate)
        tele.update(self.scale.update(self.recorder, t))
        self.log.write(json_bytes(record))
        if not measure:
            self.observation = None


def run(out, policy, step, paused, trim):
    study = json.loads(STUDY.read_bytes())
    constructor = combined_world_flush_trim if trim == "recessed" else combined_world
    world = constructor(step, mass_g=study["mass_g"])
    high_log = None
    worker = None

    def build(path):
        nonlocal worker, high_log
        high_log = gzip.open(out/"control.ndjson.gz", "xb")
        worker = CombinedPhysics(path, step, policy, study, high_log)
        return worker

    try:
        stream_fixture(out, "combined-"+policy, step, paused, study["horizon_s"], world, build)
    finally:
        if high_log is not None:
            high_log.close()
        if worker is not None:
            contact = worker.recorder.finish(out)
            summaries = {}
            for event in contact.pop("contacts"):
                if not event["points"]:
                    continue
                key = " / ".join(sorted(event[k]["name"] for k in ("collision1","collision2")))
                val = summaries.setdefault(key, dict(first_s=event["sim_s"], last_s=event["sim_s"], records=0))
                val["records"]+=1
                val["first_s"] = min(val["first_s"], event["sim_s"])
                val["last_s"] = max(val["last_s"], event["sim_s"])
            contact["pairs"] = summaries
            replace_json(out/"contacts.json", contact)
            receipt = json.loads((out/"receipt.json").read_bytes())
            replace_json(out/"scale.json", worker.scale.report())
            # Preserve raw live frames independently; a portable archive needs no running server.
            (out/"frames.ndjson.gz").write_bytes(gzip.compress((out/"frames.ndjson").read_bytes(), mtime=0))
            files = ("world.sdf","geometry.json","control.ndjson.gz","frames.ndjson.gz",
                     "contacts.json","contact-packets.json.gz","receipt.json","scale.json")
            companion = dict(schema="factory-combined-recovery/1", session_id=receipt["session_id"], mode=policy,
                             step_s=step,mass_g=study["mass_g"], status=receipt["status"], events=worker.events,
                             trim=trim, trim_registration_sha256_lf=source_sha256(STUDY.with_name("recessed-trim.json")) if trim=="recessed" else None,
                             source_sha256_lf={f:source_sha256(ROOT/f) for f in (*SOURCES,"gazebo_bridge/scout_combined_flush.py")},
                             plan_sha256_lf=source_sha256(STUDY),
                             artifact_sha256={f:hashlib.sha256((out/f).read_bytes()).hexdigest() for f in files})
            replace_json(out/"combined.json", companion)
            print(json.dumps({"mode":policy,"step_s":step,"events":worker.events,"packets":contact["message_count"]}),flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("--mode", choices=("lever","wheels"), default="lever")
    cli.add_argument("--step",type=float,choices=(.001,.002),default=.001)
    cli.add_argument("--trim",choices=("recessed","original"),default="recessed")
    cli.add_argument("--start-paused",action="store_true")
    args=cli.parse_args()
    run(args.out,args.mode,args.step,args.start_paused,args.trim)
