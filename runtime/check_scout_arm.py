"""Summarise and verify the falls of the scout whose hand slides have physical guides.

Every run is one continuous Gazebo recording: pickup, carry, a disturbing moment backward or forward,
the fall and what follows. `summarise` turns a recording into its measures from link poses and named
solver contacts. `--check` needs only Python and a host build of the governor. It recomputes the
summary of every kept recording, replays every native exchange through the reference law and the
host build, checks every kept file against its digest and compares the result with the stored audit.
"""
import argparse
import gzip
import hashlib
import importlib.util
import json
import math
from pathlib import Path
import shutil
import sys
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from runtime.check_scout_qnx import (CONFIG_FIELDS, GUEST_CHECKS, HOST_BINARY, PHASES, SOURCES, ReferenceLaw, config_line, local_runner,
                                     parse_command, registered_config, sample_line)
from scripts.evidence_compare import check_record
from scripts.provenance import source_sha256

STUDY = ROOT / "results/scout-arm"
PLAN = STUDY / "plan.json"
BASE = ROOT / "results/scout-combined/plan.json"
RIGHTING = ROOT / "results/scout-righting/plan.json"
PROOF = ROOT / "results/qnx_native/trial04/proof.json"
DIRECTIONS, POLICIES = ("back", "front"), ("lever", "wheels")
HOST_STEPS, NATIVE_STEPS, REPEATS = (.002, .001, .0005), (.002, .001), 3
RAW = "contact-packets.json.gz"     # Raw solver packets. Their digest is kept, the file is not.
TIMES = "contact-times.json.gz"     # Every named contact pair with the simulated times at which it was reported.
HOST_KEPT = ("combined.json", TIMES)
HOST_RECORDING = ("world.sdf", "control.ndjson.gz")   # Also kept for the first repeat at the finest step.
NATIVE_KEPT = ("combined.json", "world.sdf", "geometry.json", "control.ndjson.gz", "frames.ndjson.gz", "contacts.json", "receipt.json",
               "scale.json", TIMES)
GUIDE_SHAPES = frozenset(["balance_scout::right_mount::column",
                          *(f"balance_scout::{link}_{side}::{shape}" for side in "lr"
                            for link, shape in (("carriage", "arm"), ("forearm", "tail"), ("pad", "cross")))])
HAND_SHAPES = frozenset(f"balance_scout::{link}_{side}::{shape}" for side in "lr"
                        for link, shape in (("carriage", "slide"), ("forearm", "rail"), ("pad", "face"), ("pad", "ledge")))
FIXTURES, OBSTACLES = ("source_table::", "receiving_table::"), ("north_wall::", "south_wall::", "rover::")


def helpers():
    """The geometry and contact helpers of the registered combined-study audit, used unchanged."""
    spec = importlib.util.spec_from_file_location("scout_combined_check", ROOT / "results/scout-combined/check.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def step_name(step):
    return f"{step*1000:g}ms"


def cell_name(direction, policy, step):
    return f"{direction}-{policy}-{step_name(step)}"


def host_runs():
    """Registered order: every cell once, then again. Yields the folder name and what the run is."""
    for repeat in range(1, REPEATS + 1):
        for step in HOST_STEPS:
            for direction in DIRECTIONS:
                for policy in POLICIES:
                    yield f"{cell_name(direction, policy, step)}-r{repeat}", direction, policy, step, repeat


def native_runs():
    for direction in DIRECTIONS:
        for policy in POLICIES:
            for step in NATIVE_STEPS:
                yield direction, policy, step


def native_folder(direction, policy, step):
    return STUDY / "native" / direction / f"{policy}-{step_name(step)}"


def keeps_recording(step, repeat):
    return step == HOST_STEPS[-1] and repeat == 1


def source_recorded(name, expected):
    """A recorded source digest is met by the current file or by a snapshot kept with the study."""
    if source_sha256(ROOT / name) == expected:
        return True
    snapshot = STUDY / "sources" / (Path(name).name + ".gz")
    return snapshot.is_file() and hashlib.sha256(gzip.decompress(snapshot.read_bytes()).replace(b"\r\n", b"\n")).hexdigest() == expected


def contact_times(folder, h):
    """Simulated times at which each pair of shapes reported contact, from the kept list or from the raw packets."""
    compact = Path(folder) / TIMES
    if compact.is_file():
        return {tuple(key.split(" | ")): times for key, times in json.loads(gzip.decompress(compact.read_bytes())).items()}
    return h.read_contacts(Path(folder))


def compact_contacts(folder, h):
    """The contact pairs and times of the raw packets as one small file."""
    hits = h.read_contacts(Path(folder))
    data = json.dumps({" | ".join(key): times for key, times in sorted(hits.items())}, separators=(",", ":")).encode("ascii")
    return gzip.compress(data, compresslevel=9, mtime=0)


def short(name):
    model, *rest = name.split("::")
    return "/".join(rest) if model == "balance_scout" else model + "/" + rest[-1]


def yaw_deg(pose):
    x, y, z, w = pose[3:]
    return math.degrees(math.atan2(2*(w*z + x*y), 1 - 2*(y*y + z*z)))


def summarise(folder, h=None, plan=None):
    """The measures of one run from its control journal, its world and its contact times.

    With the registered plan the run also has to belong to the study: its plan digest, its start after the
    registration and a world that is byte for byte the registered model.
    """
    h = h or helpers()
    folder = Path(folder)
    meta = json.loads((folder / "combined.json").read_bytes())
    if meta["schema"] != "factory-arm-recovery/1" or meta["status"] != "complete":
        raise ValueError("Not a complete run of the arm study")
    base = json.loads(BASE.read_bytes())
    gate = json.loads(RIGHTING.read_bytes())["gate"]
    cargo, pulse = base["cargo"], base["disturbance"]
    start = pulse["start_s"]
    for name in ("world.sdf", "control.ndjson.gz"):
        if sha(folder / name) != meta["artifact_sha256"][name]:
            raise ValueError("Changed artifact: " + name)
    world = (folder / "world.sdf").read_bytes()
    if plan is not None:
        from gazebo_bridge.scout_arm_model import arm_world
        if (meta["plan_sha256_lf"] != source_sha256(PLAN) or meta["started_utc"][:19] <= plan["registered_utc"][:19]
                or meta["base_plan_sha256_lf"] != source_sha256(BASE) or not all(source_recorded(*item) for item in meta["source_sha256_lf"].items())
                or plan["model"]["world_sha256"][step_name(meta["step_s"])] != hashlib.sha256(world).hexdigest()
                or arm_world(meta["step_s"], meta["mass_g"])[0] != world):
            raise ValueError("The run does not belong to the registered study or its world is not the registered model")
    scene = ET.fromstring(world).find("world")
    robot = scene.find("model[@name='balance_scout']")
    joints = {joint.get("name") for joint in robot.findall("joint")}
    if (not {"left_drive", "right_drive", "left_hinge", "right_hinge", *(f"{axis}_{side}" for axis in ("raise", "extend", "close") for side in "lr")} <= joints
            or round(float(scene.findtext("model[@name='specimen']/link/inertial/mass"))*1000, 9) != meta["mass_g"]
            or any("specimen" in (joint.findtext(end) or "") for joint in scene.iter("joint") for end in ("child", "parent"))):
        raise ValueError("The world is not one scout with free hands and a loose specimen")
    shapes = {}
    for link in robot.findall("link"):
        if link.get("name") in ("left", "right"):
            continue
        for collision in link.findall("collision"):
            pose = [float(v) for v in collision.findtext("pose", "0 0 0 0 0 0").split()]
            geometry = collision.find("geometry")[0]
            if any(pose[3:]):
                raise ValueError("Expected unrotated collision shapes")
            extent = float(geometry.findtext("radius")) if geometry.tag == "sphere" else [float(v) for v in geometry.findtext("size").split()]
            shapes[link.get("name") + "/" + collision.get("name")] = (pose[:3], extent)
    if not {short(name) for name in GUIDE_SHAPES | HAND_SHAPES} <= set(shapes):
        raise ValueError("The world lacks a guide or hand shape")
    rows = [json.loads(line) for line in gzip.decompress((folder / "control.ndjson.gz").read_bytes()).splitlines()]
    if [round(row["time_s"]/base["control_s"]) for row in rows] != list(range(1, round(base["horizon_s"]/base["control_s"]) + 1)):
        raise ValueError("The control journal does not cover every control tick")
    hits = contact_times(folder, h)
    pair = lambda a, b: hits.get(tuple(sorted([a, b])), [])
    hand_times = [sorted({t for key, stamps in hits.items() if h.ITEM in key and any(v.startswith(f"balance_scout::pad_{side}::") for v in key)
                          for t in stamps}) for side in "lr"]
    torque = meta["disturbance_torque_world_y_nm"]
    if torque != {"back": -1., "front": 1.}[meta["direction"]]*abs(pulse["torque_world_y_nm"]):
        raise ValueError("The disturbing moment is not the registered one")
    snapshot, hinge = [], 0.
    for row in rows:
        t = round(row["time_s"], 5)
        poses, tel = dict(zip(row["links"], row["poses"], strict=True)), row["telemetry"]
        d = h.up(poses["body"])
        pitch = math.degrees(math.atan2(-d[0], d[2]))
        floors = {}
        for key, (xyz, extent) in shapes.items():
            pose = poses[key.split("/")[0]]
            floors[key] = h.bottom(pose, xyz, [0, 0, 0]) - extent if isinstance(extent, float) else h.bottom(pose, xyz, extent)
        shell, tips = floors["body/shell"], min(floors[side + "_lever/pad"] for side in ("left", "right"))
        wheels = max(abs(poses[side][2] - .024) for side in ("left", "right"))
        if (abs(pitch - tel["pitch_deg"]) > 1e-6 or abs(shell - tel["shell_gap_m"]) > 1e-8 or abs(tips - tel["lever_tip_gap_m"]) > 1e-8
                or abs(wheels - tel["wheel_gap_abs_m"]) > 1e-8
                or tel["pulse_torque_y_nm"] != (torque if start <= t < start + pulse["duration_s"] else 0.)):
            raise ValueError(f"Telemetry and poses disagree at {t} s")
        hinge = max(hinge, abs(tel["left_hinge_nm"]), abs(tel["right_hinge_nm"]))
        if hinge > .12000001 or max(abs(tel[side + "_torque_nm"]) for side in ("left", "right")) > .02200001:
            raise ValueError("An effort limit was exceeded")
        if t >= start and tel["desired_closure_m"] <= 0:
            raise ValueError("The grasp command opened after the disturbance")
        both = all(h.recent(times, t) for times in hand_times)
        rest = abs(pitch) >= gate["fallen_deg"] and shell <= gate["rest_gap_m"] and abs(tel["pitch_rate_radps"]) <= gate["rest_rate_radps"]
        folded = max(abs(tel[side + "_hinge_rad"]) for side in ("left", "right")) <= gate["folded_rad"]
        upright = (abs(pitch) <= gate["upright_deg"] and abs(tel["axle_vx_mps"]) <= gate["stop_mps"] and shell >= gate["body_clearance_m"]
                   and tips >= gate["pad_clearance_m"] and wheels <= gate["tire_gap_abs_m"] and folded and min(floors.values()) > 0)
        arm = {key: gap for key, gap in floors.items() if key.startswith(("carriage_", "forearm_", "pad_")) or key == "right_mount/column"}
        snapshot.append(dict(t=t, pitch=pitch, shell=shell, rest=rest, upright=upright, both=both, item_x=tel["obj_x_m"], item_low=tel["obj_low_m"],
                             source_top=tel["source_top_m"], axle_y=tel["axle_y_m"], yaw=yaw_deg(poses["body"]),
                             arm_low=min(arm, key=arm.get), arm_gap=min(arm.values())))
    pre = [r for r in snapshot if cargo["prefall_window_s"][0] <= r["t"] < cargo["prefall_window_s"][1]]
    final = [r for r in snapshot if r["t"] >= cargo["final_window_s"][0]]
    post = [r for r in snapshot if r["t"] >= start]
    settled = h.first_span([(r["t"], r["rest"]) for r in post], 21)
    recovered = h.first_span([(r["t"], r["upright"] and settled is not None and r["t"] >= settled) for r in post], 51)
    for key, value in (("settled_s", settled), ("recovered_s", recovered)):
        captured = meta["events"][key]
        if (value is None) != (captured is None) or (value is not None and abs(value - captured) > 1e-6):
            raise ValueError(f"The recorded {key} differs from the poses: {captured} against {value}")
    fraction = lambda part: sum(r["both"] for r in part)/len(part)
    span = lambda times: [times[0], times[-1]] if times else None
    sources, item_floor = pair(h.ITEM, h.SOURCE), pair(h.ITEM, h.GROUND)
    moved = min(r["item_x"] for r in pre) - snapshot[0]["item_x"]
    clear = min(r["item_low"] - r["source_top"] for r in pre)
    arm_floor, guide_item, arm_fixture, obstacle = {}, {}, {}, {}
    for key, times in sorted(hits.items()):
        robot_side = [v for v in key if v.startswith("balance_scout::")]
        if len(robot_side) != 1:
            continue
        mine, other = robot_side[0], key[0] if key[1] == robot_side[0] else key[1]
        if other.startswith(OBSTACLES):
            obstacle[short(mine) + " on " + short(other)] = span(times)
        if mine not in GUIDE_SHAPES and mine not in HAND_SHAPES:
            continue
        if other == h.GROUND:
            arm_floor[short(mine)] = span(times)
        elif other == h.ITEM and mine in GUIDE_SHAPES:
            guide_item[short(mine)] = span(times)
        elif other.startswith(FIXTURES):
            arm_fixture[short(mine) + " on " + short(other)] = span(times)
    carried = bool(sources and sources[-1] < pre[0]["t"] and clear >= cargo["min_bottom_above_table_m"]
                   and moved >= cargo["min_source_displacement_m"] and fraction(pre) >= cargo["min_bilateral_fraction"])
    extreme = max(post, key=lambda r: abs(r["pitch"]))
    at_rest = next((r for r in post if settled is not None and r["t"] >= settled), None)
    held = [r["t"] for r in post if r["both"]]
    guides = {short(name) for name in GUIDE_SHAPES}
    return dict(direction=meta["direction"], mode=meta["mode"], step_s=meta["step_s"], session_id=meta["session_id"],
                decision_producer=meta["decision_producer"], world_sha256=hashlib.sha256(world).hexdigest(), physics_observations=len(rows),
                confirmed_carry_at_disturbance=carried, on_course_at_disturbance=not any(times[0] < start for times in obstacle.values()),
                prefall_bilateral_fraction=fraction(pre), prefall_item_travel_m=moved, prefall_min_clearance_above_source_m=clear,
                axle_y_at_disturbance_m=post[0]["axle_y"], yaw_at_disturbance_deg=post[0]["yaw"],
                extreme_pitch_deg=extreme["pitch"], fell=abs(extreme["pitch"]) >= gate["fallen_deg"],
                fell_as_commanded=abs(extreme["pitch"]) >= gate["fallen_deg"] and (extreme["pitch"] > 0) == (meta["direction"] == "front"),
                settled_s=settled, rest_pitch_deg=None if at_rest is None else at_rest["pitch"],
                wheel_catch_s=meta["events"]["wheel_catch_s"], upright_hold_s=recovered,
                shell_floor_contact_span_s=span(pair(h.SHELL, h.GROUND)), lever_tip_floor_spans_s=[span(pair(tip, h.GROUND)) for tip in h.TIPS],
                arm_floor_contact_spans_s=arm_floor, guide_specimen_contact_spans_s=guide_item, arm_fixture_contact_spans_s=arm_fixture,
                guide_touched_fixture=any(key.split(" on ")[0] in guides for key in arm_fixture), obstacle_contact_spans_s=obstacle,
                lowest_arm_shape_after_disturbance=min(post, key=lambda r: r["arm_gap"])["arm_low"],
                lowest_arm_gap_after_disturbance_m=min(r["arm_gap"] for r in post),
                item_floor_contact_span_s=span(item_floor), lowest_item_bottom_after_disturbance_m=min(r["item_low"] for r in post),
                last_bilateral_contact_s=held[-1] if held else None, post_bilateral_fraction=fraction(post),
                final_bilateral_fraction=fraction(final), final_item_bottom_m=final[-1]["item_low"], final_pitch_deg=final[-1]["pitch"],
                max_abs_hinge_nm=hinge,
                final_confirmed_grip=fraction(final) >= cargo["min_bilateral_fraction"] and all(not h.recent(item_floor, r["t"]) for r in final))


def outcome(summary):
    floor, arm = summary["item_floor_contact_span_s"], summary["arm_floor_contact_spans_s"]
    return dict(session_id=summary["session_id"], carried=summary["confirmed_carry_at_disturbance"] and summary["on_course_at_disturbance"],
                fell_as_commanded=summary["fell_as_commanded"], extreme_pitch_deg=summary["extreme_pitch_deg"], settled_s=summary["settled_s"],
                rest_pitch_deg=summary["rest_pitch_deg"], wheel_catch_s=summary["wheel_catch_s"], upright_hold_s=summary["upright_hold_s"],
                recovered=summary["upright_hold_s"] is not None, specimen_first_floor_contact_s=floor[0] if floor else None,
                held_at_end=summary["final_confirmed_grip"], last_bilateral_contact_s=summary["last_bilateral_contact_s"],
                lowest_specimen_bottom_after_disturbance_m=summary["lowest_item_bottom_after_disturbance_m"],
                arm_first_floor_contact_s=min(times[0] for times in arm.values()) if arm else None,
                guide_touched_fixture=summary["guide_touched_fixture"], guide_touched_specimen=bool(summary["guide_specimen_contact_spans_s"]))


def plain(value):
    return json.loads(json.dumps(value))


def write_json(path, value):
    Path(path).write_bytes((json.dumps(value, indent=1) + "\n").encode("utf-8"))


def record_of(folder, summary, kept, not_kept):
    meta = json.loads((Path(folder) / "combined.json").read_bytes())
    return dict(schema="loadwise-scout-arm-run/1", started_utc=meta["started_utc"], finished_utc=meta["finished_utc"], kept=sorted(kept),
                not_kept_sha256=not_kept, contact_times_sha256=sha(Path(folder) / TIMES), summary=summary)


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
    write_json(target / "summary.json", record_of(target, summary, kept, {file: digest for file, digest in meta["artifact_sha256"].items() if file not in kept}))
    if recording:
        check_record(plain(summary), plain(summarise(target, h, plan)))
    return summary


def retain_native(folder, raw_store):
    """Summarise a finished native trial, replace its raw solver packets by the contact times and move the packets out.

    Returns the kept files relative to the trial folder and the digest of what is not kept.
    """
    folder = Path(folder)
    motion = folder / "motion"
    h, plan = helpers(), json.loads(PLAN.read_bytes())
    summary = summarise(motion, h, plan)
    meta = json.loads((motion / "combined.json").read_bytes())
    (motion / TIMES).write_bytes(compact_contacts(motion, h))
    store = Path(raw_store) / ("native-" + cell_name(meta["direction"], meta["mode"], meta["step_s"]))
    store.mkdir(parents=True, exist_ok=True)
    shutil.move(str(motion / RAW), str(store / RAW))
    check_record(plain(summary), plain(summarise(motion, h, plan)))
    not_kept = {"motion/" + RAW: meta["artifact_sha256"][RAW]}
    write_json(folder / "summary.json", record_of(motion, summary, NATIVE_KEPT, not_kept))
    return ["summary.json", *("motion/" + name for name in NATIVE_KEPT)], not_kept


def stored(folder, files, h, plan, recompute):
    """Check the kept files of one run against its records. Returns the summary, recomputed where the recording is kept."""
    folder = Path(folder)
    record = json.loads((folder.parent if folder.name == "motion" else folder).joinpath("summary.json").read_bytes())
    meta = json.loads((folder / "combined.json").read_bytes())
    summary = record["summary"]
    where = folder.relative_to(STUDY).as_posix()
    if (record["schema"] != "loadwise-scout-arm-run/1" or meta["schema"] != "factory-arm-recovery/1" or meta["status"] != "complete"
            or sorted(record["kept"]) != sorted(files) or record["contact_times_sha256"] != sha(folder / TIMES)
            or (summary["session_id"], summary["direction"], summary["mode"], summary["step_s"]) != (meta["session_id"], meta["direction"], meta["mode"], meta["step_s"])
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
    base = json.loads(BASE.read_bytes())
    assert receipt["schema"] == "loadwise-scout-arm-native/1" and receipt["status"] == "completed"
    assert meta["schema"] == "factory-arm-recovery/1" and meta["status"] == "complete"
    assert (receipt["mode"], receipt["direction"], receipt["step_s"], receipt["session_id"]) == (meta["mode"], meta["direction"], meta["step_s"], meta["session_id"])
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
    values = registered_config()
    config, ack = receipt["configuration"], receipt["acknowledgement"]
    assert config["policy"] == receipt["mode"] and config["request"] == config_line(receipt["mode"], values)
    assert config["values"] == dict(zip(CONFIG_FIELDS, values, strict=True))
    assert (ack["transport"], ack["rest_ticks"], ack["hold_ticks"]) == ("neutrino-msg", 21, 51)
    assert ack["governor_process"] > 0 and ack["intake_process"] > 0 and ack["intake_process"] != ack["governor_process"]
    with gzip.open(folder / "exchange.jsonl.gz", "rt", encoding="ascii") as stream:
        journal = [json.loads(line) for line in stream]
    rows = [json.loads(line) for line in gzip.decompress((motion / "control.ndjson.gz").read_bytes()).splitlines()]
    ticks = round(base["horizon_s"] / base["control_s"])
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
        assert entry["tick"] == native["tick"] == tick == round(row["time_s"] / base["control_s"])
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


ANGLES = ("extreme_pitch_deg", "rest_pitch_deg", "final_pitch_deg", "yaw_at_disturbance_deg")
LENGTHS = ("prefall_item_travel_m", "prefall_min_clearance_above_source_m", "axle_y_at_disturbance_m", "lowest_arm_gap_after_disturbance_m",
           "lowest_item_bottom_after_disturbance_m", "final_item_bottom_m")


def agreement(summaries, contact_digests):
    """How far apart the runs of one cell are. A description added after the runs. It is not a registered expectation."""
    gap = lambda keys: max(max(s[key] for s in summaries) - min(s[key] for s in summaries) for key in keys)
    return dict(runs=len(summaries), contact_times_identical=len(set(contact_digests)) == 1,
                largest_angle_difference_deg=gap(ANGLES), largest_length_difference_m=gap(LENGTHS))


def expectations(cells):
    """Each registered expectation with the runs that did not meet it. Nothing here changes a result."""
    runs = [(f"{name}/host-r{i}", name, row) for name, cell in cells.items() for i, row in enumerate(cell["host"], 1)]
    runs += [(name + "/qnx", name, cell["qnx"]) for name, cell in cells.items() if "qnx" in cell]
    verdict = lambda row: (row["recovered"], row["held_at_end"], row["specimen_first_floor_contact_s"] is None)
    failing = lambda test: [label for label, name, row in runs if not test(name, row)]
    native = {name: cell["qnx"] for name, cell in cells.items() if "qnx" in cell}
    groups = {}
    for _, name, row in runs:
        groups.setdefault(name.rsplit("-", 1)[0], set()).add(verdict(row))
    ticks = round(json.loads(BASE.read_bytes())["horizon_s"]/json.loads(BASE.read_bytes())["control_s"])
    report = dict(
        carry=failing(lambda name, row: row["carried"]),
        fall=failing(lambda name, row: row["fell_as_commanded"] and row["settled_s"] is not None),
        righting=failing(lambda name, row: row["recovered"] == ("-lever-" in name)),
        retention=failing(lambda name, row: row["held_at_end"] and row["specimen_first_floor_contact_s"] is None),
        guides_clear_of_fixtures=failing(lambda name, row: not row["guide_touched_fixture"]),
        repeats_agree=[name for name, cell in cells.items() if len({verdict(row) for row in cell["host"]}) != 1],
        steps_agree=[name for name, verdicts in groups.items() if len(verdicts) != 1],
        qnx_replies=[name for name, row in native.items() if not row["native_replies"] == row["replies_equal_to_host_law"] == row["host_replay_replies"] == ticks],
        qnx_outcomes=[name for name, row in native.items() if {verdict(host) for host in cells[name]["host"]} != {verdict(row)}])
    return {key: dict(met=not misses, not_met_by=misses) for key, misses in report.items()} | dict(
        counts=dict(runs=len(runs), host_runs=len(runs) - len(native), qnx_runs=len(native),
                    qnx_replies_equal_to_host_law=sum(row["replies_equal_to_host_law"] for row in native.values())))


def audit(executable=None):
    plan = json.loads(PLAN.read_bytes())
    h = helpers()
    assert plan["base_study_sha256_lf"] == source_sha256(BASE)
    assert sorted(path.name for path in (STUDY / "host").iterdir()) == sorted(name for name, *_ in host_runs()), "host runs differ from the registered set"
    cells = {}
    for direction in DIRECTIONS:
        for policy in POLICIES:
            for step in HOST_STEPS:
                name = cell_name(direction, policy, step)
                host, summaries, digests = [], [], []
                for repeat in range(1, REPEATS + 1):
                    recording, folder = keeps_recording(step, repeat), STUDY / "host" / f"{name}-r{repeat}"
                    summary = stored(folder, [*HOST_KEPT, *(HOST_RECORDING if recording else ())], h, plan, recording)
                    assert (summary["direction"], summary["mode"], summary["step_s"]) == (direction, policy, step)
                    host.append(outcome(summary))
                    summaries.append(summary)
                    digests.append(sha(folder / TIMES))
                assert len({row["session_id"] for row in host}) == REPEATS
                cell = dict(host=host)
                if step in NATIVE_STEPS:
                    folder = native_folder(direction, policy, step)
                    summary = stored(folder / "motion", NATIVE_KEPT, h, plan, True)
                    assert (summary["direction"], summary["mode"], summary["step_s"]) == (direction, policy, step)
                    cell["qnx"] = outcome(summary) | verify_native(folder, executable)
                    summaries.append(summary)
                    digests.append(sha(folder / "motion" / TIMES))
                cell["agreement"] = agreement(summaries, digests)
                cells[name] = cell
    result = expectations(cells)
    assert set(result) - {"counts"} == set(plan["expectations"])
    within = dict(cells_whose_runs_report_identical_contact_times=sum(cell["agreement"]["contact_times_identical"] for cell in cells.values()),
                  cells=len(cells), largest_angle_difference_deg=max(cell["agreement"]["largest_angle_difference_deg"] for cell in cells.values()),
                  largest_length_difference_m=max(cell["agreement"]["largest_length_difference_m"] for cell in cells.values()),
                  note="Between the runs of one cell: three host repeats and, at 1 and 2 ms, the QNX run. Added after the runs as a description.")
    return dict(schema="loadwise-scout-arm-audit/1", plan_sha256_lf=source_sha256(PLAN), registered_utc=plan["registered_utc"],
                expectations=result, agreement_within_cells=within, cells=cells)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--executable", type=Path, default=HOST_BINARY, help="Host-built scout governor. Default: build/scout-host.")
    parser.add_argument("--check", action="store_true", help="Verify every kept run and compare with results/scout-arm/audit.json.")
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
    for name, cell in result["cells"].items():
        host = cell["host"]
        text = f"{name:20s} host righted {sum(r['recovered'] for r in host)}/{len(host)} held {sum(r['held_at_end'] for r in host)}/{len(host)}"
        if "qnx" in cell:
            text += f" | QNX righted {cell['qnx']['recovered']!s:5} held {cell['qnx']['held_at_end']!s:5} replies equal {cell['qnx']['replies_equal_to_host_law']}"
        print(text)
    for key, value in result["expectations"].items():
        if key != "counts":
            print(f"{key:26s} {'met' if value['met'] else 'NOT MET by ' + ', '.join(value['not_met_by'])}")
    print(result["expectations"]["counts"])


if __name__ == "__main__":
    main()
