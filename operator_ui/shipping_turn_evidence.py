"""Rebuild the six Shipping F turn recordings and check three matched physical repetitions."""
import argparse
from bisect import bisect_right
import csv
import json
import math
from pathlib import Path
from statistics import mean
import xml.etree.ElementTree as ET

from gazebo_bridge.check_shipping_loaded_turn import (
    BASE, CASES, ROOT, floor_geometry, force_window, inspect, motion, native_session, turn_window, wheel_packets,
)
from gazebo_bridge.check_shipping_pick import compressed, digest, near, read, require
from scripts.evidence_compare import check_record
from scripts.provenance import source_sha256


REVISION = "5d44ceee79bd942653c076b90ec9577b3d5da3ed"
REPORT_SHA = "6cd3173aff4ac214985f0f96d4fca96485624b65cbd7c2852f8d1e3c99769fc5"
RELATIVE = "results/endurance-v2/shipping-loaded-turn"
RECHECK = "recheck-20261127"
REPEATS = ("direct-low", "direct-high", "direct-high-fine")
MOTION = ["seq", "time_s", "yaw_deg", "roll_deg", "pitch_deg", "gap_rl_mm", "mast_m",
          "requested_speed_mps", "approved_speed_mps", "forward_mps",
          "requested_curvature_inv_m", "approved_curvature_inv_m", "reason"]
WHEELS = ("fl", "fr", "rl", "rr")
FORCES = ["time_s", *(w + "_n" for w in WHEELS)]


def heading_bins(trace, forces):
    """Bin complete, simultaneous wrenches, interpolating only the heading at the solver tick."""
    times = [float(r["time_s"]) for r in trace]
    headings = [math.degrees(float(r["yaw_delta_rad"])) for r in trace]
    samples = [[] for _ in range(18)]
    for t, wheels in forces:
        i = bisect_right(times, t) - 1
        if i < 0 or i + 1 >= len(times) or len(wheels) != 4:
            continue
        if float(trace[i]["approved_curvature_inv_m"]) <= 0 or float(trace[i]["approved_speed_mps"]) <= 0:
            continue
        fraction = (t - times[i]) / (times[i + 1] - times[i])
        angle = headings[i] + fraction * (headings[i + 1] - headings[i])
        if 0 <= angle < 90:
            samples[int(angle // 5)].append((wheels["fl"] + wheels["rl"], wheels["fr"] + wheels["rr"]))
    return [dict(lo_deg=i*5, hi_deg=(i+1)*5, count=len(pairs),
                 mean_inside_n=round(mean(a for a, _ in pairs), 8) if pairs else None,
                 mean_outside_n=round(mean(b for _, b in pairs), 8) if pairs else None)
            for i, pairs in enumerate(samples)]


def source_events(folder, trial, trace, audit):
    guest = native_session(folder, trial, trace)
    require(guest == audit["guest"], "Guest identity differs from the recorded physical audit")
    if guest is None:
        return None
    native = read(folder / "native.json")
    packets = compressed(folder / "wire.json.gz")
    def event(field):
        t = audit["authorization"][field]
        seq, row = next((i, r) for i, r in enumerate(trace, 1) if float(r["time_s"]) == t)
        packet = packets[seq-1]
        return dict(seq=seq, time_s=t, request=packet["request"], command=packet["command"],
                    reason=row["reason"], trace_csv_line=seq+1)
    return dict(first_request=event("first_turn_request_s"), first_grant=event("first_curve_approval_s"),
                guest_elf_sha256=guest["guest_elf_sha256"], os=native["guest_identity"],
                compiler=native["build"]["compiler"], target=native["build"]["target"])


def encode_motion(trace, frames, trial):
    require(len(trace) == len(frames) == trial["samples"], "Missing controller or pose observations")
    result = []
    for i, (r, pose) in enumerate(zip(trace, frames, strict=True), 1):
        t = float(r["time_s"])
        require(i == int(r["seq"]) == pose["seq"] and t == pose["t"] and
                near(t, i * trial["control_s"], 1e-10), "Shifted control/pose simulation time or sequence")
        angles = []
        for key, raw in (("yaw", "yaw_delta_rad"), ("roll", "roll_rad"), ("pitch", "pitch_rad")):
            value = float(r[raw])
            require(near(value, pose[key], 1e-8), "Base quaternion disagrees with " + raw)
            angles.append(round(math.degrees(value), 10))
        # Trace and pose originate at the same sequence. Convert only the displayed units.
        result.append([i, t, *angles, round(1000 * pose["gaps"]["rl"], 10),
                       *(float(r[k]) for k in MOTION[6:-1]), r["reason"]])
    return result


def encode_forces(reactions):
    return [[round(t, 9), *[round(wheels[w], 8) if w in wheels else None for w in WHEELS]]
            for t, wheels in reactions]


def read_run(folder, plan, audit):
    trial = read(folder / "trial.json")
    require((trial["mode"], trial["height"], trial["step_s"]) == CASES[folder.name], "Wrong recorded condition")
    require(digest(folder / "trial.json") == audit["trial_sha256"] and trial["run_id"] == audit["run_id"],
            "Trial identity differs from the published audit")
    for name, sha in trial["files"].items():
        require(digest(folder / name) == sha, "Changed recording: " + str(folder / name))
    require(trial["world_sha256"] == audit["world_sha256"] == trial["files"]["world.sdf"], "Wrong world")
    top, radii, masses, weight = floor_geometry(ET.parse(folder / "world.sdf").find("world"))
    require(masses == audit["sdf_mass_kg"] and near(weight, audit["loaded_weight_n"]) and
            all(near(sum(trial["mass_readback_kg"][name].values()), mass) for name, mass in masses.items()),
            "SDF, Gazebo and report disagree on the mass or weight")
    with (folder / "trace.csv").open(newline="", encoding="utf-8") as stream:
        trace = list(csv.DictReader(stream))
    raw_poses = compressed(folder / "poses.json.gz")
    require(raw_poses["run_id"] == trial["run_id"], "Poses from a different run")
    gate = plan["measured_outcomes"]
    poses = motion(raw_poses["frames"], raw_poses["link_order"], top, radii, gate["wheel_lift_gap_m"])
    moving = [p for p in poses if p["t"] >= plan["warmup_s"] - 1e-9]
    rear_peak = max(moving, key=lambda p: p["gaps"]["rl"])
    metrics = audit["motion"]
    require(near(rear_peak["gaps"]["rl"], metrics["maximum_wheel_floor_gap_m"]["rl"], 1e-12)
            and rear_peak["t"] == metrics["maximum_gap_time_s"]["rl"], "Rear tire gap disagrees with poses")
    require(sum(p["gaps"]["rl"] > gate["wheel_lift_gap_m"] for p in moving) ==
            metrics["samples_above_wheel_gap"]["rl"], "Rear tire threshold count disagrees with poses")
    forces, _ = wheel_packets(folder)
    calibration = force_window(forces, *gate["static_calibration_window_s"], weight)
    turning = turn_window(poses, gate["turn_comparison_yaw_deg"])
    check_record(audit["static_calibration"], calibration)
    check_record(metrics["comparison_segment"], turning)
    check_record(metrics["comparison_normal_load_n"], force_window(forces, *turning["time_s"], weight))
    return dict(audit=audit, trial_sha256=audit["trial_sha256"], files=trial["files"],
                motion=encode_motion(trace, poses, trial), forces=encode_forces(forces),
                heading_bins=heading_bins(trace, forces), native=source_events(folder, trial, trace, audit))


def repeat_metrics(run):
    m = run["motion"]
    return dict(inside_mean_n=m["comparison_normal_load_n"]["inside_mean_n"],
                outside_mean_n=m["comparison_normal_load_n"]["outside_mean_n"],
                max_abs_roll_deg=m["maximum_base_roll_deg"], max_abs_pitch_deg=m["maximum_base_pitch_deg"],
                max_rl_gap_mm=1000*m["maximum_wheel_floor_gap_m"]["rl"],
                rl_samples_above_gap=m["samples_above_wheel_gap"]["rl"],
                max_rl_above_gap_span_s=m["longest_lifted_sample_span_s"]["rl"],
                mean_ground_speed_mps=m["comparison_segment"]["mean_ground_speed_mps"],
                end_heading_deg=m["end_heading_change_deg"],
                static_total_n=run["static_calibration"]["total_mean_n"],
                pallet_fork_xy_shift_mm=1000*m["maximum_pallet_fork_xy_shift_m"],
                carton_pallet_xy_shift_mm=1000*m["maximum_carton_pallet_xy_shift_m"])


def paired_repeat(name, baseline, measured, trial, known_ids):
    """Compare measured results without assuming that equal inputs must yield equal outcomes."""
    require(measured["run_id"] not in known_ids, "Repeat reuses an existing acquisition ID")
    require(measured["mode"] == baseline["mode"] == "HOST_DIRECT" and measured["guest"] is None,
            "Replication must be an independently acquired host-direct turn")
    require((measured["mode"], measured["initial_height"], measured["step_s"]) == CASES[name]
            and measured["world_sha256"] == baseline["world_sha256"], "Repeat world or timestep mismatch")
    require(measured["sdf_mass_kg"] == baseline["sdf_mass_kg"]
            and measured["loaded_weight_n"] == baseline["loaded_weight_n"], "Repeat load mismatch")
    old, new = repeat_metrics(baseline), repeat_metrics(measured)
    return dict(run_id=measured["run_id"], baseline_run_id=baseline["run_id"], step_s=measured["step_s"],
                world_sha256=measured["world_sha256"], trial_sha256=measured["trial_sha256"], files=trial["files"],
                control_samples=measured["control_samples"], physics_steps=measured["verified_physics_steps"],
                outcome=measured["outcome"], baseline_outcome=baseline["outcome"],
                outcomes_agree=measured["outcome"] == baseline["outcome"],
                baseline=old, measured=new, delta={key: value-old[key] for key, value in new.items()})


def replication_summary(runs, plan):
    folder = BASE / RECHECK
    filename = folder / "report.json"
    saved = read(filename)
    plan_sha = digest(BASE / "plan.json")
    require(saved["schema"] == "loadwise-shipping-loaded-turn-audit/1" and saved["plan_sha256"] == plan_sha,
            "Replications differ from the registered plan")
    require(source_sha256(ROOT / "gazebo_bridge/check_shipping_loaded_turn.py") == saved["observer_sha256_lf"],
            "Replications cite a different physical observer")
    by_id = {r["run_id"]: r for r in saved["runs"]}
    require(len(saved["runs"]) == len(by_id) == len(REPEATS), "Missing or duplicate physical repetition")
    known_ids = {r["audit"]["run_id"] for r in runs.values()}
    paired = {}
    for name in REPEATS:
        trial = read(folder / name / "trial.json")
        reference = read(BASE / name / "trial.json")
        for key in ("world_sha256", "plan_sha256", "height", "mode", "control_s", "step_s", "physics_steps",
                    "source_sha256_lf", "donor_run", "donor_pose_seq", "mass_readback_kg", "engine"):
            require(trial[key] == reference[key], "Different physical inputs for " + name + ": " + key)
        measured = inspect(folder / name, plan)
        stored = by_id[measured["run_id"]]
        check_record(stored, measured)
        # Preserve numbers from the checked receipt across platforms with differing libm roundoff.
        paired[name] = paired_repeat(name, runs[name]["audit"], stored, trial, known_ids)
        known_ids.add(measured["run_id"])
    return dict(base=f"{RELATIVE}/{RECHECK}", report_path=f"{RELATIVE}/{RECHECK}/report.json",
                report_sha256=digest(filename), plan_sha256=plan_sha, runs=paired,
                scope="Three fresh host-direct Gazebo Sim 8 / DART acquisitions. Signed differences are fresh minus archived. Each pair uses the same plan, world, load and timestep. The native commands belong to the earlier QNX recordings.")


def build_evidence():
    """Return finite, portable JSON data. Each run keeps its own simulation time origin."""
    report = read(BASE / "report.json")
    require(digest(BASE / "report.json") == REPORT_SHA, "Changed reference physical audit")
    require(digest(BASE / "plan.json") == report["plan_sha256"], "Changed registered plan")
    plan = read(BASE / "plan.json")
    by_id = {r["run_id"]: r for r in report["runs"]}
    require(len(by_id) == len(CASES), "Expected six distinct recordings")
    runs = {}
    for name in CASES:
        folder = BASE / name
        runs[name] = read_run(folder, plan, by_id.pop(read(folder / "trial.json")["run_id"]))
    require(not by_id, "Missing registered recording")
    low, high = (runs["direct-" + h]["audit"] for h in ("low", "high"))
    def inside(audit):
        return audit["motion"]["comparison_normal_load_n"]["inside_mean_n"]
    sources = dict(base=RELATIVE, revision=REVISION, report_sha256=REPORT_SHA, plan_sha256=report["plan_sha256"],
                   repository_url=f"https://github.com/jeerun/loadwise-rover/tree/{REVISION}/{RELATIVE}",
                   plan_path=RELATIVE+"/plan.json", report_path=RELATIVE+"/report.json",
                   audit_source="gazebo_bridge/check_shipping_loaded_turn.py",
                   audit_source_sha256_lf=report["observer_sha256_lf"],
                   fields={
                       "trace.csv": "Header at line 1, controller sequence n at line n+1. Time in simulation seconds. forward_mps is signed body-forward ground velocity.",
                       "poses.json.gz": "frames[n-1], same seq/time as trace. The tire collision shape is a sphere. Gap = wheel_rl sphere centre world z minus SDF radius minus floor top. Angles come from the base quaternion and are checked against trace angles.",
                       "contact-packets.json.gz": "Original Gazebo contact protobufs grouped by solver timestamp in nanoseconds. The positive floor-side world-z reaction (N) is checked against the opposite tire-side wrench. Duplicate publications are counted once.",
                       "wire.json.gz": "Native runs only. Array index n-1 holds request, command and sequence n. Elapsed host round-trip time is a separate clock.",
                       "world.sdf": "Sum each dynamic model's link inertial masses. Weight is the total times the magnitude of vertical gravity.",
                       "report.json": "runs[] by run_id; static_calibration, motion, outcome and authorization retain the registered audit values.",
                   },
                   timing="Motion samples are collected at 50 Hz. Reactions keep their independent solver timestamps; a null wheel has no recorded force at that instant.",
                   bins="Each 5-degree bin contains complete simultaneous four-wheel observations with positive speed and left curvature setpoints. Only heading is linearly interpolated between surrounding pose observations. Empty bins have null means.",
                   precision="Simulation time is in seconds. Solver ticks resolve to nanoseconds, wheel reactions and bin means to 1e-8 N, displayed pose angles and geometric gap to 1e-10 degrees and mm.")
    return dict(schema="loadwise-shipping-turn-evidence/1", columns=dict(motion=MOTION, forces=FORCES),
                plan=plan, runs=runs, sources=sources, replication=replication_summary(runs, plan),
                comparison=dict(inside_high_minus_low_n=inside(high)-inside(low),
                                static_loaded_mass_kg=sum(low["sdf_mass_kg"].values()),
                                window_deg=plan["measured_outcomes"]["turn_comparison_yaw_deg"]))


def encode(evidence):
    return json.dumps(evidence, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode("utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, help="Write the compact chart dataset")
    parser.add_argument("--check", action="store_true", help="Validate sources and optionally compare an existing --out")
    args = parser.parse_args()
    if not (args.out or args.check):
        parser.error("Specify --out, --check, or both.")
    data = build_evidence()
    raw = encode(data)
    if args.out:
        if args.check:
            check_record(read(args.out), data)
        else:
            args.out.parent.mkdir(parents=True, exist_ok=True)
            args.out.write_bytes(raw + b"\n")
    print("PASS", len(data["runs"]), "archived runs,", len(data["replication"]["runs"]),
          "physical repetitions,", len(raw), "bytes of chart data")
