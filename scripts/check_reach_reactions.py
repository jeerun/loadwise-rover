"""Read vertical tire reactions during the registered straight Shipping F picks.

The 70 ms contact flags are history, not force samples. Use only the retained
opposite wheel/floor wrenches for the same solver instant. Print the observed
rear minimum, never a prediction of available stopping force or a load rating.
"""

import argparse
import csv
import hashlib
import io
import json
import math
from pathlib import Path
import statistics
import xml.etree.ElementTree as ET

from gazebo_bridge.check_shipping_loaded_turn import force_window, wheel_packets
from scripts.check_reach_projection import BANK, DONOR, OUTPUT as PLACEMENT, PHASES, get, need


OUTPUT = PLACEMENT.with_name("reactions.json")
RETENTION = "First original packet per distinct nonempty collider-pair set per 10 ms of simulation"
WHEELS = ("rl", "rr", "fl", "fr")


def selected(forces, start, end):
    """Return complete simultaneous tire sets, leaving omissions visible as gaps."""
    return [(t, v) for t, v in forces if start-1e-9 <= t <= end+1e-9 and v.keys() == set(WHEELS)]


def axle(forces, start, end, reference_n):
    complete = selected(forces, start, end)
    need(complete, "No simultaneous sample in loaded phase")
    ticks = [int(round(t * 1e9)) for t, _ in complete]
    need(all(b > a for a, b in zip(ticks, ticks[1:])), "Repeated or unordered solver instant")
    need(all(math.isfinite(v[w]) and v[w] >= -1e-6 for _, v in complete for w in WHEELS),
         "Invalid vertical reaction")
    window = force_window(forces, start, end, reference_n)
    need(window["all_four_wrenches"] == len(complete), "Mismatched tire identities")
    rear = [v["rl"]+v["rr"] for t, v in complete]
    front = [v["fl"]+v["fr"] for t, v in complete]
    min_at = rear.index(min(rear))
    return {
        "window_s": [round(start, 9), round(end, 9)],
        "complete": len(ticks),
        "incomplete": window["unique_solver_times_with_tire_contact"] - len(ticks),
        "expected_10ms": window["expected_10ms_buckets"],
        "occupied_10ms": window["occupied_all_four_10ms_buckets"],
        "max_gap_ms": round(window["max_all_four_sample_gap_s"]*1000, 6),
        "min_rear_time_ns": ticks[min_at],
        "min_rear_n": round(rear[min_at], 6),
        "at_min_rear_n": {w: round(complete[min_at][1][w], 6) for w in WHEELS},
        "mean_rear_n": round(statistics.fmean(rear), 6),
        "mean_front_n": round(statistics.fmean(front), 6),
        "mean_all_n": round(window["total_mean_n"], 6),
        "min_wheel_n": {w: round(window["wheel_min_n"][w], 6) for w in WHEELS},
    }


def sources(projected, plan):
    slot = projected["slot"]
    folder = BANK / (slot if projected["mode"] == "QNX" else "host-fine-"+slot)
    trial = json.loads(get(folder/"trial.json", projected["trial_sha256"]))
    get(BANK/"plan.json", trial["plan_sha256"])
    need(trial["run_id"] == projected["run"] and trial["slot"] == slot and
         trial["mode"] == projected["mode"] and trial["step_s"] == projected["step_s"] and
         trial["model_id"] == plan["model_id"] and trial["contact_retention"] == RETENTION and
         trial["control_s"] == plan["control_s"], "Different run or retention")

    def data(name):
        return get(folder/name, trial["files"][name])

    world = ET.fromstring(data("world.sdf")).find("world")
    need(list(map(float, world.findtext("gravity").split())) == [0., 0., -plan["gravity_mps2"]] and
         float(world.findtext("physics/max_step_size")) == trial["step_s"], "Trial plant mismatch")
    rows = list(csv.DictReader(io.StringIO(data("trace.csv").decode("utf-8"))))
    need(len(rows) == trial["samples"] and
         all(int(r["seq"]) == i and r["slot"] == slot and abs(float(r["time_s"])-i*plan["control_s"]) < 1e-9
             for i, r in enumerate(rows, 1)), "Broken control clock")
    data("contact-packets.json.gz")
    return trial, rows, wheel_packets(folder)[0]


def address(projected, plan):
    trial, rows, forces = sources(projected, plan)
    phases = {}
    empty = plan["truck_mass_kg"] * plan["gravity_mps2"]
    loaded = empty + (plan["carton_mass_kg"] + plan["pallet_mass_kg"]) * plan["gravity_mps2"]
    for phase in PHASES:
        span = projected["phases"][phase]
        indices = [int(r["seq"]) for r in rows if r["phase"] == phase]
        need(indices == list(range(span["first_seq"], span["last_seq"]+1)), "Different phase bounds")
        start, end = (i * plan["control_s"] for i in (indices[0], indices[-1]))
        phases[phase] = axle(forces, start, end, loaded)
    last = float(rows[-1]["time_s"])
    need(all(r["phase"] == "PARKED" and int(r["receiver_contact"]) == 1
             for r in rows if float(r["time_s"]) >= last-1), "No unloaded check interval")
    parked = axle(forces, last-1, last, empty)
    return {
        "slot": trial["slot"], "mode": trial["mode"], "run": trial["run_id"],
        "trial_sha256": projected["trial_sha256"], "step_s": trial["step_s"],
        "contacts_sha256": trial["files"]["contact-packets.json.gz"],
        "unloaded_last_second": parked, "phases": phases,
    }


def evaluate():
    raw = get(PLACEMENT)
    projected = json.loads(raw)
    report = json.loads(get(BANK/"report.json"))
    plan = json.loads(get(BANK/"plan.json", report["plan_sha256"]))
    need(projected["model"] == plan["model_id"] and len(projected["trials"]) == 30 and
         sorted(p["slot"] for p in projected["trials"]) == sorted(report["cases"]), "Missing address")
    for p in projected["trials"]:
        need(p["mode"] == "QNX" and p["trial_sha256"] == report["cases"][p["slot"]]["trial_sha256"],
             "Expected registered pickup")
    extra = projected["fine"]
    need(extra["slot"] == DONOR and extra["mode"] == "HOST" and
         extra["trial_sha256"] == report["finer"][DONOR]["trial_sha256"], "Expected separate finer repeat")
    return {
        "schema": "loadwise-rack-reactions/1", "model": plan["model_id"],
        "placement_sha256": hashlib.sha256(raw).hexdigest(),
        "scope": "Archived straight Gazebo picks. Complete same-time vertical tire sets only. Phase bounds include both control endpoints.",
        "retention": RETENTION, "model_empty_n": plan["gravity_mps2"] * plan["truck_mass_kg"],
        "model_loaded_n": plan["gravity_mps2"] * (plan["truck_mass_kg"] + plan["carton_mass_kg"] + plan["pallet_mass_kg"]),
        "trials": [address(p, plan) for p in projected["trials"]], "fine": address(extra, plan),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--record", type=Path, help="Write to a new path instead of verifying the committed receipt")
    args = parser.parse_args()
    result = evaluate()
    if args.record:
        with args.record.open("x", encoding="utf-8", newline="\n") as out:
            json.dump(result, out, indent=2, allow_nan=False)
            out.write("\n")
    else:
        need(result == json.loads(get(OUTPUT)), "Different tire force receipt")
    intervals = [w for case in result["trials"] for w in case["phases"].values()]
    print("PASS", len(result["trials"]), "archived pickups plus one separate host repeat")
    print("Loaded sets", sum(w["complete"] for w in intervals), "complete",
          sum(w["incomplete"] for w in intervals), "incomplete")
    print("Occupied 10 ms windows", sum(w["occupied_10ms"] for w in intervals), "/",
          sum(w["expected_10ms"] for w in intervals))
    print("Minimum simultaneous rear reaction", min(w["min_rear_n"] for w in intervals), "N")
