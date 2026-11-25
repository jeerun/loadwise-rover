"""Reconstruct Shipping F door clearance and stopping from recorded Gazebo collision solids."""
import argparse
import base64
from bisect import bisect_left
import csv
import gzip
import hashlib
import json
import math
from pathlib import Path
from xml.etree import ElementTree as ET

from gazebo_bridge.check_packing_passage import box_bounds
from gazebo_bridge.crossing_contacts import decode
from gazebo_bridge.mixed_floor_check import bounds, check, solids, source_evidence, union
from sim.endurance import SPEC, parameters

ROOT = Path(__file__).resolve().parents[1]
CRITERIA = Path(__file__).with_name("shipping_door_criteria.json")
SURVEY = ROOT / "sim/shipping_f.json"
ARCHIVE = ROOT / "results/endurance-v2/shipping-door"


def load(path):
    if path.suffix == ".gz":
        with gzip.open(path, "rt", encoding="utf-8") as stream:
            return json.load(stream)
    return json.loads(path.read_bytes())


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def area(rect):
    west, east, south, north = rect
    check(west < east and south < north, "Invalid facility footprint")
    return (east - west) * (north - south)


def survey_geometry(survey):
    old, bay, site = (survey[key] for key in ("upstream_bounds_xy_m", "bounds_xy_m", "site_bounds_xy_m"))
    panel = survey["door"]
    x, y = panel["center_xy_m"]
    check(old[1] == bay[0] == x and site[1] == bay[1] and old[2:] == bay[2:] == site[2:]
          and site[0] < old[0] and panel["start_x_m"] < panel["wait_x_m"] < x < panel["exit_x_m"] < bay[1],
          "The E aisle and F opening do not meet")
    lo, hi = y - panel["clear_width_m"] / 2, y + panel["clear_width_m"] / 2
    aisle = survey["aisle_bounds_xy_m"]
    check(aisle[0:2] == bay[0:2] and aisle[2] <= lo < hi <= aisle[3], "Door aperture leaves the aisle")
    for fixture in survey["fixtures"]:
        fx, fy = fixture["center_xy_m"]
        dx, dy, height = fixture["size_m"]
        check(min(dx, dy, height) > 0 and bay[0] < fx - dx/2 < fx + dx/2 < bay[1]
              and bay[2] < fy - dy/2 < fy + dy/2 < bay[3]
              and (fy + dy/2 < aisle[2] or fy - dy/2 > aisle[3]), "Fixture obstructs F aisle: " + fixture["id"])
    return {"total_area_m2": round(area(site), 4), "added_area_m2": round(area(bay), 4),
            "site_dimensions_m": [round(site[1]-site[0], 4), round(site[3]-site[2], 4)]}


def actuators(folder, trial, rows):
    force = load(folder/"actuation.json.gz")
    check(force["columns"] == ["iteration","command_tick","drive_n","hoist_n","latch_n","jam_fixture_n",
                               "test_fixture_n","wheel_fl_nm","wheel_fr_nm","wheel_rl_nm","wheel_rr_nm"],
          "Unknown actuator layout")
    stride = round(trial["control_period_s"]/trial["step_s"])
    check(len(force["rows"]) == trial["physics_steps"] and abs(stride*trial["step_s"]-.02) < 1e-9, "Different solver cadence")
    peak_drive = peak_hoist = 0.
    previous = None
    for n,tick,drive,hoist,pin,jam,test,*moment in force["rows"]:
        check(previous is None or n==previous+1, "Skipped force write")
        check(tick==n//stride and 0<=tick<=len(rows) and all(math.isfinite(v) for v in (drive,hoist,pin,jam,test,*moment)),
              "Non-finite force or wrong actuator tick")
        check(-SPEC["brake_force_n"]<=drive<=SPEC["drive_force_n"] and -420<=hoist<=950
              and max(abs(pin),abs(jam))<=130 and abs(test)<=115 and len(moment)==4,
              "Actuator exceeded its registered finite authority")
        check(all(abs(v-drive*SPEC["wheel_radius_m"]/4)<1e-7 for v in moment), "Wheel moment differs from applied force")
        if tick and n%stride==0:
            row = rows[tick-1]
            target=float(row["drive_target_mps"])
            check(drive*(target-float(row["speed_mps"])) >= -1e-9, "Wheel effort opposes the registered motion target")
        peak_drive = max(peak_drive, abs(drive))
        peak_hoist = max(peak_hoist, abs(hoist))
        previous=n
    check(previous == len(rows)*stride and peak_drive>1 and peak_hoist>0, "Incomplete actuation interval")
    packets = load(folder/"contact-packets.json.gz")
    check(len(packets)==trial["contact_packets"], "Missing contact packets")
    jam_ticks = set()
    for raw in packets:
        for contact in decode(base64.b64decode(raw,validate=True)):
            pair = (contact["collision1"]["name"],contact["collision2"]["name"])
            if any("jam_stop" in name for name in pair) and any("section_" in name for name in pair) and contact["points"]>0:
                jam_ticks.add(contact["sim_s"])
    return dict(solver_force_samples=len(force["rows"]), peak_abs_drive_force_n=round(peak_drive,5),
                peak_abs_hoist_force_n=round(peak_hoist,5), distinct_jam_contact_times=len(jam_ticks),
                first_jam_contact_s=min(jam_ticks) if jam_ticks else None)


def audit_motion(folder, *, jammed, survey, criteria, alter=None):
    capture = load(folder / "poses.json.gz")
    world = ET.parse(folder / "world.sdf").getroot().find("world")
    trial = load(folder / "trial.json")
    check(capture["run_id"] == trial["run_id"], "Poses and trial have different run IDs")
    check(trial["profile"]==criteria["profile"] and load(folder/"site.json")==survey,
          "Unregistered survey or cargo profile")
    required = {"world.sdf","site.json","trace.csv","poses.json.gz","wire.json.gz","actuation.json.gz",
                "contact-packets.json.gz", "native.json" if trial["mode"]=="QNX" else "controller.json"}
    check(set(trial["files"])==required and all(digest(folder/key)==trial["files"][key] for key in required),
          "Physical archive member missing or changed")
    source_evidence(folder,trial,False)
    models = {item.get("name"): item for item in world.findall("model")}
    order = capture["link_order"]
    check(set(order) == {"rover", "gate", "obstruction"}, "Missing door, test fixture or vehicle poses")
    colliders = {}
    for model, names in order.items():
        actual = {link.get("name"): link for link in models[model].findall("link")}
        check(set(names) == set(actual) and len(names) == len(actual), "Untracked physical link")
        colliders[model] = [solids(actual[name]) for name in names]
    spec = survey["door"]
    gate_x, gate_y = spec["center_xy_m"]
    south = box_bounds(models["f_gate_return_south"])[1][1]
    north = box_bounds(models["f_gate_return_north"])[1][0]
    check(abs((north+south)/2 - gate_y) < 1e-7 and abs(north-south-spec["clear_width_m"]) < 1e-7,
          "Physical aperture differs from factory survey")
    for fixture in survey["fixtures"]:
        actual = box_bounds(models[fixture["id"]])
        check(all(abs((hi-lo)-size) < 1e-6 for (lo,hi),size in zip(actual,fixture["size_m"],strict=True))
              and all(abs((lo+hi)/2-pos) < 1e-6 for (lo,hi),pos in zip(actual[:2],fixture["center_xy_m"],strict=True)),
              "Physical fixture differs from the survey: " + fixture["id"])
    vehicle = models["rover"]
    gross = sum(float(link.findtext("inertial/mass")) for link in vehicle.findall("link"))
    expected = parameters(criteria["profile"])
    check(vehicle.findtext("static", "false") in ("false", "0") and
          abs(gross - expected["mass_kg"]) < 1e-6 and expected["payload_mass_kg"] == criteria["cargo_mass_kg"],
          "Different vehicle or payload mass")
    leaf = models["gate"].find("link[@name='leaf']")
    check(abs(float(leaf.findtext("inertial/mass")) - spec["panel_mass_kg"]) < 1e-6, "Different door mass")
    panel_index = order["gate"].index("leaf")
    bar_index = order["obstruction"].index("test_bar")
    base_index = order["rover"].index("base")
    portal = (gate_x - spec["panel_size_m"][0]/2, gate_x + spec["panel_size_m"][0]/2)
    frames = capture["frames"]
    check(len(frames) >= 2, "Missing physical shutter samples")
    with (folder / "trace.csv").open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    check(len(frames) == len(rows), "Missing matched physical state and control samples")
    if alter is not None:
        alter(frames, base_index, panel_index)
    times, base_x, bottoms = [], [], []
    entry = rear_exit = None
    min_head = min_side = math.inf
    nearest = math.inf
    sensed_bar_s = None
    bar_frames = []
    for frame, row in zip(frames, rows, strict=True):
        t = frame["time_s"]
        if times:
            check(0 < t - times[-1] <= criteria["maximum_pose_interval_s"] + 1e-9,
                  "Missing or repeated physical sample")
        poses = frame["poses"]
        for model, links in order.items():
            check(len(links) == len(poses[model]), "Incomplete link positions")
            for p in poses[model]:
                check(len(p) == 7 and all(math.isfinite(v) for v in p) and
                      abs(sum(v*v for v in p[3:]) - 1.) < 2e-5, "Invalid world pose")
        envelope = union([bounds(shape, pose) for pose, shapes in zip(poses["rover"], colliders["rover"], strict=True)
                          for shape in shapes])
        panel = union([bounds(shape, poses["gate"][panel_index]) for shape in colliders["gate"][panel_index]])
        bar = union([bounds(shape, poses["obstruction"][bar_index]) for shape in colliders["obstruction"][bar_index]])
        curtain = (gate_x-.10, gate_x+.10)
        bar_in_curtain = bar[0][1] >= curtain[0] and bar[0][0] <= curtain[1]
        check(bar_in_curtain == bool(int(row["external_beam"])), "Light curtain differs from the independent test-fixture pose")
        if bar_in_curtain and sensed_bar_s is None:
            sensed_bar_s = t
        bottom = panel[2][0]
        if bar_in_curtain:
            bar_frames.append((t, bottom, bottom-bar[2][1]))
        check(abs(bottom - float(row["leaf_bottom_m"])) <= .002 and
              abs(poses["rover"][base_index][0] - float(row["x_m"])) < .002 and
              abs(envelope[2][1] - float(row["vehicle_top_m"])) <= .006,
              "Gazebo link poses disagree with the sensed door edge, vehicle position or load height")
        check(max(abs(a-b) for a,b in zip(panel[0], portal)) < .01, "Door leaf left the registered slab")
        nearest = min(nearest, portal[0] - envelope[0][1])
        overlaps = envelope[0][1] >= portal[0] and envelope[0][0] <= portal[1]
        if overlaps:
            check(rear_exit is None, "Rover re-entered the door after clearing it")
            if entry is None:
                entry = t
            head = bottom - envelope[2][1]
            side = min(envelope[1][0] - south, north - envelope[1][1])
            check(head >= criteria["minimum_overhead_clearance_m"] and side >= criteria["minimum_side_clearance_m"],
                  "Measured vehicle envelope violated the registered portal clearance")
            check(not bottoms or bottoms[-1] - bottom <= criteria["maximum_occupancy_descent_m_per_frame"],
                  "Door descended into an occupied passage")
            min_head, min_side = min(min_head, head), min(min_side, side)
        if rear_exit is None and envelope[0][0] > portal[1]:
            check(entry is not None, "No physical entry before the rear exit")
            rear_exit = t
        times.append(t)
        base_x.append(poses["rover"][base_index][0])
        bottoms.append(bottom)
    check(abs(base_x[0] - spec["start_x_m"]) < criteria["position_tolerance_m"] and
          bottoms[0] < criteria["maximum_terminal_door_gap_m"], "Different starting position")
    stop = spec["wait_x_m"] if jammed else spec["exit_x_m"]
    i = bisect_left(times, times[-1] - criteria["terminal_window_s"] - 1e-9)
    check(0 < i < len(times) - 1, "No terminal settling window")
    end_speed = max(abs((base_x[j] - base_x[j-1])/(times[j] - times[j-1])) for j in range(i, len(times)))
    check(max(abs(x - stop) for x in base_x[i:]) <= criteria["position_tolerance_m"] and
          end_speed <= criteria["terminal_speed_limit_mps"], "Vehicle failed to settle at the registered stop")
    peak, initial = max(bottoms), spec["closed_bottom_m"]
    if jammed:
        check(entry is None and nearest > 0 and initial + .05 < peak < initial + spec["stroke_m"] - .10,
              "Jammed door did not physically stop a partial opening and hold the vehicle outside")
    else:
        check(entry is not None and rear_exit is not None and
              bottoms[-1] <= criteria["maximum_terminal_door_gap_m"], "Missing passage, rear clearance or reclosure")
    actuation = actuators(folder,trial,rows)
    check((actuation["distinct_jam_contact_times"]>0)==jammed, "Obstruction result lacks the corresponding positive solver contact")
    check((sensed_bar_s is not None)==(trial["case"]=="obstruction"), "Obstruction and matching workcell trial differ")
    recovery = None
    if bar_frames:
        idx = min(range(len(bar_frames)), key=lambda i: bar_frames[i][1])
        low_t, low_edge, _ = bar_frames[idx]
        rise = max(v[1] for v in bar_frames[idx:])-low_edge
        bar_gap = min(v[2] for v in bar_frames)
        check(rear_exit is not None and sensed_bar_s > rear_exit and
              low_edge < peak-.02 and rise>.02 and bar_gap>0,
              "No physical upward reversal or positive clearance over the occupied test bar")
        recovery = dict(first_curtain_s=sensed_bar_s, lowest_edge_s=low_t,
                        bottom_at_reversal_m=round(low_edge,6), measured_reopening_while_occupied_m=round(rise,6),
                        minimum_clearance_above_test_bar_m=round(bar_gap,6))
    return dict(run_id=trial["run_id"], pose_samples=len(times), start_x_m=round(base_x[0], 5), actuation=actuation,
                final_x_m=round(base_x[-1], 5), terminal_peak_abs_longitudinal_mps=round(end_speed, 6),
                peak_door_bottom_m=round(peak, 6), final_door_bottom_m=round(bottoms[-1], 6),
                first_nose_entry_s=entry, first_tail_clear_s=rear_exit, obstruction_recovery=recovery,
                minimum_overhead_clearance_m=None if entry is None else round(min_head, 6),
                minimum_side_clearance_m=None if entry is None else round(min_side, 6),
                minimum_standoff_m=round(nearest, 6) if jammed else None,
                gross_mass_kg=round(gross, 3), world_sha256=digest(folder/"world.sdf"),
                pose_sha256=digest(folder/"poses.json.gz"), trial_sha256=digest(folder/"trial.json"))


def shifted_leaf(frames, base, leaf):
    # Lower the recorded panel at the frame where the vehicle is centered in its slab.
    frame = min(frames, key=lambda entry: abs(entry["poses"]["rover"][base][0] - entry["poses"]["gate"][leaf][0]))
    frame["poses"]["gate"][leaf][2] -= .85


def skipped_frame(frames, base, leaf):
    del frames[len(frames)//2]


def substituted_vehicle(frames, base, leaf):
    for pose in frames[-1]["poses"]["rover"]:
        pose[0] += .20


def physical_report(root, negative=False):
    survey, criteria = load(SURVEY), load(CRITERIA)
    cases = ("nominal", "jammed", "host-fine", "obstruction")
    runs = {case: audit_motion(root/case, jammed=case=="jammed", survey=survey, criteria=criteria)
            for case in cases}
    check(len({r["run_id"] for r in runs.values()}) == len(runs), "Shared run identity across different trajectories")
    check(runs["nominal"]["world_sha256"] == runs["jammed"]["world_sha256"] == runs["obstruction"]["world_sha256"]
          and runs["nominal"]["world_sha256"] != runs["host-fine"]["world_sha256"], "Different native plant or missing fine solver")
    if negative:
        for change in (shifted_leaf, skipped_frame, substituted_vehicle):
            try:
                audit_motion(root/"nominal", jammed=False, survey=survey, criteria=criteria, alter=change)
            except (ValueError, AssertionError):
                continue
            raise ValueError("Accepted changed geometry or missing chronology: " + change.__name__)
    return dict(schema="loadwise-shipping-door-motion/1", criteria_sha256=digest(CRITERIA),
                survey_sha256=digest(SURVEY), layout=survey_geometry(survey), runs=runs)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dir", type=Path, default=ARCHIVE)
    parser.add_argument("--negative", action="store_true")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--write", action="store_true")
    args = parser.parse_args()
    summary = physical_report(args.dir, args.negative)
    receipt = args.dir/"clearance.json"
    if args.check:
        check(summary == load(receipt), "Physical clearance receipt differs from source samples")
    if args.write:
        receipt.write_text(json.dumps(summary, indent=2, allow_nan=False) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(summary, indent=2))
