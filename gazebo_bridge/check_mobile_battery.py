"""Inspect physical support, roller actuation and the two free packs on the moving carrier."""
import argparse
import csv
import gzip
import hashlib
import json
import math
from pathlib import Path
import xml.etree.ElementTree as ET

from runtime.check_mobile_battery_qnx import contact_times, supported
from gazebo_bridge.mixed_floor_check import source_evidence
from sim import mobile_battery as rig
from gazebo_bridge.mixed_floor_world import read, sha
from gazebo_bridge.mixed_floor import write


ROOT = rig.ROOT / "results/endurance-v2/mobile-battery"
CASES = ("native", "native-wrong-id", "host-0p5ms")
SURFACES = {"carrier": "carrier::base::tray", "dock": "dock::shuttle::solid"}
PHASES = ("ISOLATE", "UNLOCK", "EXTRACT", "INDEX", "INSERT", "LATCH", "ENERGIZE", "DEPART")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def physical_seat(base, local):
    """Transform a local seat centre into world metres using the recorded unit xyzw."""
    x, y, z, w = base[3:]
    u, v, h = local
    return (base[0] + (1-2*(y*y+z*z))*u + 2*(x*y-z*w)*v + 2*(x*z+y*w)*h,
            base[1] + 2*(x*y+z*w)*u + (1-2*(x*x+z*z))*v + 2*(y*z-x*w)*h,
            base[2] + 2*(x*z-y*w)*u + 2*(y*z+x*w)*v + (1-2*(x*x+y*y))*h)


def load(folder):
    trial = read(folder / "trial.json")
    for name, digest in trial["files"].items():
        require(sha(folder / name) == digest, f"Changed physical input {name}")
    source_evidence(folder, trial, False)
    with gzip.open(folder / "poses.json.gz", "rt", encoding="utf8") as data:
        recording = json.load(data)
    with (folder / "trace.csv").open(encoding="utf8", newline="") as data:
        rows = list(csv.DictReader(data))
    world = ET.parse(folder / "world.sdf")
    for name in ("outgoing", "replacement"):
        model = world.find(f"world/model[@name='{name}']")
        require(model is not None and model.find("joint") is None and model.findtext("static", "false") in ("false", "0"),
                "A pack is fixed or jointed")
        body = model.find("link[@name='body']")
        require(float(body.findtext("inertial/mass")) == 6 and
                tuple(map(float, body.findtext("collision/geometry/box/size").split())) == tuple(rig.PACK_SIZE),
                "Wrong pack density or dimensions")
    require(world.find("world/joint") is None and
            world.find("world/model[@name='carrier']/link[@name='base']/collision[@name='battery']") is None,
            "External attachment or duplicate original battery")
    require(recording["run_id"] == trial["run_id"] and trial["rows"] == len(rows) == 3300 and
            trial["frames"] == len(recording["frames"]) == 1650 and recording["link_order"]["carrier"] == rig.CAR_LINKS,
            "Incomplete or unregistered two-pack recording")
    contacts = contact_times(folder / "contact-packets.json.gz", trial["files"]["contact-packets.json.gz"])
    return trial, read(folder / "plan.json"), rows, recording["frames"], contacts


def grade(trial, plan, rows, frames, contacts):
    events = {}
    efforts = {"outgoing": [], "replacement": []}
    moving, on_tray, on_shuttle, horizontal, vertical = 0, 0, 0, [], []
    release_x = None
    old_at_release = None
    max_old_motion = 0.
    for n, row in enumerate(rows, start=1):
        t = float(row["time_s"])
        action = row["action"]
        require(int(row["tick"]) == n and abs(t - n*.01) < 1e-8, "Timing discontinuity")
        if action in PHASES and action not in events:
            events[action] = t
        if action == "DEPART" and release_x is None:
            release_x = float(row["x_m"])
            old_at_release = [float(row[f"old_{a}_m"]) for a in "xyz"]
        for key, prefix, allowed in (("outgoing", "old", "EXTRACT"), ("replacement", "new", "INSERT")):
            f = float(row[prefix + "_roller_n"])
            if f:
                surface = row[prefix + "_surface"]
                require(math.isfinite(f) and abs(f) <= plan["roller_force_limit_n"] and action == allowed and
                        row["docked"] == row["stationary"] == "1" and release_x is None and surface in SURFACES and
                        supported(contacts, key, SURFACES[surface], t, plan["contact_freshness_s"]),
                        "Powered roller lacks active station permission or fresh physical support")
                efforts[key].append(abs(f))
        if n % 2:
            continue
        frame = frames[n//2 - 1]
        require(frame["tick"] == n and abs(frame["time_s"]-t) < 1e-8, "Frame is at another instant")
        pose = frame["poses"]
        base, old, new = pose["carrier"][0], pose["outgoing"][0], pose["replacement"][0]
        for name, point in (("old", old), ("new", new)):
            require(math.dist(point[:3], [float(row[f"{name}_{a}_m"]) for a in "xyz"]) < 1e-8,
                    "Pack identity or pose does not match independent physical observation")
        if release_x is None:
            continue
        seat = physical_seat(base, (plan["seat_x_local_m"], 0., rig.PACK_Z))
        horizontal.append(math.dist(new[:2], seat[:2]))
        vertical.append(abs(new[2] - seat[2]))
        max_old_motion = max(max_old_motion, math.dist(old[:3], old_at_release))
        if abs(float(row["speed_mps"])) > .03:
            moving += 1
            on_tray += supported(contacts, "replacement", SURFACES["carrier"], t, plan["contact_freshness_s"])
            on_shuttle += supported(contacts, "outgoing", SURFACES["dock"], t, plan["contact_freshness_s"])
    require(all(efforts.values()), "Both free packs must experience measured station actuation")
    last = rows[-1]
    end_x = float(last["x_m"])
    require(abs(float(last["speed_mps"])) < .020, "Carrier did not settle")
    if trial["wrong_id"]:
        refused = sum(row["reason"] == "PACK_ID" for row in rows)
        require(refused and tuple(events) == PHASES[:5] and last["seated"] == last["old_out"] == "1" and
                last["id_ok"] == "0" and abs(end_x-plan["dock_x_m"]) < .015 and
                all(row["departure_latched"] == "0" for row in rows), "Wrong pack escaped station")
    else:
        require(tuple(events) == PHASES and end_x-release_x >= .90 and abs(end_x-plan["exit_x_m"]) < .025 and
                moving > 0 and min(on_tray, on_shuttle)/moving >= .95 and max(horizontal) <= .018 and
                max(vertical) <= .005 and max_old_motion <= .018, "Transfer or independent support failed")
        refused = 0
    return dict(run_id=trial["run_id"], mode=trial["mode"], poses_sha256=trial["files"]["poses.json.gz"],
                step_s=trial["step_s"], outcome="WRONG_ID_BLOCKED" if trial["wrong_id"] else "DRIVE_OUT",
                first_action_s=events, approach_m=round(float(next(r["x_m"] for r in rows if r["action"]=="ISOLATE"))-float(rows[0]["x_m"]),6),
                onward_m=round(end_x-release_x, 6) if release_x else 0.,
                exit_x_m=round(end_x, 6), wheel_moving_pose_count=moving, new_on_vehicle=moving and on_tray,
                old_on_station=moving and on_shuttle, max_seat_xy_m=round(max(horizontal), 7) if horizontal else None,
                max_seat_z_m=round(max(vertical), 7) if vertical else None,
                max_old_motion_m=round(max_old_motion, 7) if release_x else None, refused_samples=refused,
                powered_roller_samples={key:len(values) for key,values in efforts.items()},
                peak_roller_effort_n={key:round(max(values),6) for key,values in efforts.items()})


def negatives(inputs):
    trial, plan, rows, frames, contacts = inputs
    checks = []
    for fault in ("unsupported-roller", "powered-departure", "swapped-pack"):
        changed_rows = list(rows)
        changed_frames = list(frames)
        if fault == "unsupported-roller":
            index = next(i for i,r in enumerate(rows) if float(r["old_roller_n"]))
            changed_rows[index] = {**rows[index], "old_surface": ""}
        elif fault == "powered-departure":
            changed_rows[-1] = {**rows[-1], "new_roller_n": "1"}
        else:
            pose = frames[-1]["poses"]
            changed_frames[-1] = {**frames[-1], "poses": {**pose, "replacement":pose["outgoing"]}}
        try:
            grade(trial, plan, changed_rows, changed_frames, contacts)
        except ValueError:
            checks.append(fault)
        else:
            raise ValueError("Undetected corruption: " + fault)
    return checks


def run(folder, negative):
    runs = {}
    for case in CASES:
        inp = load(folder / case)
        runs[case] = grade(*inp)
        if negative and case == "native":
            negatives(inp)
    a, b = runs["native"], runs["host-0p5ms"]
    time_delta = abs(a["first_action_s"]["DEPART"] - b["first_action_s"]["DEPART"])
    x_delta = abs(a["exit_x_m"]-b["exit_x_m"])
    require(time_delta <= .45 and x_delta <= .025, "Solver refinement changed outcome")
    failed = folder / "commissioning"
    pilot = read(failed / "host-run.json")
    witness = read(failed / "summary.json")
    log = gzip.decompress((failed / "trace.csv.gz").read_bytes())
    with (failed / "world.sdf").open("rb") as sdf:
        require(hashlib.sha256(sdf.read()).hexdigest() == pilot["files"]["world.sdf"] == witness["input_sha256"],
                "Commissioning SDF differs")
    prior = list(csv.DictReader(log.decode("utf8").splitlines()))
    require(hashlib.sha256(log).hexdigest() == witness["sha256_uncompressed_trace"] == pilot["files"]["trace.csv"] and
            len(prior) == witness["rows"] == pilot["rows"] and witness["run_id"] == pilot["run_id"] and
            {r["action"] for r in prior} == {"HOLD"} and all(r["docked"] == "0" for r in prior) and
            witness["end_x_m"] == float(prior[-1]["x_m"]) and
            witness["registered_final_world"] == sha(folder / "native/world.sdf"), "Changed failed commissioning result")
    return dict(schema="loadwise-mobile-battery-mechanics/1", cases=runs,
                fine_release_delta_s=round(time_delta,6), fine_exit_delta_m=round(x_delta,6),
                commissioning_summary_sha256=sha(failed / "summary.json"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--check",action="store_true")
    group.add_argument("--write",action="store_true")
    parser.add_argument("--dir",type=Path,default=ROOT)
    parser.add_argument("--negative",action="store_true")
    args = parser.parse_args()
    report = run(args.dir, args.negative)
    if args.write:
        write(args.dir/"report.json", report)
    else:
        require(read(args.dir/"report.json") == report, "Mechanical report differs")
    print(json.dumps({name:item["outcome"] for name,item in report["cases"].items()}))
