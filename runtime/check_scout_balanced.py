"""Summarise and verify the trials of the balanced scout with guided hands: the whole factory transfer and the loaded falls.

A fall is measured as in runtime/check_scout_arm.py. A transfer is measured with the predicates registered for the
factory handling course in results/scout-live/handling/plan.json: lift, passage through the doorway while holding,
deposit on the receiving support and full qualification, from link poses and named solver contacts.

`--check` needs only Python and a host build of the governor. It checks every kept file against its digest, rebuilds each
recorded world from the model source, recomputes the summary of every kept recording, replays every native exchange
through the reference law and the host build, and compares the result with the stored audit.
"""
import argparse
import gzip
import hashlib
import json
import math
from pathlib import Path
import shutil
import sys
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from gazebo_bridge.check_factory_handling import crossing
from gazebo_bridge.check_scout_place import bounds, gap, near_fraction
from runtime import check_scout_arm as arm
from runtime.check_scout_arm import (DIRECTIONS, GUIDE_SHAPES, HAND_SHAPES, NATIVE_KEPT, POLICIES, PROOF, RAW, TIMES, compact_contacts, contact_times,
                                     helpers, plain, sha, short, step_name, write_json, yaw_deg)
from runtime.check_scout_qnx import (CONFIG_FIELDS, GUEST_CHECKS, HOST_BINARY, PHASES, SOURCES, ReferenceLaw, config_line, local_runner,
                                     parse_command, registered_config, sample_line)
from scripts.evidence_compare import check_record
from scripts.provenance import source_sha256
from sim.scout_floor_handling import PLAN as FACTORY_PLAN

STUDY = ROOT / "results/scout-balanced"
PLAN = STUDY / "plan.json"
BASE = ROOT / "results/scout-combined/plan.json"
MASSES_G, STEPS, NATIVE_STEPS, PLACE_REPEATS = (2, 4, 8), (.002, .001, .0005), (.002, .001), 2
NEVER_S = 1000.0
HOST_KEPT = ("combined.json", TIMES)
HOST_RECORDING = ("world.sdf", "control.ndjson.gz")     # Also kept for the first host run of each cell at the finest step.
ITEM, SOURCE, RECEIVER = "specimen::specimen::loose", "source_table::source::support", "receiving_table::receiver::support"
PADS = ("balance_scout::pad_l::", "balance_scout::pad_r::")
WALLS = ("north_wall::", "south_wall::")
WALL_Y_M = .16      # The doorway is 320 mm wide. Clearance is measured to its two faces, as in the registered audit.
SCHEMAS = {"fall": "factory-arm-recovery/1", "place": "factory-arm-place/1"}


def host_runs():
    """Registered order. Yields the folder name and what the run is: (course, key, step, repeat)."""
    for repeat in range(1, PLACE_REPEATS + 1):
        for step in STEPS:
            for mass in MASSES_G:
                yield f"place-{mass}g-{step_name(step)}-r{repeat}", "place", mass, step, repeat
    for step in STEPS:
        for direction in DIRECTIONS:
            for policy in POLICIES:
                yield f"fall-{direction}-{policy}-{step_name(step)}", "fall", (direction, policy), step, 1


def native_runs():
    for mass in MASSES_G:
        for step in NATIVE_STEPS:
            yield "place", mass, step
    for direction in DIRECTIONS:
        for policy in POLICIES:
            for step in NATIVE_STEPS:
                yield "fall", (direction, policy), step


def native_folder(course, key, step):
    if course == "place":
        return STUDY / "native" / "place" / f"{key}g-{step_name(step)}"
    return STUDY / "native" / "fall" / key[0] / f"{key[1]}-{step_name(step)}"


def keeps_recording(step, repeat):
    return step == STEPS[-1] and repeat == 1


def place_config():
    values = registered_config()
    values[CONFIG_FIELDS.index("disturbance_start_s")] = NEVER_S
    return values


def source_recorded(name, expected):
    """A recorded source digest is met by the current file or by a snapshot kept with the study."""
    if source_sha256(ROOT / name) == expected:
        return True
    snapshot = STUDY / "sources" / (Path(name).name + ".gz")
    return snapshot.is_file() and hashlib.sha256(gzip.decompress(snapshot.read_bytes()).replace(b"\r\n", b"\n")).hexdigest() == expected


def registered(folder, meta, plan, course):
    """A run of the registered study: its plan, its start after the registration, its sources and a world that is byte for byte the model."""
    from gazebo_bridge.scout_balanced_model import balanced_world
    world = (Path(folder) / "world.sdf").read_bytes()
    key = f"{meta['mass_g']}g-{step_name(meta['step_s'])}"
    if (meta["schema"] != SCHEMAS[course] or meta["course"] != course or meta["model"] != "balanced"
            or meta["plan_sha256_lf"] != source_sha256(PLAN) or meta["started_utc"][:19] <= plan["registered_utc"][:19]
            or meta["base_plan_sha256_lf"] != source_sha256(BASE) or meta["factory_plan_sha256_lf"] != source_sha256(FACTORY_PLAN)
            or not all(source_recorded(*item) for item in meta["source_sha256_lf"].items())
            or plan["model"]["world_sha256"][key] != hashlib.sha256(world).hexdigest()
            or balanced_world(meta["step_s"], meta["mass_g"])[0] != world):
        raise ValueError("The run does not belong to the registered study or its world is not the registered model: " + str(folder))


def summarise_fall(folder, h=None, plan=None):
    """The measures of one fall. With the plan the run also has to be a registered run of this study."""
    folder = Path(folder)
    summary = arm.summarise(folder, h)
    if plan is not None:
        registered(folder, json.loads((folder / "combined.json").read_bytes()), plan, "fall")
    return summary


def summarise_place(folder, h=None, plan=None):
    """The measures of one transfer from its control journal, its world and its contact times."""
    h = h or helpers()
    folder = Path(folder)
    meta = json.loads((folder / "combined.json").read_bytes())
    if meta["schema"] != SCHEMAS["place"] or meta["status"] != "complete" or meta["phase_at_end"] != "handling":
        raise ValueError("Not a complete transfer")
    factory = json.loads(FACTORY_PLAN.read_bytes())
    a, windows = factory["acceptance"], factory["windows_s"]
    for name in ("world.sdf", "control.ndjson.gz"):
        if sha(folder / name) != meta["artifact_sha256"][name]:
            raise ValueError("Changed artifact: " + name)
    if plan is not None:
        registered(folder, meta, plan, "place")
    world = (folder / "world.sdf").read_bytes()
    scene = ET.fromstring(world).find("world")
    robot, specimen = scene.find("model[@name='balance_scout']"), scene.find("model[@name='specimen']")
    if (round(float(specimen.findtext("link/inertial/mass"))*1000, 9) != meta["mass_g"] or specimen.findall("joint")
            or any("specimen" in (joint.findtext(end) or "") for joint in scene.iter("joint") for end in ("child", "parent"))):
        raise ValueError("The world does not hold a loose specimen of the stated mass")
    item_shape = ((0., 0., 0.), [float(v) for v in specimen.findtext("link/collision/geometry/box/size").split()])
    moving = [("specimen", "loose", item_shape)]
    for link in robot.findall("link"):
        for collision in link.findall("collision"):
            pose = [float(v) for v in collision.findtext("pose", "0 0 0 0 0 0").split()]
            geometry = collision.find("geometry")[0]
            if any(pose[3:]):
                raise ValueError("Expected unrotated collision shapes")
            extent = float(geometry.findtext("radius")) if geometry.tag == "sphere" else [float(v) for v in geometry.findtext("size").split()]
            moving.append((link.get("name"), collision.get("name"), (pose[:3], extent)))
    if not {short(name) for name in GUIDE_SHAPES | HAND_SHAPES} <= {f"{link}/{shape}" for link, shape, _ in moving}:
        raise ValueError("The world lacks a guide or hand shape")
    rows = [json.loads(line) for line in gzip.decompress((folder / "control.ndjson.gz").read_bytes()).splitlines()]
    if [round(row["time_s"]/factory["control_period_s"]) for row in rows] != list(range(1, round(factory["horizon_s"]/factory["control_period_s"]) + 1)):
        raise ValueError("The control journal does not cover every control tick")
    hits = contact_times(folder, h)
    events, wall_events, obstacle, guide_fixture = {}, 0, {}, {}
    for key, times in sorted(hits.items()):
        if ITEM in key:
            other = key[0] if key[1] == ITEM else key[1]
            for t in times:
                events.setdefault(t, set()).add(other)
        if any(v.startswith(WALLS) for v in key) and any(v == ITEM or v.startswith("balance_scout::") for v in key):
            wall_events += len(times)
        mine = [v for v in key if v.startswith("balance_scout::")]
        if len(mine) == 1:
            other = key[0] if key[1] == mine[0] else key[1]
            if other.startswith((*WALLS, "rover::")):
                obstacle[short(mine[0]) + " on " + short(other)] = [times[0], times[-1]]
            if mine[0] in GUIDE_SHAPES and other.startswith(("source_table::", "receiving_table::")):
                guide_fixture[short(mine[0]) + " on " + short(other)] = [times[0], times[-1]]
    bilateral = [t for t, names in events.items() if all(n.startswith(PADS) for n in names) and all(any(n.startswith(p) for n in names) for p in PADS)]
    subset = lambda lo, hi: [row for row in rows if lo - 1e-9 <= row["time_s"] <= hi + 1e-9]
    nonpad = lambda lo, hi: any(any(not n.startswith(PADS) for n in names) for t, names in events.items() if lo - 1e-9 <= t <= hi + 1e-9)
    start, lift, carry, final = (subset(*windows[key]) for key in ("initial", "lift_proof", "carry_proof", "placed_proof"))
    age = a["contact_event_max_age_s"]
    source_fraction = near_fraction([t for t, names in events.items() if names == {SOURCE}], start, age)
    receiver_fraction = near_fraction([t for t, names in events.items() if names == {RECEIVER}], final, age)
    lift_fraction, carry_fraction = near_fraction(bilateral, lift, age), near_fraction(bilateral, carry, age)
    enter, leave = factory["factory"]["gate_stations_x_m"]
    s0, s1 = factory["factory"]["required_free_item_x_stations_m"]
    gates = [crossing(rows, x, field) for x, field in ((enter, "axle_x_m"), (leave, "axle_x_m"), (s0, "obj_x_m"), (s1, "obj_x_m"))]
    crossed = all(t is not None for t in gates) and gates[0] < gates[1] and gates[2] < gates[3]
    interval = (min(gates[0], gates[2]), max(gates[1], gates[3])) if crossed else None
    gate_fraction = near_fraction(bilateral, subset(*interval), age) if crossed else None
    gate_clear = not nonpad(*interval) if crossed else None
    initial_bottom = sum(row["telemetry"]["obj_low_m"] for row in start)/len(start)
    initial_x = sum(row["telemetry"]["obj_x_m"] for row in start)/len(start)
    clearance = min(row["telemetry"]["obj_low_m"] - row["telemetry"]["source_top_m"] for row in lift)
    rise = min(row["telemetry"]["obj_low_m"] for row in lift) - initial_bottom
    net = min(row["telemetry"]["obj_x_m"] - initial_x for row in final)
    late_axle = max(abs(row["telemetry"]["axle_vx_mps"]) for row in final)
    closest_pad = minimum_wall = shell = math.inf
    footprint, z_gap, peak, final_points, yaw, sideways = True, 0., 0., [], 0., 0.
    wheel_limit = json.loads((ROOT / factory["base_plans"][0]).read_bytes())["controller"]["per_wheel_torque_limit_nm"]
    for row in rows:
        tel, t = row["telemetry"], row["time_s"]
        poses = dict(zip(row["links"], row["poses"], strict=True))
        item = poses["specimen"]
        up = h.up(poses["body"])
        pitch = math.degrees(math.atan2(-up[0], up[2]))
        if (abs(pitch - tel["pitch_deg"]) > 1e-6 or math.dist(item[:3], [tel["obj_x_m"], tel["obj_y_m"], tel["obj_z_m"]]) > 1e-9
                or max(abs(tel["left_torque_nm"]), abs(tel["right_torque_nm"])) > wheel_limit + 1e-9
                or tel["pulse_torque_y_nm"] != 0 or tel["hinge_target_rad"] != 0 or row["phase"] in PHASES):
            raise ValueError(f"Telemetry and poses disagree, or the scout was pushed, at {t} s")
        peak, yaw, sideways = max(peak, abs(pitch)), max(yaw, abs(yaw_deg(poses["body"]))), max(sideways, abs(tel["axle_y_m"]))
        item_box = bounds(item, item_shape)
        in_final = final[0]["time_s"] <= t <= final[-1]["time_s"]
        for link, name, (centre, extent) in moving:
            pose = poses[link]
            if isinstance(extent, float):
                box = [(mid - extent, mid + extent) for mid, _ in bounds(pose, (centre, [0., 0., 0.]))]
            else:
                box = bounds(pose, (centre, extent))
            if box[0][0] <= s1 and box[0][1] >= s0:
                minimum_wall = min(minimum_wall, WALL_Y_M - box[1][1], box[1][0] + WALL_Y_M)
            if (link, name) == ("body", "shell"):
                shell = min(shell, box[2][0])
            if in_final and link in ("pad_l", "pad_r"):
                closest_pad = min(closest_pad, gap(item_box, box))
        if in_final:
            receiver = poses["receiver"]
            footprint &= all(abs(item[j] - receiver[j]) <= factory["receiver"]["size_m"][j]/2 for j in (0, 1))
            z_gap = max(z_gap, abs(tel["obj_low_m"] - tel["receiver_top_m"]))
            final_points.append(item[:3])
    late_speed = max(max(row["telemetry"]["obj_speed_mps"] for row in final),
                     max(math.dist(p, q)/factory["control_period_s"] for p, q in zip(final_points, final_points[1:])))
    drift = max(math.dist(p, final_points[0]) for p in final_points)
    upright = peak <= a["max_abs_scout_pitch_deg"] and shell >= a["min_shell_floor_gap_m"]
    lifted = (source_fraction >= a["min_final_receiver_evidence_fraction"] and rise >= a["min_upward_sample_motion_m"]
              and clearance >= a["min_lift_clearance_m"] and lift_fraction >= a["min_bilateral_evidence_fraction"] and not nonpad(*windows["lift_proof"]))
    passage = bool(crossed and gate_fraction >= a["min_bilateral_evidence_fraction"] and gate_clear
                   and minimum_wall >= a["min_wall_gap_m"] and wall_events == 0)
    in_window = [names for t, names in events.items() if final[0]["time_s"] <= t <= final[-1]["time_s"]]
    receiver_only = all(names == {RECEIVER} for names in in_window)
    deposited = bool(net >= a["min_transfer_x_m"] and footprint and receiver_fraction >= a["min_final_receiver_evidence_fraction"]
                     and receiver_only and z_gap <= a["max_placed_gap_abs_m"] and upright)
    at_rest = bool(closest_pad >= a["min_withdrawn_pad_separation_m"] and late_speed <= a["max_placed_center_speed_mps"]
                   and drift <= a["max_placed_drift_m"] and late_axle <= a["max_late_axle_speed_mps"])
    full = bool(lifted and passage and deposited and at_rest and carry_fraction >= a["min_bilateral_evidence_fraction"]
                and not nonpad(*windows["carry_proof"]))
    floor = sorted(t for t, names in events.items() if any(n.startswith("ground::") for n in names))
    on_pads = sorted(t for t, names in events.items() if any(n.startswith(PADS) for n in names))
    on_receiver = sorted(t for t, names in events.items() if RECEIVER in names)
    leaves_source = max((t for t, names in events.items() if SOURCE in names), default=None)
    names_at_end = set().union(*in_window) if in_window else set()
    rests_on = ("receiver" if names_at_end == {RECEIVER} else "floor" if any(n.startswith("ground::") for n in names_at_end)
                else "hands" if names_at_end and all(n.startswith(PADS) for n in names_at_end)
                else "nothing reported" if not names_at_end else "other: " + ", ".join(sorted(short(n) for n in names_at_end)))
    end, receiver = final_points[-1], dict(zip(rows[-1]["links"], rows[-1]["poses"], strict=True))["receiver"]
    return dict(mass_g=meta["mass_g"], step_s=meta["step_s"], session_id=meta["session_id"], decision_producer=meta["decision_producer"],
                world_sha256=hashlib.sha256(world).hexdigest(), physics_observations=len(rows),
                initial_source_fraction=source_fraction, last_source_contact_s=leaves_source, minimum_lift_rise_m=rise, minimum_lift_clearance_m=clearance,
                lift_bilateral_fraction=lift_fraction, carry_bilateral_fraction=carry_fraction, axle_gate_entry_exit_s=gates[:2],
                item_gate_entry_exit_s=gates[2:], gate_bilateral_fraction=gate_fraction, gate_exclusively_on_pads=gate_clear,
                minimum_wall_clearance_m=minimum_wall, robot_item_wall_contact_events=wall_events, obstacle_contact_spans_s=obstacle,
                guide_fixture_contact_spans_s=guide_fixture, net_specimen_transfer_m=net, last_pad_contact_s=on_pads[-1] if on_pads else None,
                first_receiver_contact_s=on_receiver[0] if on_receiver else None, first_specimen_floor_contact_s=floor[0] if floor else None,
                specimen_rests_on=rests_on, terminal_specimen_world_xyz_m=end,
                terminal_specimen_offset_from_receiver_centre_m=[end[j] - receiver[j] for j in (0, 1)],
                receiver_only_fraction=receiver_fraction, receiver_only_throughout_final=receiver_only, final_center_over_receiver=bool(footprint),
                maximum_final_gap_m=z_gap, peak_specimen_speed_mps=late_speed, final_drift_m=drift, maximum_final_axle_speed_mps=late_axle,
                pad_withdrawal_lower_bound_m=closest_pad, maximum_abs_body_pitch_deg=peak, maximum_abs_yaw_deg=yaw, maximum_abs_axle_y_m=sideways,
                min_shell_clearance_m=shell, final_axle_x_m=rows[-1]["telemetry"]["axle_x_m"],
                registered_lift=bool(lifted), through_door_while_holding=passage, physical_deposit=deposited, hands_withdrawn_and_at_rest=at_rest,
                fully_qualified=full)


def summarise(folder, h=None, plan=None):
    course = json.loads((Path(folder) / "combined.json").read_bytes()).get("course")
    return (summarise_place if course == "place" else summarise_fall)(folder, h, plan)


def place_outcome(s):
    return dict(session_id=s["session_id"], lifted_as_registered=s["registered_lift"], minimum_lift_rise_m=s["minimum_lift_rise_m"],
                last_source_contact_s=s["last_source_contact_s"], through_door_while_holding=s["through_door_while_holding"],
                minimum_wall_clearance_m=s["minimum_wall_clearance_m"], deposited=s["physical_deposit"],
                hands_withdrawn_and_at_rest=s["hands_withdrawn_and_at_rest"], fully_qualified=s["fully_qualified"], specimen_rests_on=s["specimen_rests_on"],
                specimen_past_receiver_centre_m=s["terminal_specimen_offset_from_receiver_centre_m"][0], last_pad_contact_s=s["last_pad_contact_s"],
                first_receiver_contact_s=s["first_receiver_contact_s"], first_specimen_floor_contact_s=s["first_specimen_floor_contact_s"],
                maximum_abs_yaw_deg=s["maximum_abs_yaw_deg"], maximum_abs_axle_y_m=s["maximum_abs_axle_y_m"],
                guide_touched_fixture=bool(s["guide_fixture_contact_spans_s"]), touched_wall_or_carrier=bool(s["obstacle_contact_spans_s"]))


def fall_outcome(s):
    return arm.outcome(s) | dict(yaw_at_disturbance_deg=s["yaw_at_disturbance_deg"], axle_y_at_disturbance_m=s["axle_y_at_disturbance_m"])


def outcome(summary):
    return place_outcome(summary) if "physical_deposit" in summary else fall_outcome(summary)


def record_of(folder, summary, kept, not_kept):
    meta = json.loads((Path(folder) / "combined.json").read_bytes())
    return dict(schema="loadwise-scout-balanced-run/1", course=meta["course"], started_utc=meta["started_utc"], finished_utc=meta["finished_utc"],
                kept=sorted(kept), not_kept_sha256=not_kept, contact_times_sha256=sha(Path(folder) / TIMES), summary=summary)


def retain_host(raw, name, recording):
    """Keep the compact record of one finished host run. The raw recording stays where it is, outside the study."""
    raw, target = Path(raw), STUDY / "host" / name
    h, plan = helpers(), json.loads(PLAN.read_bytes())
    summary = summarise(raw, h, plan)
    meta = json.loads((raw / "combined.json").read_bytes())
    kept = [*HOST_KEPT, *(HOST_RECORDING if recording else ())]
    target.mkdir(parents=True, exist_ok=False)
    (target / TIMES).write_bytes(compact_contacts(raw, h))
    for file in kept:
        if file != TIMES:
            shutil.copyfile(raw / file, target / file)
    write_json(target / "summary.json", record_of(target, summary, kept, {f: d for f, d in meta["artifact_sha256"].items() if f not in kept}))
    if recording:
        check_record(plain(summary), plain(summarise(target, h, plan)))
    return summary


def retain_native(folder, raw_store):
    """Summarise a finished native trial, replace its raw solver packets by the contact times and move the packets out."""
    folder = Path(folder)
    motion = folder / "motion"
    h, plan = helpers(), json.loads(PLAN.read_bytes())
    summary = summarise(motion, h, plan)
    meta = json.loads((motion / "combined.json").read_bytes())
    (motion / TIMES).write_bytes(compact_contacts(motion, h))
    registered_place = folder.resolve().is_relative_to((STUDY / "native").resolve())
    store = Path(raw_store) / ("native-" + ("-".join(folder.resolve().relative_to((STUDY / "native").resolve()).parts) if registered_place else folder.name))
    store.mkdir(parents=True, exist_ok=True)
    shutil.move(str(motion / RAW), str(store / RAW))
    check_record(plain(summary), plain(summarise(motion, h, plan)))
    not_kept = {"motion/" + RAW: meta["artifact_sha256"][RAW]}
    write_json(folder / "summary.json", record_of(motion, summary, NATIVE_KEPT, not_kept))
    return ["summary.json", *("motion/" + name for name in NATIVE_KEPT)], not_kept


def stored(folder, files, h, plan, recompute, course):
    """Check the kept files of one run against its records. Returns the summary, recomputed where the recording is kept."""
    folder = Path(folder)
    record = json.loads((folder.parent if folder.name == "motion" else folder).joinpath("summary.json").read_bytes())
    meta = json.loads((folder / "combined.json").read_bytes())
    summary, where = record["summary"], folder.relative_to(STUDY).as_posix()
    if (record["schema"] != "loadwise-scout-balanced-run/1" or record["course"] != course == meta["course"] or meta["schema"] != SCHEMAS[course]
            or meta["status"] != "complete" or meta["model"] != "balanced" or sorted(record["kept"]) != sorted(files)
            or record["contact_times_sha256"] != sha(folder / TIMES)
            or (summary["session_id"], summary["step_s"]) != (meta["session_id"], meta["step_s"])
            or (record["started_utc"], record["finished_utc"]) != (meta["started_utc"], meta["finished_utc"])
            or meta["plan_sha256_lf"] != source_sha256(PLAN) or meta["started_utc"][:19] <= plan["registered_utc"][:19]
            or not all(source_recorded(*item) for item in meta["source_sha256_lf"].items())):
        raise ValueError("The kept record is not a registered run: " + where)
    for file in files:
        if file not in ("combined.json", TIMES) and sha(folder / file) != meta["artifact_sha256"][file]:
            raise ValueError("Changed artifact: " + where + "/" + file)
    if {Path(key).name: value for key, value in record["not_kept_sha256"].items()} != {f: d for f, d in meta["artifact_sha256"].items() if f not in files}:
        raise ValueError("The record of what is not kept differs from the run: " + where)
    if recompute:
        check_record(summary, plain(summarise(folder, h, plan)))
    return summary


def verify_native(folder, executable=None):
    """One native trial: the journal is the measured state, every reply is the registered law, and the host build agrees."""
    if not __debug__:
        raise RuntimeError("Run the scout verifier with Python assertions enabled.")
    folder = Path(folder)
    motion = folder / "motion"
    receipt = json.loads((folder / "native.json").read_bytes())
    meta = json.loads((motion / "combined.json").read_bytes())
    course = receipt["course"]
    assert receipt["schema"] == "loadwise-scout-balanced-native/1" and receipt["status"] == "completed"
    assert meta["schema"] == SCHEMAS[course] and meta["status"] == "complete" and meta["course"] == course
    assert (receipt["mode"], receipt["step_s"], receipt["mass_g"], receipt["session_id"]) == (meta["mode"], meta["step_s"], meta["mass_g"], meta["session_id"])
    assert receipt.get("direction") == meta.get("direction")
    build, checks = receipt["build"], receipt["guest_checks"]
    assert receipt["guest_identity"]["system"] == "QNX" and build["target"] == "gcc_ntox86_64" and "-ffp-contract=off" in build["flags"]
    assert build["binary_sha256"] == receipt["downloaded_guest_elf_sha256"]
    assert sorted(build["source_lf_sha256"]) == sorted(SOURCES) and all(source_recorded(*item) for item in build["source_lf_sha256"].items())
    assert all(source_recorded(*item) for item in receipt["adapter_lf_sha256"].items()) and receipt["plan_sha256_lf"] == source_sha256(PLAN)
    assert all(checks[key] == expected for key, expected in GUEST_CHECKS.items())
    stalled = checks["stalled_governor"]
    assert stalled["error"] == "ETIMEDOUT" and 95 <= stalled["elapsed_ms"] <= 350 and stalled["wheel_torque_nm"] == 0
    for name, expected in receipt["artifact_sha256"].items():
        assert sha(folder / name) == expected, name
    assert sorted(receipt["artifact_sha256"]) == sorted(["exchange.jsonl.gz", "summary.json", *("motion/" + name for name in NATIVE_KEPT)])
    assert receipt["not_kept_sha256"] == {"motion/" + RAW: meta["artifact_sha256"][RAW]}
    assert receipt["proof_sha256"] == sha(PROOF) and receipt["guest_identity"] == json.loads(PROOF.read_bytes())["guest_identity"]
    values = place_config() if course == "place" else registered_config()
    horizon = json.loads(FACTORY_PLAN.read_bytes())["horizon_s"] if course == "place" else json.loads(BASE.read_bytes())["horizon_s"]
    control = json.loads(BASE.read_bytes())["control_s"]
    config, ack = receipt["configuration"], receipt["acknowledgement"]
    assert config["policy"] == receipt["mode"] and config["request"] == config_line(receipt["mode"], values)
    assert config["values"] == dict(zip(CONFIG_FIELDS, values, strict=True))
    assert (ack["transport"], ack["rest_ticks"], ack["hold_ticks"]) == ("neutrino-msg", 21, 51)
    assert ack["governor_process"] > 0 and ack["intake_process"] > 0 and ack["intake_process"] != ack["governor_process"]
    with gzip.open(folder / "exchange.jsonl.gz", "rt", encoding="ascii") as stream:
        journal = [json.loads(line) for line in stream]
    rows = [json.loads(line) for line in gzip.decompress((motion / "control.ndjson.gz").read_bytes()).splitlines()]
    ticks = round(horizon / control)
    assert len(journal) == len(rows) == ticks == receipt["samples"] == meta["native_ticks"] == meta["bitwise_equal_ticks"]
    shadow = receipt["host_shadow"]
    assert shadow["compared_ticks"] == shadow["equal_ticks"] == shadow["bitwise_equal_ticks"] == ticks
    law = ReferenceLaw(receipt["mode"], values)
    seen = []
    for tick, (entry, row) in enumerate(zip(journal, rows, strict=True), 1):
        tele, native = row["telemetry"], row["native"]
        qx, qy, qz, qw = dict(zip(row["links"], row["poses"], strict=True))["body"][3:]
        # The recorded pitch is the number that was sent to the guest. Recomputed from the pose it agrees to the last bits only.
        pitch = native["pitch_rad"]
        assert abs(pitch - math.atan2(-2*(qx*qz - qw*qy), 1 - 2*(qx*qx + qy*qy))) <= 1e-12
        assert abs(native["pitch_euler_rad"] - math.asin(max(-1., min(1., 2*(qw*qy - qx*qz))))) < 1e-6
        sample = (row["time_s"], tele["axle_x_m"], tele["axle_vx_mps"], native["pitch_euler_rad"], tele["pitch_rate_radps"],
                  tele["target_x_m"], tele["target_vx_mps"], pitch, tele["shell_gap_m"], tele["lever_tip_gap_m"],
                  tele["wheel_gap_abs_m"], tele["left_hinge_rad"], tele["right_hinge_rad"])
        # The request is the measured state of this control tick.
        assert entry["tick"] == native["tick"] == tick == round(row["time_s"] / control)
        assert entry["request"] == sample_line(tick, sample), tick
        # The guest reply is the registered law, bit for bit, and it is the command that reached the joints.
        assert entry["reply"] == law.command(tick, sample), tick
        command = parse_command(entry["reply"])
        assert command["wheel_torque_nm"] == tele["left_torque_nm"] == tele["right_torque_nm"] == native["wheel_torque_nm"]
        assert command["hinge_target_rad"] == tele["hinge_target_rad"] == native["hinge_target_rad"]
        assert abs(command["wheel_torque_nm"]) <= values[4] and command["phase"] == native["phase"]
        assert row["phase"] == command["phase"] if command["phase"] != "handling" else row["phase"] not in PHASES
        seen.append(command["phase"])
    final = parse_command(journal[-1]["reply"])
    events = {key: final[key] for key in ("settled_s", "wheel_catch_s", "recovered_s")}
    assert events == meta["events"] == receipt["events"]
    assert course == "fall" or (set(seen) == {"handling"} and not any(events.values())), "the governor left its handling phase during a transfer"
    # The same C++ on this host must reproduce every archived guest reply.
    payload = "\n".join([config["request"], *(entry["request"] for entry in journal)]) + "\n"
    replay = local_runner(executable or HOST_BINARY)([], payload.encode("ascii"))
    lines = replay.stdout.decode("ascii").splitlines()
    assert replay.returncode == 0 and lines[1:-1] == [entry["reply"] for entry in journal], "host replay differs from the guest"
    times = sorted(entry["host_roundtrip_ns"] for entry in journal)
    assert receipt["host_roundtrip_ms"] == {key: round(times[math.ceil(q*len(times))-1]/1e6, 5) for key, q in (("p50", .5), ("p95", .95), ("max", 1))}
    ipc = receipt["guest_message_passing_ns"]
    assert 0 < ipc["min"] <= ipc["mean"] <= ipc["max"] and receipt["guest_message_passing_samples"] == ticks
    return dict(guest=receipt["guest_identity"], guest_binary_sha256=build["binary_sha256"], transport=ack["transport"], native_replies=ticks,
                replies_equal_to_host_law=ticks, host_replay_replies=len(lines)-2, phases=sorted(set(seen), key=PHASES.index), events=events,
                host_roundtrip_ms=receipt["host_roundtrip_ms"], guest_message_passing_ns=ipc, stalled_governor_ms=stalled["elapsed_ms"])


HEADING_DEG, LINE_M = .1, .001      # Registered bounds on turning and on leaving the line, before anything pushes the scout.


def expectations(place, fall):
    """Each registered expectation with the runs that did not meet it. Nothing here changes a result."""
    def runs(cells):
        listed = [(f"{name}/host-r{i}", name, row) for name, cell in cells.items() for i, row in enumerate(cell["host"], 1)]
        return listed + [(name + "/qnx", name, cell["qnx"]) for name, cell in cells.items() if "qnx" in cell]
    transfers, falls = runs(place), runs(fall)
    missing = lambda rows, test: [label for label, name, row in rows if not test(name, row)]
    mass = lambda name: int(name.split("-")[1].removesuffix("g"))
    held = lambda row: row["held_at_end"] and row["specimen_first_floor_contact_s"] is None
    place_verdict = lambda row: (row["through_door_while_holding"], row["deposited"], row["specimen_rests_on"])
    fall_verdict = lambda row: (row["recovered"], row["held_at_end"], row["specimen_first_floor_contact_s"] is None)
    groups = {}
    for _, name, row in transfers:
        groups.setdefault(name.rsplit("-", 1)[0], set()).add(place_verdict(row))
    for _, name, row in falls:
        groups.setdefault(name.rsplit("-", 1)[0], set()).add(fall_verdict(row))
    native = {name: cell["qnx"] for cells in (place, fall) for name, cell in cells.items() if "qnx" in cell}
    host_verdicts = lambda name: ({place_verdict(row) for row in place[name]["host"]} if name in place else {fall_verdict(row) for row in fall[name]["host"]})
    qnx_verdict = lambda name: place_verdict(native[name]) if name in place else fall_verdict(native[name])
    fine = lambda rows: [r for r in rows if not r[1].endswith("-2ms")]
    light = [r for r in transfers if mass(r[1]) in (2, 4)]
    report = dict(
        straight_at_fine_steps=missing(fine(transfers), lambda name, row: row["maximum_abs_yaw_deg"] <= HEADING_DEG and row["maximum_abs_axle_y_m"] <= LINE_M)
        + missing(fine(falls), lambda name, row: abs(row["yaw_at_disturbance_deg"]) <= HEADING_DEG and abs(row["axle_y_at_disturbance_m"]) <= LINE_M),
        passage=missing(transfers, lambda name, row: row["through_door_while_holding"] and not row["touched_wall_or_carrier"]),
        deposit_2g_4g=missing(light, lambda name, row: row["deposited"]),
        hands_clear_at_fine_steps=missing(fine(light), lambda name, row: row["hands_withdrawn_and_at_rest"]),
        overshoot_8g=missing([r for r in transfers if mass(r[1]) == 8],
                             lambda name, row: not row["deposited"] and row["specimen_rests_on"] == "floor" and row["specimen_past_receiver_centre_m"] > 0),
        lift_predicate_not_met_at_fine_steps=missing(fine(transfers), lambda name, row: not row["lifted_as_registered"]),
        fall_and_rest=missing(falls, lambda name, row: row["carried"] and row["fell_as_commanded"] and row["settled_s"] is not None),
        righting=missing(falls, lambda name, row: row["recovered"] == ("-lever-" in name)),
        retention=missing(falls, lambda name, row: held(row)),
        guides_clear_of_fixtures=missing(transfers + falls, lambda name, row: not row["guide_touched_fixture"]),
        repeats_agree=[name for name, cell in place.items() if len({place_verdict(row) for row in cell["host"]}) != 1],
        steps_agree=[name for name, verdicts in groups.items() if len(verdicts) != 1],
        qnx_replies=[name for name, row in native.items() if not row["native_replies"] == row["replies_equal_to_host_law"] == row["host_replay_replies"]],
        qnx_outcomes=[name for name in native if host_verdicts(name) != {qnx_verdict(name)}])
    return {key: dict(met=not misses, not_met_by=misses) for key, misses in report.items()} | dict(
        counts=dict(runs=len(transfers) + len(falls), transfers=len(transfers), falls=len(falls),
                    host_runs=len(transfers) + len(falls) - len(native), qnx_runs=len(native),
                    qnx_replies_equal_to_host_law=sum(row["replies_equal_to_host_law"] for row in native.values())))


def audit(executable=None):
    plan = json.loads(PLAN.read_bytes())
    h = helpers()
    assert plan["base_study_sha256_lf"] == source_sha256(BASE) and plan["factory_plan_sha256_lf"] == source_sha256(FACTORY_PLAN)
    assert sorted(path.name for path in (STUDY / "host").iterdir()) == sorted(name for name, *_ in host_runs()), "host runs differ from the registered set"
    place, fall, sessions = {}, {}, set()
    for name, course, key, step, repeat in host_runs():
        recording = keeps_recording(step, repeat)
        summary = stored(STUDY / "host" / name, [*HOST_KEPT, *(HOST_RECORDING if recording else ())], h, plan, recording, course)
        cell = (place if course == "place" else fall).setdefault(name.removesuffix(f"-r{repeat}") if course == "place" else name, dict(host=[]))
        assert summary["step_s"] == step and (summary["mass_g"] == key if course == "place" else (summary["direction"], summary["mode"]) == key)
        cell["host"].append(outcome(summary))
        sessions.add(summary["session_id"])
    for course, key, step in native_runs():
        folder = native_folder(course, key, step)
        summary = stored(folder / "motion", NATIVE_KEPT, h, plan, True, course)
        assert summary["step_s"] == step and (summary["mass_g"] == key if course == "place" else (summary["direction"], summary["mode"]) == key)
        name = f"place-{key}g-{step_name(step)}" if course == "place" else f"fall-{key[0]}-{key[1]}-{step_name(step)}"
        (place if course == "place" else fall)[name]["qnx"] = outcome(summary) | verify_native(folder, executable)
        sessions.add(summary["session_id"])
    result = expectations(place, fall)
    assert set(result) - {"counts"} == set(plan["expectations"]) and len(sessions) == result["counts"]["runs"]
    return dict(schema="loadwise-scout-balanced-audit/1", plan_sha256_lf=source_sha256(PLAN), registered_utc=plan["registered_utc"],
                expectations=result, place=place, fall=fall)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--executable", type=Path, default=HOST_BINARY, help="Host-built scout governor. Default: build/scout-host.")
    parser.add_argument("--check", action="store_true", help="Verify every kept run and compare with results/scout-balanced/audit.json.")
    parser.add_argument("--write", action="store_true", help="Verify every kept run and rewrite audit.json.")
    parser.add_argument("--summarise", type=Path, metavar="FOLDER", help="Print the measures of one raw recording and stop.")
    args = parser.parse_args()
    if args.summarise:
        print(json.dumps(summarise(args.summarise), indent=1))
        return
    if not args.executable.is_file():
        sys.exit("Build the host scout governor first: python runtime/build_scout.py")
    result = plain(audit(args.executable))
    if args.write:
        write_json(STUDY / "audit.json", result)
    elif args.check:
        check_record(json.loads((STUDY / "audit.json").read_bytes()), result)
    for name, cell in result["place"].items():
        host = cell["host"]
        text = f"{name:22s} host through the door {sum(r['through_door_while_holding'] for r in host)}/{len(host)} deposited {sum(r['deposited'] for r in host)}/{len(host)} rests on {sorted({r['specimen_rests_on'] for r in host})}"
        if "qnx" in cell:
            text += f" | QNX deposited {cell['qnx']['deposited']!s:5} rests on {cell['qnx']['specimen_rests_on']} replies equal {cell['qnx']['replies_equal_to_host_law']}"
        print(text)
    for name, cell in result["fall"].items():
        host = cell["host"]
        text = f"{name:22s} host righted {sum(r['recovered'] for r in host)}/{len(host)} held {sum(r['held_at_end'] for r in host)}/{len(host)}"
        if "qnx" in cell:
            text += f" | QNX righted {cell['qnx']['recovered']!s:5} held {cell['qnx']['held_at_end']!s:5} replies equal {cell['qnx']['replies_equal_to_host_law']}"
        print(text)
    for key, value in result["expectations"].items():
        if key != "counts":
            print(f"{key:26s} {'met' if value['met'] else 'NOT MET by ' + ', '.join(value['not_met_by'])}")
    print(result["expectations"]["counts"])


if __name__ == "__main__":
    main()
