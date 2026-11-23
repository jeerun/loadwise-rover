"""Follow the declared route with Gazebo dynamics, wheel efforts and the C++ route governor."""
import argparse
import collections
import csv
import hashlib
import json
import math
import os
import platform
import secrets
import subprocess
import sys
from pathlib import Path

os.environ.setdefault("GZ_IP", "127.0.0.1")
os.environ.setdefault("GZ_PARTITION", "loadwise-" + secrets.token_hex(6))

from gz import math7  # Register Vector3d/Pose3d types with pybind.
from gz import sim8 as gz

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "sim"))
from scripts.provenance import source_sha256
from gazebo_world import world_sdf
from run_route import BINARY, DT, DELAY, END, RADIUS, TURN_END, TURN_START, command, govern_curvature, point
from parameters import PROFILES, SPEC, parameters


def clamp(x, lo, hi):
    return min(hi, max(lo, x))


def nearest(x, y):
    angle = clamp(math.atan2(x - TURN_START, RADIUS - y), 0, math.pi/2)
    candidates = (clamp(x, 0, TURN_START), TURN_START + RADIUS*angle,
                  TURN_END + max(0, y-RADIUS))
    def error(s):
        px, py = point(s)
        return math.hypot(x-px, y-py)
    distance = min(candidates, key=error)
    return distance, error(distance)


class Rover:
    def __init__(self, ecm):
        world = gz.World(gz.world_entity(ecm))
        model = gz.Model(world.model_by_name(ecm, "rover"))
        self.base = gz.Link(model.link_by_name(ecm, "base"))
        self.base.enable_velocity_checks(ecm)
        self.wheels = []
        for tag in ("fl", "fr", "rl", "rr"):
            steer = gz.Joint(model.joint_by_name(ecm, "steer_" + tag))
            spin = gz.Joint(model.joint_by_name(ecm, "spin_" + tag))
            wheel = gz.Link(model.link_by_name(ecm, "wheel_" + tag))
            steer.enable_position_check(ecm)
            steer.enable_velocity_check(ecm)
            wheel.enable_velocity_checks(ecm)
            self.wheels.append((tag, steer, spin, wheel))

    def apply(self, ecm, curvature, force, hx, hy):
        for tag, steer, spin, _ in self.wheels:
            x = hx if tag[0] == "f" else -hx
            y = hy if tag[1] == "l" else -hy
            pos, vel = steer.position(ecm), steer.velocity(ecm)
            if pos and vel:
                desired = math.atan2(curvature*x, 1-curvature*y)
                steer.set_force(ecm, [clamp(10*(desired-pos[0]) - 0.09*vel[0], -2., 2.)])
            spin.set_force(ecm, [force * SPEC["wheel_radius_m"] / 4])

    def contact_kinematics(self, ecm):
        # The bottom point of a sphere on this flat floor is directly below its center.
        radius = SPEC["wheel_radius_m"]
        gaps, slip = [], []
        for _, _, _, wheel in self.wheels:
            pose = wheel.world_pose(ecm)
            gap = pose.pos().z()-radius
            vel, omega = wheel.world_linear_velocity(ecm), wheel.world_angular_velocity(ecm)
            gaps.append(gap)
            if gap < 0.002 and vel is not None and omega is not None:
                slip.append(math.hypot(vel.x()-radius*omega.y(), vel.y()+radius*omega.x()))
        return max(gaps), max(slip, default=0.)


def mission(out, profile, policy, step, binary):
    p = parameters(profile)
    sdf = out / "world.sdf"
    sdf.write_text(world_sdf(profile, step), encoding="utf-8")
    fixture = gz.TestFixture(str(sdf.resolve()))
    rover = None
    ticks = 0
    rows = []
    delay = collections.deque()
    control = (0., 0., 0., "SETTLE", False)
    curvature = force = 0.
    sample_ticks = round(DT/step)
    settle_ticks = round(0.5/step)
    done = False
    failure = None
    previous_velocity = None
    with subprocess.Popen([str(binary.resolve())], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          text=True, bufsize=1) as proc:
        def update(info, ecm):
            nonlocal ticks, rover, curvature, force, control, done, failure, previous_velocity
            if failure or done:
                return
            try:
                ticks += 1
                if rover is None:
                    rover = Rover(ecm)
                active = ticks - settle_ticks
                if active >= 0 and active % sample_ticks == 0:
                    pose = rover.base.world_pose(ecm)
                    velocity = rover.base.world_linear_velocity(ecm)
                    speed = math.hypot(velocity.x(), velocity.y())
                    x, y = pose.pos().x(), pose.pos().y()
                    s, error = nearest(x,y)
                    yaw, roll, pitch = pose.rot().yaw(), pose.rot().roll(), pose.rot().pitch()
                    ax = ay = 0.
                    if previous_velocity:
                        world_ax = (velocity.x()-previous_velocity[0])/DT
                        world_ay = (velocity.y()-previous_velocity[1])/DT
                        ax = math.cos(yaw)*world_ax + math.sin(yaw)*world_ay
                        ay = -math.sin(yaw)*world_ax + math.cos(yaw)*world_ay
                    previous_velocity = (velocity.x(), velocity.y())
                    cx, cy, height = p["com_m"]
                    hx, hy = p["support_half_m"]
                    margin = min(hx-abs(cx-height*ax/SPEC["gravity_mps2"]),
                                 hy-abs(cy-height*ay/SPEC["gravity_mps2"]))
                    look = 0.45 + 0.10*speed
                    dx, dy = point(s+look)
                    dx, dy = dx-x, dy-y
                    requested_curvature = clamp(2*(-math.sin(yaw)*dx + math.cos(yaw)*dy)
                                                / max(0.01, dx*dx+dy*dy), -1.8, 1.8)
                    decision = command(proc, policy, p, speed, s)
                    delay.append((active+round(DELAY/step), decision))
                    while delay and delay[0][0] <= active:
                        _, control = delay.popleft()
                    target, drive, brake, reason, infeasible = control
                    forward = velocity.x()*math.cos(yaw) + velocity.y()*math.sin(yaw)
                    prior_accel = force / p["mass_kg"]
                    accel = clamp((target-forward)/0.06, -brake, drive)
                    force = p["mass_kg"] * accel
                    curvature, steer_reason = govern_curvature(proc, policy, p, speed, requested_curvature,
                                                              accel, prior_accel)
                    gap, slip = rover.contact_kinematics(ecm)
                    at_goal = 0 < END-s <= 0.25 and error <= 0.25 and speed <= 0.03
                    crossing = s >= END
                    tipped = max(abs(roll),abs(pitch)) >= math.radians(60)
                    rows.append(dict(time_s=active*step,x_m=x,y_m=y,s_m=s,cross_track_m=error,
                                     speed_mps=speed,target_mps=target,force_n=force,curvature_1pm=curvature,
                                     ax_mps2=ax,ay_mps2=ay,margin_m=margin,
                                     request_curvature_1pm=requested_curvature,steer_reason=steer_reason,
                                     roll_deg=math.degrees(roll),pitch_deg=math.degrees(pitch),
                                     max_wheel_gap_m=gap,max_contact_slip_mps=slip,reason=reason,
                                     infeasible=infeasible,complete=at_goal,line_crossing=crossing,rollover=tipped))
                    done = at_goal or crossing or tipped
                rover.apply(ecm, curvature, force, *p["support_half_m"])
            except Exception as exc:
                failure = exc

        fixture.on_pre_update(update)
        fixture.finalize()
        server = fixture.server()
        # Short blocks bound work after a terminal observation.
        for _ in range(math.ceil(25.5/0.1)+1):
            if not server.run(True, round(0.1/step), False):
                raise RuntimeError("Gazebo server stopped before completing a block")
            if failure:
                raise failure
            if done:
                break
        proc.stdin.close()
    if not rows:
        raise RuntimeError("No Gazebo observations")
    with (out / "trace.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)
    last = rows[-1]
    hashes = {str(f.relative_to(ROOT).as_posix()): source_sha256(f)
              for f in [Path(__file__).resolve(), ROOT/"src/route_governor.cpp", ROOT/"include/guardianlab/route_control.hpp",
                        ROOT/"sim/gazebo_world.py",
                        ROOT/"sim/parameters.py", ROOT/"sim/profiles.json", ROOT/"sim/run_route.py"]}
    result = dict(profile=profile, policy=policy, parameters=p, physics_step_s=step, control_step_s=DT,
                  delay_s=DELAY, engine="Gazebo Sim 8 / DART", python=platform.python_version(),
                  revision=subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip(),
                  source_sha256=hashes, source_digest_format="SHA-256 of LF-normalized source text", controller_sha256=hashlib.sha256(binary.read_bytes()).hexdigest(),
                  model_sha256=hashlib.sha256(sdf.read_bytes()).hexdigest(), seed=None, clock="simulation seconds",
                  final=last, max_roll_deg=max(abs(r["roll_deg"]) for r in rows),
                  max_pitch_deg=max(abs(r["pitch_deg"]) for r in rows),
                  max_wheel_gap_m=max(r["max_wheel_gap_m"] for r in rows),
                  max_contact_slip_mps=max(r["max_contact_slip_mps"] for r in rows),
                  min_margin_m=min(r["margin_m"] for r in rows),
                  max_cross_track_m=max(r["cross_track_m"] for r in rows),
                  peak_speed_mps=max(r["speed_mps"] for r in rows),
                  reason_counts=collections.Counter(r["reason"] for r in rows))
    (out/"mission.json").write_text(json.dumps(result, indent=2, allow_nan=False)+"\n", encoding="utf-8")
    print(json.dumps(last), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", required=True, choices=PROFILES)
    parser.add_argument("--policy", required=True, choices=("nominal","conservative","adaptive"))
    parser.add_argument("--step", type=float, choices=(0.001,0.002), default=0.002)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--binary", type=Path, default=BINARY)
    a = parser.parse_args()
    if not a.binary.is_file() or (a.out.exists() and any(a.out.iterdir())):
        parser.error("A built governor and a new/empty output directory are required.")
    a.out.mkdir(parents=True, exist_ok=True)
    mission(a.out, a.profile, a.policy, a.step, a.binary)
