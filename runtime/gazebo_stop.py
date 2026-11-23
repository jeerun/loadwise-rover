"""Drive a headless Gazebo rover through the real UDP longitudinal governor at real-time pace."""
import argparse
import csv
import hashlib
import json
import math
import os
from pathlib import Path
import platform
import secrets
import subprocess
import sys
import time

os.environ["GZ_IP"] = "127.0.0.1"
os.environ.setdefault("GZ_PARTITION", "loadwise-" + secrets.token_hex(6))
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.provenance import source_sha256
from gazebo_bridge.mission import Rover, clamp, gz, world_sdf
from sim.parameters import PROFILES, parameters
from runtime.wire import GovernorLink

PHYSICS_DT = .002
CONTROL_DT = .020
STEPS = round(CONTROL_DT / PHYSICS_DT)
STOP_PLANE = 3.2  # chassis origin coordinate (m)


def trial(args, link, producer):
    p = parameters(args.profile)
    sdf = args.out / "world.sdf"
    sdf.write_text(world_sdf(args.profile, PHYSICS_DT), encoding="utf-8")
    fixture = gz.TestFixture(str(sdf.resolve()))
    rover = None
    rows, faults = [], []
    health = {"failure": None, "finished": False}
    origin = None
    scheduled = None
    tick = 0

    def pre(info, ecm):
        nonlocal rover, origin, scheduled, tick
        if health["failure"] or health["finished"]:
            return
        try:
            if rover is None:
                rover = Rover(ecm)
            n = int(info.iterations)
            velocity = rover.base.world_linear_velocity(ecm)
            pose = rover.base.world_pose(ecm)
            if velocity is None or pose is None:
                rover.apply(ecm, 0., 0., *p["support_half_m"])
                return
            x = pose.pos().x()
            speed = math.hypot(velocity.x(), velocity.y())
            forward = velocity.x() * math.cos(pose.rot().yaw()) + velocity.y() * math.sin(pose.rot().yaw())
            actuator = link.actuator
            # Pace the simulation every control step. Never replay skipped wall
            # time as many accelerated control steps after a scheduler pause.
            sample = n % STEPS == 0
            if sample:
                tick += 1
                now = time.monotonic()
                if origin is None:
                    origin = scheduled = now
                time.sleep(max(0., scheduled-now))
                sampled = time.monotonic()
                scheduled = max(scheduled + CONTROL_DT, sampled + CONTROL_DT)
                if args.scenario == "producer-loss" and tick == 100:
                    if producer:
                        producer.terminate()
                        code = producer.wait(timeout=3)
                        faults.append(dict(tick=tick, action="terminate governor process", pid=producer.pid,
                                           exit_code=code, x_m=x, speed_mps=speed))
                    else:
                        print("External target owner: terminate governord now; record the target event separately.",
                              flush=True)
                        faults.append(dict(tick=tick, action="manual external termination requested",
                                           x_m=x, speed_mps=speed))
                sim_ms = round(n*PHYSICS_DT*1000)
                nominal = 0. if tick < 25 else 1.2
                actuator = link.exchange(tick=tick, sim_ms=sim_ms, measured_ms=sim_ms,
                                         sample_wall=sampled, planner_wall=sampled, speed=speed,
                                         clearance=STOP_PLANE-x, nominal=nominal, generation=1)
            # Independent host-side lease check before EVERY integration step,
            # including the first step following a stalled simulator thread.
            actuator.speed = speed
            actuator.expire(time.monotonic())
            force = clamp(p["mass_kg"]*(actuator.target-forward)/.06,
                          -p["brake_force_n"], p["drive_force_n"])
            rover.apply(ecm, 0., force, *p["support_half_m"])
            if sample:
                gap, slip = rover.contact_kinematics(ecm)
                rows.append(dict(tick=tick, sim_s=n*PHYSICS_DT, host_elapsed_s=time.monotonic()-origin,
                                 governor_elapsed_ms=actuator.governor_elapsed, state_seq=actuator.source_seq,
                                 sent_state_seq=link.seq, command_seq=actuator.command_seq, probe=link.probe,
                                 x_m=x, y_m=pose.pos().y(), clearance_m=STOP_PLANE-x,
                                 speed_mps=speed, nominal_mps=nominal, target_mps=actuator.target,
                                 force_n=force, reason=actuator.reason, infeasible=actuator.infeasible,
                                 max_wheel_gap_m=gap, max_slip_mps=slip, roll_deg=math.degrees(pose.rot().roll()),
                                 pitch_deg=math.degrees(pose.rot().pitch())))
                docked = .25 <= STOP_PLANE-x <= .42 and speed <= .03
                stopped_after_loss = tick >= 150 and speed <= .03 and actuator.reason == "HOST_EXPIRED"
                health["finished"] = (x >= STOP_PLANE or
                    (args.scenario == "mission" and docked) or
                    (args.scenario == "producer-loss" and stopped_after_loss))
        except Exception as exc:
            health["failure"] = exc

    fixture.on_pre_update(pre)
    fixture.finalize()
    server = fixture.server()
    for _ in range(500):
        if not server.run(True, STEPS, False):
            raise RuntimeError("Gazebo halted")
        if health["failure"]:
            raise health["failure"]
        if health["finished"]:
            break
    if not rows:
        raise RuntimeError("no physical samples")
    last = rows[-1]
    checks = {
        "motion_from_network_governor": any(r["command_seq"] > 0 and r["speed_mps"] > .5
                                            and r["target_mps"] > .5 for r in rows),
        "bounded_wheel_effort": all(-200 <= r["force_n"] <= 120 for r in rows),
        "no_stop_plane_crossing": max(r["x_m"] for r in rows) < STOP_PLANE,
        "settled_at_end": last["speed_mps"] <= .03,
    }
    if args.scenario == "mission":
        checks.update(docked=.25 <= last["clearance_m"] <= .42,
                      braking_intervention=any(r["reason"] in ("BRAKE", "LIMIT") for r in rows))
    else:
        checks.update(moving_at_fault=bool(faults and faults[0]["speed_mps"] > .5),
                      host_expiry_braked_moving_rover=any(r["tick"] >= 100 and r["reason"] == "HOST_EXPIRED"
                                                         and r["force_n"] < 0 and r["speed_mps"] > .03 for r in rows),
                      stopped_with_expired_command=last["reason"] == "HOST_EXPIRED")
    with (args.out/"trace.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)
    files = ["runtime/gazebo_stop.py", "runtime/wire.py", "runtime/governord.cpp", "runtime/protocol.hpp", "runtime/session.hpp",
             "gazebo_bridge/mission.py", "sim/parameters.py", "sim/gazebo_world.py", "sim/profiles.json",
             "src/governor.cpp", "include/guardianlab/governor.hpp"]
    report = dict(protocol="LW1", run_id=link.run_id, scenario=args.scenario, profile=args.profile,
                  policy=args.policy, execution="external" if args.external else "host-loopback",
                  task="Straight approach to a virtual docking plane at chassis x=3.2 m",
                  physics_step_s=PHYSICS_DT, control_step_s=CONTROL_DT,
                  physics="Gazebo Sim 8 / DART; four torque-driven wheels", physical_collision=None,
                  clock_domains=["Gazebo fixed simulation step", "host monotonic", "governor monotonic"],
                  profile_parameters=p, source_base_revision=subprocess.check_output(["git", "rev-parse", "HEAD"],
                  cwd=ROOT, text=True).strip(), source_digest_format="SHA-256 of LF-normalized source text", source_sha256={f: source_sha256(ROOT/f) for f in files}, world_sha256=hashlib.sha256(sdf.read_bytes()).hexdigest(),
                  python=platform.python_version(), host=platform.platform(), seed=None, faults=faults,
                  terminal=last, checks=checks, completed=args.scenario=="mission" and all(checks.values()),
                  max_speed_mps=max(r["speed_mps"] for r in rows), rejected=link.rejected, trace="trace.csv")
    if producer:
        report["governor_sha256"] = hashlib.sha256(args.binary.read_bytes()).hexdigest()
    (args.out/"gazebo_udp.json").write_text(json.dumps(report, indent=2, allow_nan=False)+"\n", encoding="utf-8")
    print(f"{args.scenario}: {sum(checks.values())}/{len(checks)} checks. "
          f"Final clearance {last['clearance_m']:.3f} m, speed {last['speed_mps']:.3f} m/s.")
    return 0 if all(checks.values()) else 1


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--profile", choices=PROFILES, default="low_centered")
    ap.add_argument("--policy", choices=("adaptive", "conservative"), default="adaptive")
    ap.add_argument("--scenario", choices=("mission", "producer-loss"), default="mission")
    ap.add_argument("--external", metavar="IP:PORT", help="already running remote governor")
    ap.add_argument("--run-id", help="must match the external governor")
    ap.add_argument("--binary", type=Path, default=ROOT/"build"/("governord.exe" if os.name=="nt" else "governord"))
    args = ap.parse_args()
    if args.external and not args.run_id:
        ap.error("external governor requires run ID")
    args.out.mkdir(parents=True, exist_ok=False)
    run_id = args.run_id or secrets.token_hex(8)
    proc = None
    try:
        if args.external:
            host, port = args.external.rsplit(":", 1)
            endpoint = host, int(port)
        else:
            proc = subprocess.Popen([str(args.binary.resolve()), "127.0.0.1", "0", run_id, args.policy],
                                    stdout=subprocess.PIPE, text=True)
            ready = proc.stdout.readline().split()
            if len(ready) < 4 or ready[0] != "READY" or ready[2] != run_id:
                raise RuntimeError("governor failed to bind its local socket")
            endpoint = "127.0.0.1", int(ready[1])
        with GovernorLink(endpoint, run_id, args.profile) as link:
            return trial(args, link, proc)
    finally:
        if proc is not None:
            if proc.poll() is None:
                proc.terminate()
                proc.wait(timeout=4)
            proc.stdout.close()


if __name__ == "__main__":
    sys.exit(main())
