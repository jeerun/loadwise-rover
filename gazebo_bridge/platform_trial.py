"""Run the cargo rover with a force-driven onboard deck and an audited QNX wheel governor."""
import argparse
from collections import deque
import csv
import json
import math
from pathlib import Path
import secrets
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from gazebo_bridge.forklift_trial import compressed_json, pose_vector, speed_command
from gazebo_bridge.mission import DELAY, DT, END, TURN_START, Rover, clamp, govern_curvature, gz, nearest, point
from gazebo_bridge.takeover_trial import CommandLog, digest, write_json
from runtime.takeover_qnx import NativeRoute, safe_error
from scripts.provenance import source_sha256
from sim.parameters import SPEC
from sim.platform_lift import MOVING_KG, STROKES, TRAY, load_at, platform_world

PLAN = ROOT / "results/platform-lift/plan.json"
LINKS = ["base", "platform", "cargo", "wheel_fl", "wheel_fr", "wheel_rl", "wheel_rr"]


def run(out, preset, step, native, run_id):
    plan = json.loads(PLAN.read_bytes())
    target = STROKES[preset]
    world = out / "world.sdf"
    world.write_bytes(platform_world(step))
    fixture = gz.TestFixture(str(world.resolve()))
    law = CommandLog(native.exchange)
    reference = force = curvature = lift_force = 0.
    applied = (0., 0., 1., "HOLD")
    rover = axis = failure = outcome = None
    links, rows, frames, pending = [], [], [], deque()
    events = {"lift": .5}
    phase = "settle"

    def update(info, ecm):
        nonlocal rover, axis, phase, reference, force, curvature, applied, failure, outcome, lift_force
        if failure or outcome:
            return
        try:
            n = int(info.iterations) - 1
            t = n * step
            if rover is None:
                rover = Rover(ecm)
                robot = gz.Model(gz.World(gz.world_entity(ecm)).model_by_name(ecm, "rover"))
                axis = gz.Joint(robot.joint_by_name(ecm, "elevator"))
                axis.enable_position_check(ecm)
                axis.enable_velocity_check(ecm)
                links.extend(gz.Link(robot.link_by_name(ecm, name)) for name in LINKS)
            pos, vel = axis.position(ecm), axis.velocity(ecm)
            if not pos or not vel:
                if n > 2:
                    raise RuntimeError("Elevator position or velocity unavailable")
                return
            q, dq = pos[0], vel[0]
            if n and n % round(DT / step) == 0:
                tick = law.tick = len(rows)
                poses = [pose_vector(link, ecm) for link in links]
                frames.append(dict(tick=tick, time_s=t, poses=poses))
                rotation = rover.base.world_pose(ecm).rot()
                yaw, roll, pitch = rotation.yaw(), math.degrees(rotation.roll()), math.degrees(rotation.pitch())
                velocity = rover.base.world_linear_velocity(ecm)
                speed = math.hypot(velocity.x(), velocity.y())
                co, si = math.cos(yaw), math.sin(yaw)
                forward = co * velocity.x() + si * velocity.y()
                x, y = poses[0][:2]
                s, error = nearest(x, y)
                if phase == "settle" and t >= events["lift"]:
                    phase = "lift"
                if phase == "lift" and t >= plan["departure_sim_s"]:
                    if abs(q-target) > plan["tracking_tolerance_m"] or abs(dq) > plan["hold_speed_limit_mps"]:
                        outcome = "height_interlock"
                    else:
                        phase = "carry"
                        events["carry"] = t
                if phase == "carry" and 0 < END-s <= .25 and error <= .25 and speed <= .03:
                    phase = "dock"
                    events["dock"] = t
                if phase == "dock" and t >= events["dock"] + .50:
                    phase = "lower"
                    events["lower"] = t
                if phase == "lower" and t >= events["lower"] + target / plan["lift_rate_mps"] + 1.:
                    outcome = "docked" if abs(q) < plan["tracking_tolerance_m"] and abs(dq) < plan["hold_speed_limit_mps"] else "lower_timeout"
                if max(abs(roll), abs(pitch)) >= 60:
                    outcome = "rollover"
                elif s >= END:
                    outcome = "line_crossing"
                elif t >= 35:
                    outcome = "timeout"
                p = load_at(q)
                nominal = min(3.15, math.sqrt(max(0., 5.2*(END-s-.15)))) if phase == "carry" else 0.
                proposal_x, proposal_y = point(s+.45+.10*speed)
                dx, dy = proposal_x-x, proposal_y-y
                steering = clamp(2*(-si*dx+co*dy)/max(.01, dx*dx+dy*dy), -1.8, 1.8) if phase == "carry" else 0.
                issued = speed_command(law, p, speed, nominal, END-s, s)
                pending.append((n+round(DELAY/step), issued))
                while pending and pending[0][0] <= n:
                    _, applied = pending.popleft()
                prior = force / p["mass_kg"]
                accel = clamp((applied[0]-forward)/.06, -applied[2], applied[1])
                force = p["mass_kg"] * accel
                curvature, steer_reason = govern_curvature(law, "adaptive", p, speed, steering, accel, prior)
                gap, slip = rover.contact_kinematics(ecm)
                # World z of tray top center, including tilt of its local normal.
                tray_z = poses[1][2] + .5*TRAY[2][2]*(1-2*(poses[1][3]**2+poses[1][4]**2))
                rows.append(dict(tick=tick, time_s=t, phase=phase, stroke_m=q, stroke_speed_mps=dq,
                                 reference_m=reference, deck_z_m=tray_z, cargo_z_m=poses[2][2],
                                 com_z_body_m=p["com_m"][2], lift_force_previous_n=lift_force, s_m=s,
                                 speed_mps=speed, proposed_mps=nominal, approved_mps=issued[0],
                                 applied_target_mps=applied[0], reason=issued[3], steer_reason=steer_reason,
                                 wheel_force_n=force, curvature_1pm=curvature, cross_track_m=error,
                                 roll_deg=roll, pitch_deg=pitch, wheel_gap_m=gap, slip_mps=slip))
            goal = target if phase in ("lift", "carry", "dock") else 0.
            rate = plan["lift_rate_mps"] * step
            reference += clamp(goal-reference, -rate, rate)
            limit = plan["lift_force_limit_n"]
            lift_force = clamp(MOVING_KG*SPEC["gravity_mps2"] + 8500*(reference-q) - 550*dq, -limit, limit)
            axis.set_force(ecm, [lift_force])
            rover.apply(ecm, curvature, force, SPEC["contact_half_length_m"], SPEC["contact_half_width_m"])
        except Exception as exc:
            failure = exc

    fixture.on_pre_update(update)
    fixture.finalize()
    server = fixture.server()
    while not outcome:
        if not server.run(True, round(.10/step), False):
            raise RuntimeError("Gazebo stopped")
        if failure:
            raise failure
    events["end"] = rows[-1]["time_s"]
    with (out/"trace.csv").open("w", encoding="ascii", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    compressed_json(out/"poses.json.gz", dict(run_id=run_id, frame="world", units="m",
                    pose_components=["x","y","z","qx","qy","qz","qw"], link_order=LINKS, frames=frames))
    compressed_json(out/"commands.json.gz", dict(schema="loadwise-takeover-commands/1", run_id=run_id, records=law.records))
    turn = next((r for r in rows if r["phase"] == "carry" and r["s_m"] >= TURN_START), None)
    artifacts = {name: digest(out/name) for name in ("world.sdf","trace.csv","poses.json.gz","commands.json.gz")}
    sources = ["gazebo_bridge/platform_trial.py","sim/platform_lift.py","sim/forklift_world.py","sim/profiles.json",
               "sim/gazebo_world.py","sim/run_route.py","gazebo_bridge/mission.py","gazebo_bridge/forklift_trial.py"]
    result = dict(schema="loadwise-onboard-platform/1", run=run_id, preset=preset, target_m=target,
                  engine="Gazebo Sim 8 / DART", producer="QNX 8.0.0 lockstep", step_s=step, control_step_s=DT,
                  drive_delay_s=DELAY, lift_owner="Gazebo host finite-force actuator", clock="Gazebo simulation seconds",
                  loaded_parameters=load_at(target), samples=len(rows), events=events, outcome=outcome,
                  turn=({k:turn[k] for k in ("time_s","s_m","approved_mps","speed_mps","reason")} if turn else None),
                  source_revision=subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip(),
                  source_dirty=bool(subprocess.check_output(["git","status","--porcelain"],cwd=ROOT)),
                  sources_sha256_lf={f:source_sha256(ROOT/f) for f in sources}, plan_sha256=digest(PLAN), artifacts=artifacts)
    write_json(out/"mission.json", result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--owner-config", type=Path, required=True)
    parser.add_argument("--proof", type=Path, default=ROOT/"results/qnx_native/trial04/proof.json")
    parser.add_argument("--height", choices=STROKES, required=True)
    parser.add_argument("--step", type=float, choices=(.001,.002), default=.002)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    rid = "deck-" + secrets.token_hex(8)
    with NativeRoute(args.owner_config, args.proof, args.out/"native-session", rid) as native:
        native.receipt.update(schema="loadwise-onboard-platform-native/1", height=args.height,
                              lift_owner="Gazebo force servo", drive_owner="QNX route governor")
        result = run(args.out, args.height, args.step, native, rid)
        native.bind_trial(args.out)
    print(rid, result["outcome"], result["events"], result["turn"])
    return 0 if result["outcome"] == "docked" else 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:
        sys.exit(safe_error(exc))
