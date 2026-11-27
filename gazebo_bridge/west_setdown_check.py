"""Reconstruct fork-to-deck support from original Gazebo packets and independent pose observations."""
import argparse
import base64
from collections import defaultdict
import csv
import gzip
import hashlib
import json
import math
from pathlib import Path
from statistics import mean
from xml.etree import ElementTree as ET

from gazebo_bridge import west_setdown as study
from gazebo_bridge.check_scale_calibration import messages
from gazebo_bridge.mixed_floor import write
from sim.square_rail import require, signature


def support_window(loads, names, begin):
    end = begin + .5
    by_support = {}
    for name in names:
        stamps = [t for t, sample in loads.items() if begin <= t < end and sample.get(name, 0.) > 1.]
        by_support[name] = len({int((t-begin + 1e-8)*10) for t in stamps})
    together = [sum(sample[name] for name in names)
                for t, sample in loads.items() if begin <= t < end and all(sample.get(k, 0.) > 1 for k in names)]
    return dict(from_s=begin, to_s=end, occupied_100ms_bins=by_support, simultaneous_samples=len(together),
                mean_total_vertical_n=round(mean(together), 6) if together else None,
                range_total_vertical_n=[round(min(together), 6), round(max(together), 6)] if together else None)


def inspect(folder, step):
    rig = study.rig
    receipt = json.loads((folder/"trial.json").read_bytes())
    for p in study.SOURCES:
        require(receipt["sources_sha256_lf"][p.relative_to(rig.ROOT).as_posix()] == signature(p), f"Changed source {p}")
    for name in ("trace.csv", "world.sdf", "contact-packets.json.gz"):
        require(receipt["files"].get(name) == hashlib.sha256((folder/name).read_bytes()).hexdigest(),
                f"Broken evidence file {name}")
    require(receipt["authority"] == "HOST FIXTURE" and receipt["step_s"] == step and receipt["gross_kg"] == 23
            and (folder/"world.sdf").read_bytes() == rig.make_world(step), "Unregistered fixture or timestep")
    w = ET.parse(folder/"world.sdf").find("world")
    gravity = abs(float(w.findtext("gravity").split()[2]))
    parts = rig.cargo_parts()
    weight = sum(p[1] for p in parts)*gravity
    loads = defaultdict(dict)
    carrier = "freight::pallet::"
    surface = "lift::deck::solid"
    unexpected = set()
    packets = json.loads(gzip.decompress((folder/"contact-packets.json.gz").read_bytes()))
    require(len(packets) == receipt["retained_packets"] <= receipt["total_received_packets"], "Contact count mismatch")
    for packet in packets:
        for t, entities, forces in messages(base64.b64decode(packet, validate=True)):
            cargo = next((n for n in entities if n.startswith(carrier)), None)
            if not cargo:
                unexpected.add(tuple(sorted(entities)))
                continue
            i = entities.index(cargo)
            other = entities[1-i]
            label = cargo.removeprefix(carrier)
            if other in {"handling_rig::fork::"+name for name in rig.TINES} and label == "pallet_deck":
                label = other.rsplit("::", 1)[1]
            elif other != surface or label not in rig.RUNNERS:
                unexpected.add(tuple(sorted(entities)))
                continue
            require(forces and all(math.isfinite(f) for f in forces) and abs(sum(forces)) < 1e-5,
                    "Missing or unbalanced paired wrenches")
            loads[round(t, 6)][label] = forces[i]
    require(loads, "No solver contacts")
    carrying = support_window(loads, rig.TINES, 16.3)
    landed = support_window(loads, rig.RUNNERS, 19.9)
    dwell = support_window(loads, rig.RUNNERS, 36.5)
    with (folder/"trace.csv").open(newline="", encoding="utf8") as stream:
        rows = [{k: float(v) for k,v in row.items()} for row in csv.DictReader(stream)]
    require(len(rows) == round(study.END/study.PERIOD)
            and all(abs(r["t_s"]-(i+1)*study.PERIOD)<1e-8 for i,r in enumerate(rows)), "Incomplete pose trace")
    require(all(all(math.isfinite(v) for v in r.values()) and abs(r["drive_n"]) <= rig.DRIVE_CAP_N
                and abs(r["mast_n"]) <= rig.LIFT_CAP_N for r in rows), "Invalid force or pose")
    final = rows[-1]
    resting = [r for r in rows if r["t_s"] >= 36.5]
    max_roll_pitch = max(math.degrees(math.acos(max(-1., min(1., 1-2*(r["pallet_qx"]**2+r["pallet_qy"]**2)))))
                         for r in rows)
    planar_error = max(math.hypot(r["pallet_x"]-rig.berth.X, r["pallet_y"]-rig.berth.Y) for r in resting)
    drift = max(math.hypot(r["pallet_x"]-final["pallet_x"], r["pallet_y"]-final["pallet_y"]) for r in resting)
    deck_link = w.find("model[@name='lift']/link[@name='deck']")
    half_length = float(deck_link.findtext("collision/geometry/box/size").split()[1])/2
    deck_front = rig.berth.Y - half_length
    # The horizontal rail guide fixes the fork yaw at +pi/2 throughout this fixture.
    require(abs(final["fork_qz"]**2-.5) < 1e-6 and abs(final["fork_qw"]**2-.5) < 1e-6, "Fork alignment changed")
    fork_clear = deck_front - (final["fork_y"] + rig.FORK["heel_x_m"] + rig.FORK["length_m"])
    last_tine = max((t for t,s in loads.items() if any(k in s for k in rig.TINES)), default=-1)
    first_runner = min((t for t,s in loads.items() if any(k in s for k in rig.RUNNERS)), default=None)
    first_three = min((t for t,s in loads.items() if all(s.get(k, 0.) > 1. for k in rig.RUNNERS)), default=None)
    checks = dict(
        both_tines_carry=all(b >= 4 for b in carrying["occupied_100ms_bins"].values()),
        settled_before_withdrawal=all(b >= 4 for b in landed["occupied_100ms_bins"].values()) and 0 < last_tine < 19.9,
        three_runners_after_withdrawal=all(b >= 4 for b in dwell["occupied_100ms_bins"].values()),
        support_load_consistent=all(p["mean_total_vertical_n"] is not None and
                                    abs(p["mean_total_vertical_n"] - weight) <= .05*weight for p in (carrying, landed, dwell)),
        final_pose=planar_error <= .015 and max(abs(r["pallet_z"]) for r in resting) <= .005,
        stationary=drift < .002, upright=max_roll_pitch < 2.,
        forks_clear=fork_clear >= .45, unexpected_contact_absent=not unexpected)
    return dict(run_id=receipt["run_id"], step_s=step, carton_id=receipt["carton_id"], gross_kg=receipt["gross_kg"],
                authority=receipt["authority"], pass_all=all(checks.values()), checks=checks,
                expected_weight_n=round(weight, 6), carry=carrying, before_withdrawal=landed, final_dwell=dwell,
                first_runner_s=first_runner, first_three_loaded_runners_s=first_three, last_tine_contact_s=last_tine,
                final_fork_to_deck_gap_m=round(fork_clear, 6), final_dwell_max_xy_error_m=round(planar_error, 9),
                final_dwell_max_drift_m=round(drift, 9), peak_tilt_deg=round(max_roll_pitch, 7),
                final_pallet_xyz_m=[round(final["pallet_"+k], 7) for k in "xyz"],
                unexpected_pairs=sorted([list(p) for p in unexpected]), source_run_sha256=signature(folder/"trial.json"))


def negatives():
    # A string of isolated contacts on two runners must never imply three runners
    # share the load at one instant. One packet also cannot establish a dwell.
    names = study.rig.RUNNERS
    single = support_window({36.51: {names[0]: 70., names[1]: 80.}}, names, 36.5)
    require(single["simultaneous_samples"] == 0 and single["occupied_100ms_bins"][names[2]] == 0,
            "Missing runner was accepted")
    separated = {round(36.501+i*.1+j*.01, 6): {n: 70.} for i in range(5) for j,n in enumerate(names)}
    staggered = support_window(separated, names, 36.5)
    require(all(b == 5 for b in staggered["occupied_100ms_bins"].values())
            and staggered["mean_total_vertical_n"] is None, "Staggered wrenches were added")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--write", action="store_true")
    mode.add_argument("--check", action="store_true")
    parser.add_argument("--negative", action="store_true")
    parser.add_argument("--root", type=Path, default=study.OUT, help="Comparison directory containing primary/ and fine/")
    args = parser.parse_args()
    results = {key: inspect(args.root/key, step) for key,step in (("primary",.001),("fine",.0005))}
    require(results["primary"]["run_id"] != results["fine"]["run_id"], "Experiments share an identity")
    data = dict(schema="loadwise-west-setdown-audit/1", runs=results)
    target = args.root/"report.json"
    if args.write:
        write(target, data)
    else:
        require(json.loads(target.read_bytes()) == data, "Stale handoff audit")
    if args.negative:
        negatives()
    for key, row in results.items():
        print(key, row["pass_all"], row["final_dwell"]["mean_total_vertical_n"], "N",
              row["final_fork_to_deck_gap_m"], "m clear;", row["checks"])


if __name__ == "__main__":
    main()
