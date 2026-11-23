"""Pace a fresh fixed-table Gazebo pickup on the host and publish measured frames."""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import secrets
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from gazebo_bridge.balance_trial import gains
from gazebo_bridge.forklift_trial import clamp, gz, pose_vector
from gazebo_bridge.hands_trial import half_z
from gazebo_bridge.leveling_trial import joint_handle
from gazebo_bridge.scout_place_trial import targets
from scripts.provenance import source_sha256
from sim.scout_hands import BASE
from sim.scout_live_scene import scene_from_sdf
from sim.scout_place import HANDS, ORDER, PLAN, make_world


LINKS = (*ORDER, "trim", "floor")
EXTERNAL = {"specimen": ("specimen", "sample"), "source": ("source_table", "surface"),
            "receiver": ("receiving_table", "surface"), "floor": ("floor", "surface")}
DISPLAY_HZ = 25


def json_bytes(value):
    return (json.dumps(value, allow_nan=False, separators=(",", ":")) + "\n").encode()


def replace_json(file, obj):
    temporary = file.with_suffix(".pending")
    temporary.write_bytes(json_bytes(obj))
    # A short-lived Windows reader can still have the destination open.
    for attempt in range(10):
        try:
            os.replace(temporary, file)
            return
        except PermissionError:
            if attempt == 9:
                raise
            time.sleep(.005)


class Physics:
    def __init__(self, sdf, step, case, plan):
        self.step, self.case, self.plan = step, case, plan
        hand_plan = json.loads(HANDS.read_bytes())
        self.hands = hand_plan["hands"]
        self.specimen_size = hand_plan["specimen"]["size_m"]
        balance = json.loads(BASE.read_bytes())
        self.gain = gains(balance)
        self.limit = balance["controller"]["per_wheel_torque_limit_nm"]
        self.control_stride = round(plan["control_period_s"] / step)
        self.links, self.joints, self.efforts = {}, {}, {}
        self.observation, self.error, self.last_tick = None, None, -1
        self.sample_tick = None
        self.fixture = gz.TestFixture(str(sdf.resolve()))
        self.fixture.on_pre_update(self.update)
        self.fixture.finalize()
        self.server = self.fixture.server()

    def connect(self, ecm):
        world = gz.World(gz.world_entity(ecm))
        for key in LINKS:
            model_name, link_name = EXTERNAL.get(key, ("balance_scout", key))
            model = gz.Model(world.model_by_name(ecm, model_name))
            self.links[key] = gz.Link(model.link_by_name(ecm, link_name))
            if key in ("body", "left", "right", "specimen"):
                self.links[key].enable_velocity_checks(ecm)
        rover = gz.Model(world.model_by_name(ecm, "balance_scout"))
        keys = ["left_drive", "right_drive"] + [axis + "_" + side for side in ("l", "r")
                                                  for axis in ("raise", "extend", "close")]
        for key in keys:
            self.joints[key] = joint_handle(rover, key, ecm)
            self.efforts[key] = 0.

    def control(self, t, ecm, measure):
        h, lift = self.hands, self.plan["carriage"]
        wheels = [self.links[k] for k in ("left", "right")]
        x = sum(w.world_pose(ecm).pos().x() for w in wheels) / 2
        vx = sum(w.world_linear_velocity(ecm).x() for w in wheels) / 2
        body = self.links["body"]
        pitch = body.world_pose(ecm).rot().pitch()
        omega = body.world_angular_velocity(ecm).y()
        phase, reach, grip, height, xref, vref = targets(t, self.plan, h, self.case)
        torque = clamp(-sum(k * v for k, v in zip(self.gain, (x-xref, vx-vref, pitch, omega))) / 2,
                       -self.limit, self.limit)
        self.efforts["left_drive"] = self.efforts["right_drive"] = torque
        readings = {}
        for side in ("l", "r"):
            for axis, name, target, kp, kd, maximum, preload in (
                ("extend", "extension", reach, h["reach_k_npm"], h["reach_d_nspm"], h["reach_limit_n"], 0.),
                ("close", "closure", grip, h["grip_k_npm"], h["grip_d_nspm"], h["closure_limit_n"], 0.),
                ("raise", "lift", height, lift["stiffness_npm"], lift["damping_nspm"], lift["max_force_n"], lift["preload_n"])):
                key = axis + "_" + side
                joint = self.joints[key]
                position = joint.position(ecm)[0]
                self.efforts[key] = clamp(preload + kp*(target-position) - kd*joint.velocity(ecm)[0], -maximum, maximum)
                if measure:
                    readings[name+"_"+side+"_m"] = position
                    readings[name+"_"+side+"_force_n"] = self.efforts[key]
        if measure:
            poses = [pose_vector(self.links[k], ecm) for k in LINKS]
            item, source, receiver = poses[9:12]
            velocity = self.links["specimen"].world_linear_velocity(ecm)
            readings.update(axle_x_m=x, axle_vx_mps=vx, pitch_deg=math.degrees(pitch), pitch_rate_radps=omega,
                            target_x_m=xref, target_vx_mps=vref, desired_lift_m=height, desired_reach_m=reach,
                            desired_closure_m=grip, obj_x_m=item[0], obj_y_m=item[1], obj_z_m=item[2],
                            obj_low_m=item[2]-half_z(item, self.specimen_size),
                            obj_speed_mps=math.sqrt(velocity.x()**2+velocity.y()**2+velocity.z()**2),
                            source_top_m=source[2]+half_z(source, self.plan["source"]["size_m"]),
                            receiver_top_m=receiver[2]+half_z(receiver, self.plan["receiver"]["size_m"]))
            for side in ("left", "right"):
                j = self.joints[side+"_drive"]
                readings[side+"_omega_radps"] = j.velocity(ecm)[0]
                readings[side+"_angle_rad"] = j.position(ecm)[0]
                readings[side+"_torque_nm"] = torque
            self.observation = {"time_s": t, "phase": phase, "links": LINKS, "poses": poses, "telemetry": readings}

    def update(self, info, ecm):
        if self.error is not None:
            return
        try:
            tick = int(info.iterations) - 1
            if not self.links:
                self.connect(ecm)
            if not self.joints["left_drive"].velocity(ecm):
                if tick > 2:
                    raise RuntimeError("Gazebo wheel encoders unavailable")
                return
            if tick % self.control_stride == 0:
                self.control(tick*self.step, ecm, tick == self.sample_tick)
            for key, joint in self.joints.items():
                joint.set_force(ecm, [self.efforts[key]])
        except Exception as error:
            self.error = error

    def advance(self, tick):
        self.sample_tick, self.observation = tick, None
        if not self.server.run(True, tick - self.last_tick, False):
            raise RuntimeError("Gazebo server stopped unexpectedly")
        if self.error:
            raise self.error
        self.last_tick = tick
        if self.observation is None:
            raise RuntimeError(f"Missing Gazebo sample at iteration {tick}")
        return self.observation


def run(out, case, step, start_paused):
    out.mkdir(parents=True, exist_ok=False)
    pause, stop = out/"pause", out/"stop"
    if start_paused:
        pause.touch(exist_ok=False)
    session = "scout-live-" + secrets.token_hex(8)
    os.environ["GZ_PARTITION"] = session
    plan = json.loads(PLAN.read_bytes())
    metadata = {"schema": "loadwise-scout-live/1", "session_id": session, "case": case,
                "horizon_s": plan["horizon_s"], "step_s": step, "control_period_s": plan["control_period_s"]}
    observation = {}
    seq, sample_count, pauses, wait_total = 0, 0, 0, 0.
    active_start, first_sample_wall, wall_start = None, None, time.monotonic()
    status = "error"
    sdf_bytes = make_world(step)
    (out/"world.sdf").write_bytes(sdf_bytes)
    scene = scene_from_sdf(sdf_bytes)
    scene["sim_step_s"] = step
    replace_json(out/"geometry.json", scene)
    sources = ("gazebo_bridge/scout_live.py", "gazebo_bridge/scout_place_trial.py", "gazebo_bridge/balance_trial.py",
               "gazebo_bridge/hands_trial.py","sim/scout_live_scene.py","sim/scout_place.py")
    source_hashes = {p: source_sha256(ROOT/p) for p in sources}

    def publish(state):
        nonlocal seq
        seq += 1
        latest = {**metadata, **observation, "seq": seq, "status": state}
        replace_json(out/"latest.json", latest)
        return latest

    try:
        physics = Physics(out/"world.sdf", step, case, plan)
        end = round(plan["horizon_s"]/step)
        stride = round(1 / (DISPLAY_HZ * step))
        tick = physics.control_stride
        with (out/"frames.ndjson").open("xb") as log:
            while True:
                observation = physics.advance(tick)
                if first_sample_wall is None:
                    first_sample_wall = time.monotonic()
                state = "complete" if tick == end else ("paused" if pause.exists() else "running")
                log.write(json_bytes(publish(state)))
                sample_count += 1
                if tick == end or stop.exists():
                    status = "stopped" if stop.exists() else "complete"
                    break
                if active_start is None:
                    active_start = time.monotonic() - tick*step
                next_tick = min(end, (tick//stride + 1)*stride)
                while True:
                    if stop.exists():
                        break
                    if pause.exists():
                        if state != "paused":
                            publish("paused")
                        wait_start = time.monotonic()
                        pauses += 1
                        while pause.exists() and not stop.exists():
                            time.sleep(.015)
                        elapsed = time.monotonic() - wait_start
                        active_start += elapsed
                        wait_total += elapsed
                        if stop.exists():
                            break
                        publish("running")
                        state = "running"
                    remaining = active_start + next_tick*step - time.monotonic()
                    if remaining <= 0:
                        break
                    time.sleep(min(remaining, .010))
                if stop.exists():
                    status = "stopped"
                    break
                tick = next_tick
    except Exception as exc:
        observation = {**observation, "error": str(exc)}
        raise
    finally:
        publish(status)
        receipt = {**metadata, "status": status, "engine": "Gazebo Sim 8 / DART", "producer": "host 100 Hz",
                   "publication_hz": DISPLAY_HZ, "physical_samples": sample_count, "pause_count": pauses,
                   "paused_wall_s": wait_total, "wall_duration_s": time.monotonic()-wall_start,
                   "active_physics_wall_s": time.monotonic()-first_sample_wall-wait_total if first_sample_wall else None,
                   "last_time_s": observation.get("time_s"), "last_sequence": seq,
                   "source": "sim/scout_place.py", "plan_sha256": hashlib.sha256(PLAN.read_bytes()).hexdigest(),
                   "source_sha256_lf": source_hashes,
                   "artifact_sha256": {name: hashlib.sha256((out/name).read_bytes()).hexdigest()
                                       for name in ("world.sdf","geometry.json","frames.ndjson","latest.json") if (out/name).exists()}}
        replace_json(out/"receipt.json", receipt)
        print(json.dumps(receipt), flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, required=True, help="New session directory")
    cli.add_argument("--case", choices=("both", "open"), default="both")
    cli.add_argument("--step", type=float, choices=(.002, .001), default=.002)
    cli.add_argument("--start-paused", action="store_true")
    options = cli.parse_args()
    run(options.out, options.case, options.step, options.start_paused)
