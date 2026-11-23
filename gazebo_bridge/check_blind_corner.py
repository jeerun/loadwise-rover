"""Audit a mapped speed-zone countermeasure on a 2×2 matched blind-crossing experiment."""
import argparse
import csv
import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from gazebo_bridge.check_crossing import compare_approaches, digest, inspect, near, read_json, require, rounded
from sim.forklift_world import PICKUP_X

DATA = ROOT / "results/blind-corner"


def telemetry(folder):
    with (folder/"trace.csv").open(newline="", encoding="utf-8") as source:
        return list(csv.DictReader(source))


def time_of(row):
    return rounded(float(row["time_s"])) if row is not None else None


def map_evidence(rows, zoned, zone_start, zone_end, cap):
    """Reconstruct the longitudinal map gate from the physical coordinate on the initial straight."""
    inside = []
    after = []
    for r in rows:
        if r["phase"] != "carry":
            continue
        station_from_pose = float(r["x_m"])-PICKUP_X
        in_zone = (zone_start <= station_from_pose < zone_end and abs(float(r["y_m"])) < .25 and abs(float(r["yaw_deg"])) < 6)
        # The SDF route begins at the pickup station, takes a 0.95 m quarter turn at 4.5 m,
        # then continues 3.2 m north. Nominal approach and dock targets use the same planner.
        remaining = 4.5 + .95*math.pi/2 + 3.2 - float(r["s_m"])
        upstream = min(.85, math.sqrt(max(0.,1.4*(remaining-.14))))
        expected = min(upstream,cap) if zoned and in_zone else upstream
        require(near(float(r["nominal_mps"]),expected), "Host nominal speed differs from its map position")
        require((r["map_zone_active"] == "True") == (zoned and in_zone)
                and near(float(r["upstream_nominal_mps"]), upstream),
                "Recorded map activation differs from the observed position or nominal input")
        if in_zone:
            inside.append(r)
        elif inside:
            after.append(r)
    require(inside, "Vehicle never entered the declared map segment")
    restored = next((r for r in after if float(r["nominal_mps"]) > cap+.01),None)
    return dict(first_zone_s=time_of(inside[0]),first_observed_base_x_m=rounded(float(inside[0]["x_m"])),
                nominal_requested_on_entry_mps=rounded(float(inside[0]["nominal_mps"])),
                qnx_or_host_reply_on_entry_mps=rounded(float(inside[0]["issued_target_mps"])),
                measured_entry_speed_mps=rounded(float(inside[0]["speed_mps"])),
                zone_exit_s=time_of(after[0]) if after else None,
                first_unrestricted_nominal_after_exit_s=time_of(restored))


def encounter(rows, reveal_gap):
    carry=[r for r in rows if r["phase"]=="carry" and float(r["x_m"])<3.80 and abs(float(r["yaw_deg"]))<6]
    visible=[r for r in carry if float(r["front_gap_m"])<=reveal_gap]
    lateral=[r for r in carry if float(r["lateral_gap_m"])<=0]
    # These criteria use signed SDF corner bounds independently checked by check_crossing.inspect.
    # A controller may reach the same longitudinal location only after the cart has left.
    both=[r for r in visible if float(r["lateral_gap_m"])<=0]
    in_band=[r for r in visible if r["occupied"]=="True"]
    if both:
        kind="cart laterally overlapped the carried assembly while inside observation range"
    elif in_band:
        kind="observation band activated without a sampled lateral overlap inside range"
    elif lateral and visible and time_of(lateral[-1])<time_of(visible[0]):
        kind="approach reached observation range after the cart had cleared the lateral footprint"
    else:
        kind="no sensed crossing encounter"
    return dict(classification=kind,observed_in_range_overlap=bool(both),samples_inside_range_and_overlap=len(both),
                sampled_overlap_from_s=time_of(both[0]) if both else None,
                sampled_overlap_to_s=time_of(both[-1]) if both else None,
                first_observation_range_s=time_of(visible[0]) if visible else None,
                last_physical_lateral_overlap_s=time_of(lateral[-1]) if lateral else None,
                enforced_hold_seen=any(r["hold"]=="True" for r in carry))


def compare_runs(ordinary_dir, zoned_dir, ordinary, zoned):
    left, right = (read_json(f/"mission.json") for f in (ordinary_dir,zoned_dir))
    require(left["scenario"]==right["scenario"] and left["loaded_parameters"]==right["loaded_parameters"] and
            left["reveal_gap_m"]==right["reveal_gap_m"] and left["drive_command_delay_s"]==right["drive_command_delay_s"],
            "Visibility, load, actuator delay or cart motion setting changed between policies")
    for field in ("profile", "engine", "policy", "source_sha256_lf", "control_step_s", "producer"):
        require(left[field] == right[field], "Paired missions differ in "+field)
    evidence=compare_approaches(ordinary_dir,zoned_dir)
    rows_a,rows_b=(telemetry(f) for f in (ordinary_dir,zoned_dir))
    timed=[]
    for a,b in zip(rows_a,rows_b):
        require(near(float(a["time_s"]),float(b["time_s"])), "Paired runs use different simulation clocks")
        timed.append((a,b))
    changed=lambda field,eps: next((time_of(a) for a,b in timed if abs(float(a[field])-float(b[field]))>eps),None)
    first_native=changed("issued_target_mps",.001)
    first_applied=changed("target_mps",.001)
    require(first_native is not None and first_applied is not None and near(first_applied-first_native,left["drive_command_delay_s"]),
            "Wheel target difference lacks the declared actuation delay")
    actual=changed("speed_mps",.01)
    require(actual is not None and actual>first_applied, "No measured physical slowdown following the changed speed command")
    def travelled(current, previous):
        return math.hypot(float(current["x_m"])-float(previous["x_m"]),
                          float(current["y_m"])-float(previous["y_m"]))
    pose_speed = next((time_of(a) for (last_a,last_b),(a,b) in zip(timed,timed[1:])
                       if (travelled(a,last_a)-travelled(b,last_b))/left["control_step_s"] > .01), None)
    require(pose_speed is not None and pose_speed > first_applied, "Position history does not confirm the slowdown")
    contacts=[facts["first_s"] for result in (ordinary,zoned) for facts in result["solver"]["forklift_cart_contacts"].values()]
    prior=[(a,b) for a,b in timed if not contacts or float(a["time_s"])<min(contacts)]
    max_cart_diff=max(abs(float(a["cart_y_m"])-float(b["cart_y_m"])) for a,b in prior)
    require(max_cart_diff<=1e-5, "The moving cart followed different timing before first contact")
    duration=rounded(zoned["terminal_s"]-ordinary["terminal_s"]) if ordinary["docked"] and zoned["docked"] else None
    return dict(**evidence,first_different_nominal_s=changed("nominal_mps",.001),
                first_different_returned_target_s=first_native,first_different_applied_target_s=first_applied,
                first_measured_speed_difference_over_001_mps_s=actual,
                first_pose_derived_speed_difference_over_001_mps_s=pose_speed,
                matched_cart_samples_before_first_contact_or_shorter_terminal=len(prior),
                max_cart_y_difference_before_contact_m=rounded(max_cart_diff),paired_docking_time_cost_s=duration)


def changed_nominal_probe(folder, zone):
    rows = telemetry(folder)
    selected = next(row for row in rows if row["map_zone_active"] == "True")
    selected["nominal_mps"] = selected["upstream_nominal_mps"]
    try:
        map_evidence(rows, True, zone["start_s_m"], zone["end_s_m"], zone["cap_mps"])
    except ValueError as exc:
        require(str(exc) == "Host nominal speed differs from its map position", "Unexpected corruption result")
        return str(exc)
    raise ValueError("A forged mapped speed request was accepted")


def make_report():
    plan=read_json(DATA/"plan.json")
    plan_hash = digest(DATA/"plan.json")
    zone = plan["approach_zone"]
    metrics = {}
    runs={}
    pairs={}
    for backend, suffix in (("qnx",""),("host","-1ms")):
        for traffic in ("blind","clear"):
            folders=[]
            pair=[]
            for mode in ("ordinary","zoned"):
                key=f"{backend}-{traffic}-{mode}{suffix}"
                folder=DATA/key
                mission=read_json(folder/"mission.json")
                require(mission["reveal_gap_m"] == plan["reveal_gap_m"] and mission["scenario"]==("late" if traffic=="blind" else "clear"),
                        "Run differs from moving or parked blind-corner specification")
                require(mission["blind_plan_sha256"] == plan_hash and mission["blind_strategy"] == mode
                        and mission["approach_zone"] == (zone if mode == "zoned" else None),
                        "Recorded strategy or plan differs")
                require(near(mission["step_s"],.002 if backend=="qnx" else .001), "Unexpected physics step")
                measurements=inspect(folder)
                rows=telemetry(folder)
                measurements["mapped_approach"]=map_evidence(rows, mode=="zoned", zone["start_s_m"], zone["end_s_m"], zone["cap_mps"])
                measurements["encounter"]=encounter(rows,mission["reveal_gap_m"])
                measurements["infeasible_replies"] = {
                    name: sum(row["issued_reason"] == "INFEASIBLE" and (row["hold"] == "True") == held for row in rows)
                    for name,held in (("during_crossing_hold",True),("outside_crossing_hold",False))}
                runs[key]=measurements
                folders.append(folder)
                pair.append(measurements)
            pairs[f"{backend}-{traffic}"]=compare_runs(*folders,*pair)
        blind = runs[f"{backend}-blind-zoned{suffix}"]
        clear = runs[f"{backend}-clear-zoned{suffix}"]
        chronology = blind["chronology"]
        returned = blind["command_check"]["first_brake_reply_tick"]
        blind_rows = telemetry(DATA/f"{backend}-blind-zoned{suffix}")
        stopped = chronology["stopped_s"]
        recovered = chronology["resumed_above_005_mps_s"]
        metrics[backend] = dict(
            zone_reached_loaded_crossing_in_sight=blind["encounter"]["observed_in_range_overlap"],
            stopped_while_cart_laterally_overlapped=(stopped is not None and blind["encounter"]["observed_in_range_overlap"]
                and blind["encounter"]["sampled_overlap_from_s"] <= stopped <= blind["encounter"]["sampled_overlap_to_s"]),
            reserved_yield_retained_load_and_docked=(blind["docked"] and blind["retained_load"]
                and not blind["breached_reserve"] and not blind["solver"]["forklift_cart_contacts"]
                and blind["encounter"]["observed_in_range_overlap"] and stopped is not None and recovered is not None),
            crossing_first_reduced_speed_reply_s=time_of(blind_rows[returned]) if returned is not None else None,
            parked_zone_docking_cost_s=pairs[f"{backend}-clear"]["paired_docking_time_cost_s"],
            cart_zone_docking_cost_vs_same_zone_parked_s=rounded(blind["terminal_s"]-clear["terminal_s"])
                if blind["docked"] and clear["docked"] else None)
    require(len({r["run_id"] for r in runs.values()})==len(runs), "Duplicate scenario execution")
    return dict(schema="loadwise-mapped-approach-audit/1",plan_sha256=plan_hash,runs=runs,
                same_traffic_policy_pairs=pairs, countermeasure_results=metrics,
                falsified_map_request_rejected=changed_nominal_probe(DATA/"qnx-blind-zoned",zone))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    action=p.add_mutually_exclusive_group(required=True)
    action.add_argument("--check",action="store_true")
    action.add_argument("--out",type=Path)
    args=p.parse_args()
    audit=make_report()
    if args.check:
        require(read_json(DATA/"audit.json")==audit,"The distributed map-zone audit differs from the evidence")
    else:
        with args.out.open("w",encoding="utf-8",newline="\n") as f:
            f.write(json.dumps(audit,indent=2,allow_nan=False)+"\n")
    print(f"Checked {len(audit['runs'])} blind-corner trials and {len(audit['same_traffic_policy_pairs'])} matched policy pairs.")
