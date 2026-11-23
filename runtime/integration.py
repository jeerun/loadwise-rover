"""Run a real UDP governor against a finite 1-D actuator with scheduled process faults."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import multiprocessing as mp
import os
from pathlib import Path
import platform
import secrets
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
DT = 0.020
sys.path.insert(0, str(ROOT))
from scripts.provenance import source_sha256
from runtime.wire import GovernorLink


def planner_worker(out):
    """A real nominal planner process. Its stamps share the host monotonic domain."""
    try:
        while True:
            out.send((time.monotonic(), 1.2))
            time.sleep(DT)
    except (EOFError, BrokenPipeError, OSError):
        pass


def launch_planner():
    ctx = mp.get_context("spawn")
    incoming, outgoing = ctx.Pipe(duplex=False)
    proc = ctx.Process(target=planner_worker, args=(outgoing,), daemon=True)
    proc.start()
    outgoing.close()
    if not incoming.poll(5):
        proc.kill()
        proc.join()
        raise RuntimeError("planner startup timeout")
    return proc, incoming


def end_planner(proc, conn):
    if proc.is_alive():
        proc.terminate()
    proc.join(3)
    conn.close()
    if proc.exitcode is None:
        proc.kill()
        proc.join()
    return proc.exitcode
EVENTS = {
    40: "freeze measured observation",
    65: "resume sensor, retain authorization",
    80: "operator rearm after sensor recovery",
    115: "terminate real nominal planner",
    150: "start new nominal planner",
    165: "operator rearm after planner recovery",
    200: "delay command delivery by 200 ms",
    225: "restore normal command delivery",
    240: "operator rearm after actuator expiry",
    270: "pause host simulation/bridge for 260 ms",
    290: "operator rearm after host stall",
    325: "terminate real local governor or disconnect external link",
}


def expiry_latch_held(before_delay, delayed, restored):
    """Observe the actuator's own latch through expiry, fresh traffic and the wait for rearm."""
    generation = before_delay["authorization"]
    if before_delay["host_blocked_through"] >= generation or not restored:
        return False
    expiry = next((i for i, row in enumerate(delayed)
                   if row["reason"] == "HOST_EXPIRED" and row["observed_mps"] > 0), None)
    if expiry is None:
        return False
    held = all(row["authorization"] == generation and row["host_blocked_through"] >= generation
               and row["target_mps"] == 0 for row in delayed[expiry:] + restored)
    # The governor can also be disarmed. Its fresh REARM reply already requests zero,
    # so the host has no positive request to replace with HOST_REARM on that tick.
    fresh = any(row["accepted_authorization"] == generation and
                row["state_seq"] >= restored[0]["sent_state_seq"] > 0 and
                row["reason"] in ("HOST_REARM", "REARM") for row in restored)
    return held and fresh


def run(args, daemon, run_id, peer, output):
    proc, incoming = launch_planner()
    mode = "external" if daemon is None else "host-loopback"
    planner_pid = proc.pid
    faults = args.scenario == "faults"
    obstacle = 100. if faults else 3.2
    position = velocity = 0.
    rows, events = [], []
    start = sample_wall = planner_wall = time.monotonic()
    generation = 1
    sample_tick = 0
    sample_speed = nominal = 0.
    clearance = obstacle
    try:
        with GovernorLink(peer, run_id, args.profile) as link:
            for tick in range(1, 369 if faults else 501):
                step_start = time.monotonic()
                if faults and tick in EVENTS:
                    event = {"tick": tick, "event": EVENTS[tick]}
                    if tick in (80, 165, 240, 290):
                        generation += 1
                    if tick == 115:
                        event.update(pid=proc.pid, exit_code=end_planner(proc, incoming))
                    if tick == 150:
                        proc, incoming = launch_planner()
                        event["pid"] = proc.pid
                    if tick == 270:
                        time.sleep(.260)
                    if tick == 325 and daemon:
                        daemon.terminate()
                        event.update(pid=daemon.pid, exit_code=daemon.wait(timeout=4))
                        event["event"] = "terminate local governor, leave UDP traffic enabled"
                    elif tick == 325:
                        event["event"] = "disconnect external governor link at host"
                    events.append(event)
                if proc.is_alive():
                    while incoming.poll():
                        planner_wall, nominal = incoming.recv()
                now = time.monotonic()
                if not (faults and 40 <= tick < 65):
                    sample_tick, sample_wall = tick, now
                    sample_speed, clearance = velocity, obstacle - position
                actuator = link.exchange(tick=tick, sim_ms=tick*20, measured_ms=sample_tick*20,
                                         sample_wall=sample_wall, planner_wall=planner_wall,
                                         speed=sample_speed, clearance=clearance, nominal=nominal,
                                         generation=generation, offline=faults and tick >= 325 and daemon is None,
                                         delivery_delay_s=.2 if faults and 200 <= tick < 225 else 0)
                previous_speed = velocity
                acceleration = min(120 / 48, max(-200 / 48, (actuator.target - velocity) / DT))
                velocity = max(0., velocity + acceleration * DT)
                position += (previous_speed + velocity) * 0.5 * DT
                rows.append(dict(tick=tick, sim_ms=tick*20, host_elapsed_ms=round((now-start)*1000, 2),
                                 governor_elapsed_ms=actuator.governor_elapsed, state_seq=actuator.source_seq,
                                 command_seq=actuator.command_seq, authorization=generation,
                                 host_blocked_through=actuator.floor, accepted_authorization=actuator.accepted_generation,
                                 position_m=round(position, 6), velocity_mps=round(velocity, 6),
                                 target_mps=actuator.target, reason=actuator.reason,
                                 infeasible=actuator.infeasible, sent_state_seq=link.seq,
                                 probe=link.probe, measured_sim_ms=sample_tick*20, observed_mps=round(sample_speed, 6),
                                 clearance_m=round(clearance, 6), nominal_mps=nominal,
                                 sensor_age_ms=link.sensor_age_ms, planner_age_ms=link.planner_age_ms))
                if not faults and (position >= obstacle or (0.25 <= obstacle-position <= 0.42 and velocity <= .03)):
                    break
                time.sleep(max(0., DT - (time.monotonic() - step_start)))
    finally:
        end_planner(proc, incoming)
    def window(start_tick, end_tick):
        return [r for r in rows if start_tick <= r["tick"] < end_tick]

    def saw(start_tick, end_tick, why):
        return any(r["reason"] == why for r in window(start_tick, end_tick))

    def moved(start_tick, end_tick):
        return max(r["velocity_mps"] for r in window(start_tick, end_tick)) > .5

    checks = {
        "fresh_authorization_moves_rover": moved(5, 40),
        "sensor_freeze_detected_by_governor": saw(40, 65, "STALE_SENSOR"),
        "restored_sensor_requires_rearm": saw(65, 80, "REARM"),
        "rearmed_motion": moved(90, 115),
        "terminated_planner_stales": saw(115, 150, "STALE_PLANNER"),
        "restarted_planner_requires_rearm": saw(150, 165, "REARM"),
        "planner_recovery_moves": moved(175, 200),
        "delayed_commands_expire_at_host": saw(200, 225, "HOST_EXPIRED"),
        "late_command_rejected": link.rejected.get("EXPIRED_SOURCE", 0) > 0,
        "host_latches_expiry": expiry_latch_held(window(199, 200)[0], window(200, 225), window(225, 240)),
        "actuator_rearm_moves": moved(250, 270),
        "first_step_after_host_stall_brakes": rows[269]["target_mps"] == 0 and rows[269]["reason"] == "HOST_EXPIRED",
        "fresh_rearm_after_stall": moved(300, 325),
        "producer_or_link_loss_brakes": saw(325, 367, "HOST_EXPIRED") and rows[-1]["velocity_mps"] == 0,
        "finite_braking_observed": any(r["target_mps"] == 0 and r["velocity_mps"] > .01 for r in rows),
    } if faults else {
        "commanded_motion": max(r["velocity_mps"] for r in rows) > .5,
        "governor_limited_or_braked": any(r["reason"] in ("LIMIT", "BRAKE") for r in rows),
        "dock_with_clearance": .25 <= obstacle-position <= .42 and velocity <= .03,
        "collision_free": position < obstacle,
    }
    files = ["runtime/wire.py", "runtime/integration.py", "runtime/governord.cpp", "runtime/protocol.hpp", "runtime/session.hpp",
             "src/governor.cpp", "include/guardianlab/governor.hpp"]
    revision = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True, capture_output=True)
    report = {"version": 1, "run_id": run_id, "mode": mode, "policy": args.policy,
              "profile": args.profile, "profile_version": 1, "dt_s": DT,
              "initial_state": {"speed_mps": 0, "position_m": 0, "obstacle_m": obstacle},
              "host_platform": platform.platform(), "host_python": platform.python_version(),
              "source_base_revision": revision.stdout.strip() or None,
              "source_digest_format": "SHA-256 of LF-normalized source text",
              "source_sha256": {f: source_sha256(ROOT/f) for f in files},
              "initial_planner_pid": planner_pid, "events": events, "rejected_commands": link.rejected,
              "checks": checks, "scope": "real-time-paced host finite 1-D " + args.scenario,
              "scenario": args.scenario, "final_clearance_m": obstacle-position,
              "completed": None if faults else checks["dock_with_clearance"], "collision": position >= obstacle,
              "trace": "trace.csv", "clock_domains": ["host monotonic", "simulation fixed step", "governor monotonic"]}
    if daemon:
        report["governor_binary_sha256"] = hashlib.sha256(Path(args.binary).read_bytes()).hexdigest()
    with (output/"trace.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)
    (output/"integration.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"{mode}: {sum(checks.values())}/{len(checks)} checks; {output}")
    for name, passed in checks.items():
        if not passed:
            print("FAIL", name)
    return 0 if all(checks.values()) else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True, help="new evidence directory")
    parser.add_argument("--binary", type=Path, default=ROOT/"build"/("governord.exe" if os.name == "nt" else "governord"))
    parser.add_argument("--remote", metavar="IP:PORT", help="use an already running external governor")
    parser.add_argument("--run-id", help="match external governor session, required with --remote")
    parser.add_argument("--profile", choices=("low_centered", "raised_centered", "raised_offset"), default="low_centered")
    parser.add_argument("--policy", choices=("adaptive", "conservative"), default="adaptive")
    parser.add_argument("--scenario", choices=("faults", "mission"), default="faults",
                        help="real fault qualification or ordinary straight docking at a 3.2 m obstacle")
    args = parser.parse_args()
    if args.remote and not args.run_id:
        parser.error("--remote requires --run-id")
    args.out.mkdir(parents=True, exist_ok=False)
    daemon = None
    run_id = args.run_id or secrets.token_hex(8)
    try:
        if args.remote:
            host, port = args.remote.rsplit(":", 1)
            peer = (host, int(port))
        else:
            daemon = subprocess.Popen([str(args.binary.resolve()), "127.0.0.1", "0", run_id, args.policy],
                                      stdout=subprocess.PIPE, text=True)
            ready = daemon.stdout.readline().strip().split()
            if len(ready) < 4 or ready[0] != "READY" or ready[2] != run_id:
                raise RuntimeError("governor did not publish a listening port")
            peer = ("127.0.0.1", int(ready[1]))
        return run(args, daemon, run_id, peer, args.out)
    finally:
        if daemon:
            if daemon.poll() is None:
                daemon.kill()
                daemon.wait()
            daemon.stdout.close()


if __name__ == "__main__":
    sys.exit(main())
