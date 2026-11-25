"""Measure a loaded truck's turn using free-body poses and paired Gazebo contact wrenches."""
import argparse
import base64
from bisect import bisect_left, bisect_right
from collections import Counter, defaultdict
import csv
import json
import math
from pathlib import Path
from statistics import mean
import xml.etree.ElementTree as ET

from gazebo_bridge.check_forklift import body, rotate
from gazebo_bridge.check_scale_calibration import messages
from gazebo_bridge.check_shipping_mobile_pick import WHEELS
from gazebo_bridge.check_shipping_pick import compressed, digest, near, numbers, offset, read, require
from scripts.evidence_compare import check_record
from scripts.provenance import source_sha256


ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "results/endurance-v2/shipping-loaded-turn"
GROUND = "ground::floor::ground"
TIRE = {"rover::wheel_" + w + "::tire": w for w in WHEELS}
DECK = "pallet::load::deck"
SUPPORT = {
    "left_tine": frozenset((DECK, "rover::fork::tine_left")),
    "right_tine": frozenset((DECK, "rover::fork::tine_right")),
    "carton": frozenset((DECK, "selected_carton::parcel::box")),
}
CASES = {
    "direct-low": ("HOST_DIRECT", "low", .001),
    "direct-high": ("HOST_DIRECT", "high", .001),
    "native-low": ("QNX", "low", .001),
    "native-high": ("QNX", "high", .001),
    "direct-low-fine": ("HOST_DIRECT", "low", .0005),
    "direct-high-fine": ("HOST_DIRECT", "high", .0005),
}


def wheel_packets(folder):
    forces = defaultdict(dict)
    support = defaultdict(set)
    for encoded in compressed(folder / "contact-packets.json.gz"):
        for time, names, vertical in messages(base64.b64decode(encoded, validate=True)):
            tick = round(time * 1e9)
            pair = frozenset(names)
            for label, expected in SUPPORT.items():
                if pair == expected:
                    support[label].add(tick)
            if GROUND not in pair or not pair.intersection(TIRE):
                continue
            require(vertical is not None and len(vertical) == 2, "Missing paired vertical tire wrenches")
            require(all(math.isfinite(v) for v in vertical) and abs(sum(vertical)) < 1e-5,
                    "Wheel-floor action and reaction do not balance")
            ground_index = names.index(GROUND)
            wheel = TIRE[names[1 - ground_index]]
            # gz-physics/DART encodes opposite signed forces for the horizontal
            # floor and tire. The floor side is positive for compression here.
            load = vertical[ground_index]
            require(load >= -1e-6, "Unexpected negative compressive force on the floor")
            existing = forces[tick].get(wheel)
            require(existing is None or near(existing, load, 1e-5), "Conflicting duplicate tire reaction")
            forces[tick][wheel] = load
    return sorted((t * 1e-9, values) for t, values in forces.items()), {
        label: sorted(t * 1e-9 for t in support[label]) for label in SUPPORT
    }


def force_window(series, start, end, weight, retention_s=.010):
    rows = [(t, values) for t, values in series if start - 1e-9 <= t <= end + 1e-9]
    complete = [(t, values) for t, values in rows if len(values) == len(WHEELS)]
    ticks = [t for t, _ in complete]
    gaps = [b - a for a, b in zip([start] + ticks, ticks + [end])]
    summary = dict(window_s=[start, end], unique_solver_times_with_tire_contact=len(rows),
                   all_four_wrenches=len(complete), max_all_four_sample_gap_s=max(gaps),
                   expected_10ms_buckets=math.floor((end + 1e-9) / retention_s)
                   - math.floor((start + 1e-9) / retention_s) + 1,
                   occupied_all_four_10ms_buckets=len({math.floor((t + 1e-9) / retention_s) for t in ticks}),
                   missing_wheels_at_recorded_times={w: sum(w not in vals for _, vals in rows) for w in WHEELS})
    if not complete:
        return {**summary, "wheel_mean_n": None, "inside_mean_n": None, "outside_mean_n": None,
                "total_mean_n": None, "relative_weight_error": None}
    # Only simultaneous four-wheel observations can be summed. An absent
    # message has no measured value, and is never silently replaced by zero.
    loads = {w: [vals[w] for _, vals in complete] for w in WHEELS}
    means = {w: mean(v) for w, v in loads.items()}
    total = sum(means.values())
    inside = means["fl"] + means["rl"]
    outside = means["fr"] + means["rr"]
    return {**summary, "wheel_mean_n": means, "wheel_min_n": {k: min(v) for k, v in loads.items()},
            "wheel_max_n": {k: max(v) for k, v in loads.items()}, "inside_mean_n": inside,
            "outside_mean_n": outside, "outside_minus_inside_mean_n": outside - inside,
            "total_mean_n": total, "relative_weight_error": abs(total - weight) / weight}


def floor_geometry(scene):
    truck = scene.find("model[@name='rover']")
    free = {m.get("name"): m for m in scene.findall("model") if m.findtext("static", "false") not in ("1", "true")}
    require(set(free) == {"rover", "pallet", "selected_carton"} and not scene.findall("joint"),
            "Expected three independently simulated bodies")
    require(not any(free[n].findall("joint") for n in ("pallet", "selected_carton")), "Constrained freight")
    require(not any(j.findtext("parent") == "world" for j in truck.findall("joint")), "World-constrained truck")
    masses = {n: sum(float(i.text) for i in m.findall("link/inertial/mass")) for n, m in free.items()}
    require(all(near(masses[n], v) for n, v in {"rover": 84, "pallet": 4, "selected_carton": 12}.items()),
            "Trial does not use the registered loaded truck")
    floor = scene.find("model[@name='ground']")
    link = floor.find("link[@name='floor']")
    collision = link.find("collision[@name='ground']")
    top = sum(offset(e)[2] for e in (floor, link, collision)) + numbers(collision.findtext("geometry/box/size"))[2] / 2
    radii = {}
    for w in WHEELS:
        tire = truck.find(f"link[@name='wheel_{w}']/collision[@name='tire']")
        require(not any(offset(tire)), "Tire center is offset from measured wheel link")
        radii[w] = float(tire.findtext("geometry/sphere/radius"))
    gravity = numbers(scene.findtext("gravity"))
    require(gravity[:2] == [0., 0.] and gravity[2] < 0., "Expected vertical gravity")
    return top, radii, masses, sum(masses.values()) * -gravity[2]


def motion(frames, order, floor_z, radii, gap_limit):
    data = []
    previous_heading = None
    yaw_delta = 0.
    for f in frames:
        pose = {group: dict(zip(names, f["poses"][group], strict=True)) for group, names in order.items()}
        for parts in pose.values():
            for p in parts.values():
                require(len(p) == 7 and all(math.isfinite(v) for v in p) and near(math.hypot(*p[3:]), 1., 1e-5),
                        "Invalid world transform")
        base, fork = (pose["rover"][n] for n in ("base", "fork"))
        pallet, carton = pose["pallet"]["load"], pose["selected_carton"]["parcel"]
        x, y, z, w = base[3:]
        heading = math.atan2(2 * (w*z + x*y), 1 - 2 * (y*y + z*z))
        roll = math.atan2(2 * (w*x + y*z), 1 - 2 * (x*x + y*y))
        pitch = math.asin(max(-1., min(1., 2 * (w*y - z*x))))
        if previous_heading is not None:
            yaw_delta += math.remainder(heading - previous_heading, 2 * math.pi)
        previous_heading = heading
        gaps = {name: pose["rover"]["wheel_" + name][2] - radius - floor_z for name, radius in radii.items()}
        data.append(dict(t=f["time_s"], seq=f["seq"], xy=base[:2], yaw=yaw_delta, roll=roll, pitch=pitch,
                         overturned=rotate(base[3:], [0., 0., 1.])[2] <= 0., gaps=gaps,
                         lifted=[k for k, gap in gaps.items() if gap > gap_limit],
                         pallet_local=body(fork, [pallet[:3]])[0], carton_local=body(pallet, [carton[:3]])[0]))
    return data


def longest_sample_span(times, dt):
    best = 0.
    if times:
        start = last = times[0]
        for time in times[1:]:
            if time - last > dt * 1.01:
                start = time
            best = max(best, time - start)
            last = time
    return best


def distance(a, b):
    return math.dist(a["xy"], b["xy"])


def turn_window(samples, limits):
    bounds = []
    for target in limits:
        hit = next((i for i, s in enumerate(samples) if math.degrees(s["yaw"]) >= target), None)
        if hit is None:
            return None
        bounds.append(hit)
    a, b = bounds
    path_m = sum(distance(left, right) for left, right in zip(samples[a:b], samples[a+1:b+1]))
    if b <= a or path_m < .001:
        return None
    first, last = samples[a], samples[b]
    interval = last["t"] - first["t"]
    return dict(time_s=[first["t"], last["t"]], observed_yaw_deg=[math.degrees(s["yaw"]) for s in (first, last)],
                path_m=path_m, mean_ground_speed_mps=path_m / interval,
                observed_curvature_per_m=(last["yaw"] - first["yaw"]) / path_m)


def supported(samples, contacts, window_s):
    counts = Counter()
    for row in samples:
        for label, timestamps in contacts.items():
            a = bisect_left(timestamps, row["t"] - window_s - 1e-9)
            b = bisect_right(timestamps, row["t"] + 1e-9)
            counts[label] += b > a
    return dict(observations=len(samples), preceding_s=window_s,
                with_contact={label: counts[label] for label in SUPPORT})


def check_actuation(folder, trial, trace, radius):
    journal = compressed(folder / "actuation.json.gz")
    require(journal["columns"] == ["iteration", "source_seq", "each_wheel_torque_nm",
                                   *["steer_" + k + "_nm" for k in WHEELS], "mast_force_n"],
            "Unknown actuation journal columns")
    spec = read(ROOT / "results/endurance-v2/shipping-pallet-matrix/plan.json")
    stride = round(trial["control_s"] / trial["step_s"])
    maximum_drive = max(spec["drive_force_limit_n"], spec["brake_force_limit_n"])
    rows = journal["rows"]
    require(len(rows) == trial["physics_steps"] == stride * len(trace), "Missing physics actuation")
    for i, (iteration, seq, wheel, *steer_mast) in enumerate(rows):
        require(iteration == i and seq == i // stride and len(steer_mast) == 5, "Shifted effort journal")
        drive, lift = (float(trace[seq-1][k]) for k in ("drive_force_n", "mast_force_n")) if seq else (0., 0.)
        require(abs(drive) <= maximum_drive and abs(lift) <= spec["mast_force_limit_n"]
                and all(abs(f) <= 2. for f in steer_mast[:4]), "Nonfinite or unbounded actuator effort")
        require(near(wheel, drive * radius / 4) and near(steer_mast[4], lift), "Applied drive or lift differs from trace")
    return len(rows)


def native_session(folder, trial, trace):
    if trial["mode"] != "QNX":
        return None
    native = read(folder / "native.json")
    run = trial["run_id"]
    world = trial["world_sha256"]
    require(native["mode"] == "QNX" and native["status"] == "complete" and native["pid"] > 1 and
            native["run_id"] == run and native["world_sha256"] == world and
            native["guest_elf_sha256"] == native["build"]["elf_sha256"] and
            native["end"] == f"LWLT1 END {run} {len(trace)}", "Mismatched native producer evidence")
    wire = compressed(folder / "wire.json.gz")
    require(len(wire) == len(trace), "Incomplete native command history")
    for seq, (packet, row) in enumerate(zip(wire, trace), 1):
        request = packet["request"].split()
        answer = packet["command"].split()
        inputs = [float(row[k]) for k in ("time_s", "requested_speed_mps", "requested_curvature_inv_m",
                                          "speed_mps", "mast_m", "mast_mps")]
        output = [float(row[k]) for k in ("approved_speed_mps", "approved_curvature_inv_m", "mast_goal_m")]
        require(packet["seq"] == seq and request[:4] == ["LWLT1", run, world, str(seq)] and
                list(map(float, request[4:])) == inputs, "Native observation and plant trace disagree")
        require(answer[:5] == ["LWLT1", "C", run, str(seq), row["reason"]] and
                list(map(float, answer[5:])) == output, "Native approval and actually accepted setpoint differ")
    return dict(guest_elf_sha256=native["guest_elf_sha256"], pid=native["pid"], recorded_replies=len(wire))


def inspect(folder, plan):
    trial = read(folder / "trial.json")
    require(trial["schema"] == "loadwise-shipping-loaded-turn-trial/1", "Unexpected study")
    for name, value in trial["files"].items():
        require(digest(folder / name) == value, f"Changed recording in {folder.name}: {name}")
    require(source_sha256(BASE / "plan.json") == trial["plan_sha256"], "Trial differs from registered experiment")
    require(trial["world_sha256"] == digest(folder / "world.sdf"), "Wrong physical model")
    for name, value in trial["source_sha256_lf"].items():
        require(source_sha256(ROOT / name) == value, "Changed acquisition source: " + name)
    scene = ET.parse(folder / "world.sdf").find("world")
    top, radii, masses, weight = floor_geometry(scene)
    require(all(near(sum(trial["mass_readback_kg"][n].values()), m) for n, m in masses.items()),
            "Runtime masses differ from SDF masses")
    for name in ("pallet", "selected_carton"):
        g = trial["free_body_gravity"][name]
        require(near(g["mass_kg"], masses[name]) and len(g["world_force_n"]) == 3 and
                all(near(v * masses[name], actual) for v, actual in zip(numbers(scene.findtext("gravity")), g["world_force_n"])),
                "Incorrect applied weight for independent free load: " + name)
    track = compressed(folder / "poses.json.gz")
    require(track["run_id"] == trial["run_id"], "Pose data bound to different acquisition")
    with (folder / "trace.csv").open(newline="", encoding="utf-8") as stream:
        trace = list(csv.DictReader(stream))
    dt = plan["controller_step_s"]
    gate = plan["measured_outcomes"]
    frames = motion(track["frames"], track["link_order"], top, radii, gate["wheel_lift_gap_m"])
    require(len(frames) == len(trace) == trial["samples"] == round(plan["end_s"] / dt),
            "Incomplete pose/control history")
    for i, (frame, row) in enumerate(zip(frames, trace), 1):
        require(frame["seq"] == int(row["seq"]) == i and near(frame["t"], i * dt) and
                near(float(row["time_s"]), frame["t"]), "Pose and trace clock disagree")
    nsteps = check_actuation(folder, trial, trace, radii["fl"])
    guest = native_session(folder, trial, trace)
    forces, contacts = wheel_packets(folder)
    calibration = force_window(forces, *gate["static_calibration_window_s"], weight)
    require(calibration["all_four_wrenches"] > 0 and calibration["max_all_four_sample_gap_s"] < .071,
            "Insufficient simultaneous wheel-wrench calibration records")
    require(calibration["relative_weight_error"] <= gate["static_vertical_force_relative_error_limit"],
            "Loaded stationary tire reactions disagree with free-body weight")
    match = turn_window(frames, gate["turn_comparison_yaw_deg"])
    curve_load = force_window(forces, *match["time_s"], weight) if match is not None else None
    since_start = next(i for i, s in enumerate(frames) if s["t"] >= plan["warmup_s"] - 1e-9)
    driving = frames[since_start:]
    rest = [s for s in driving if s["t"] >= plan["end_s"] - gate["rest_window_s"] - 1e-9]
    stopped_peak = max(distance(a, b) / (b["t"]-a["t"]) for a, b in zip(rest, rest[1:]))
    first = driving[0]
    wheel_gaps = {w: max(s["gaps"][w] for s in driving) for w in WHEELS}
    gap_times = {w: max(driving, key=lambda s: s["gaps"][w])["t"] for w in WHEELS}
    airborne = {w: longest_sample_span([s["t"] for s in driving if w in s["lifted"]], dt) for w in WHEELS}
    observed = supported(driving, contacts, .070)
    counts = Counter(len(values) for t, values in forces if driving[0]["t"] <= t <= driving[-1]["t"])
    peak_yaw = max(math.degrees(s["yaw"]) for s in driving)
    request = next((i for i, r in enumerate(trace[since_start:], since_start)
                    if abs(float(r["requested_speed_mps"])) > .001), None)
    stop = next((r for r in trace[request+1:] if float(r["requested_speed_mps"]) == 0.), None) if request is not None else None
    entered = next((i for i, r in enumerate(trace[since_start:], since_start)
                    if abs(float(r["approved_curvature_inv_m"])) > .001), None)
    verdict = dict(corner_exercised=peak_yaw >= gate["corner_exercised_min_yaw_deg"],
                   stopped=stopped_peak < gate["rest_max_horizontal_speed_mps"],
                   overturned=any(s["overturned"] for s in driving),
                   sustained_wheel_lift=any(s >= gate["sustained_lift_s"] - 1e-9 for s in airborne.values()))
    metrics = dict(peak_heading_change_deg=peak_yaw, end_heading_change_deg=math.degrees(driving[-1]["yaw"]),
                   maximum_base_roll_deg=max(abs(math.degrees(s["roll"])) for s in driving),
                   maximum_base_pitch_deg=max(abs(math.degrees(s["pitch"])) for s in driving),
                   stopping_window_peak_horizontal_speed_mps=stopped_peak,
                   maximum_wheel_floor_gap_m=wheel_gaps, maximum_gap_time_s=gap_times,
                   samples_above_wheel_gap={w: sum(w in s["lifted"] for s in driving) for w in WHEELS},
                   longest_lifted_sample_span_s=airborne,
                   maximum_pallet_fork_xy_shift_m=max(math.dist(s["pallet_local"][:2], first["pallet_local"][:2]) for s in driving),
                   maximum_carton_pallet_xy_shift_m=max(math.dist(s["carton_local"][:2], first["carton_local"][:2]) for s in driving),
                   maximum_pallet_fork_z_change_m=max(abs(s["pallet_local"][2] - first["pallet_local"][2]) for s in driving),
                   maximum_carton_pallet_z_change_m=max(abs(s["carton_local"][2] - first["carton_local"][2]) for s in driving),
                   observed_support=observed,
                   solver_wheel_sample_counts_by_contact_count={str(n): counts[n] for n in range(1, 5)},
                   comparison_segment=match, comparison_normal_load_n=curve_load)
    authority = dict(reason_counts=dict(Counter(r["reason"] for r in trace)),
                     first_turn_request_s=float(trace[request]["time_s"]) if request is not None else None,
                     stop_request_s=float(stop["time_s"]) if stop is not None else None,
                     first_curve_approval_s=float(trace[entered]["time_s"]) if entered is not None else None,
                     mast_at_first_curve_approval_m=float(trace[entered]["mast_m"]) if entered is not None else None)
    return dict(run_id=trial["run_id"], mode=trial["mode"], initial_height=trial["height"], step_s=trial["step_s"],
                world_sha256=trial["world_sha256"], trial_sha256=digest(folder / "trial.json"),
                control_samples=len(trace), verified_physics_steps=nsteps, sdf_mass_kg=masses, loaded_weight_n=weight,
                static_calibration=calibration, motion=metrics, outcome=verdict, authorization=authority, guest=guest)


def report(folders):
    plan = read(BASE / "plan.json")
    runs = [inspect(f, plan) for f in folders]
    require(len({r["run_id"] for r in runs}) == len(runs), "Repeated run identity")
    return dict(schema="loadwise-shipping-loaded-turn-audit/1", plan_sha256=source_sha256(BASE / "plan.json"),
                observer_sha256_lf=source_sha256(__file__), runs=runs)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folders", type=Path, nargs="*", help="Default: both direct and QNX heights plus both finer direct runs")
    parser.add_argument("--report", type=Path)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    measured = report(args.folders or [BASE / name for name in CASES])
    if not args.folders:
        for case, run in zip(CASES, measured["runs"], strict=True):
            require((run["mode"], run["initial_height"], run["step_s"]) == CASES[case], f"Incorrect experiment at {case}")
        low, high, native_low, native_high, fine_low, fine_high = measured["runs"]
        require(low["world_sha256"] == native_low["world_sha256"] and high["world_sha256"] == native_high["world_sha256"]
                and len({r["world_sha256"] for r in (low, high, fine_low, fine_high)}) == 4,
                "The native comparison must use its actual matched physical world")
    if args.check:
        check_record(read(args.report or BASE / "report.json"), measured)
        print("PASS", len(measured["runs"]), "independent wheel-force, pose, actuation and command histories")
    elif args.report:
        with args.report.open("x", encoding="utf-8", newline="\n") as stream:
            stream.write(json.dumps(measured, indent=2, allow_nan=False) + "\n")
    else:
        print(json.dumps(measured, indent=2, allow_nan=False))
