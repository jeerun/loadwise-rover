"""Do both rear tire wrenches agree with a gravity calculation at rest?

Use the existing turn plan's static calibration window. Compute the gravitational
moment of 13 bodies about the measured front axle in the floor plane. Compare it
to the measured vertical reactions at the wheel centers' floor projections.
This is a diagnostic of the recorded stationary poses, never a motion limit.
"""
import argparse
import gzip
from hashlib import sha256
import json
import math
from pathlib import Path
from statistics import fmean
from xml.etree import ElementTree

from scripts.check_reach_cargo import BASE, CASES, EXTRA, FILE, REPEAT, floor_geometry, wheel_packets
from scripts.check_reach_projection import BANK, DONOR, bodies, get, inward, need, world_point
from scripts.check_reach_rest import NS, ORDER, at_tick


OUT = FILE.with_name("moments.json")
FIELDS = ("seq", "ht_m", "setback_m", "span_m", "cw_nm", "other_truck_nm", "payload_nm", "net_nm",
          "predicted_rear_n", "fl_n", "fr_n", "rl_n", "rr_n", "rear_n", "reaction_nm")


def ballast(world, assembly, plan):
    """Locate the counterweight within the existing mast link, without adding mass."""
    mass, center = assembly
    mast = world.find("./model[@name='rover']/link[@name='mast_assembly']")
    pieces = {}
    for node in mast.findall("collision"):
        name, pose = node.get("name"), node.find("pose")
        need(name not in pieces and pose is not None and not pose.get("relative_to"),
             "Expected distinct pieces in the mast frame")
        pieces[name] = list(map(float, pose.text.split()[:3]))
    weights = {"counterweight": plan["counterweight_mass_kg"], "mast_left": plan["mast_rail_mass_kg"],
               "mast_right": plan["mast_rail_mass_kg"]}
    need(weights.keys() == pieces.keys() and sum(weights.values()) == mass and weights["counterweight"] == 48,
         "Wrong component masses or pieces")
    composite = [math.fsum(pieces[k][i]*m for k, m in weights.items())/mass for i in range(3)]
    need(math.dist(center, composite) < 1e-10, "Mast and counterweight center mismatch")
    return weights["counterweight"], pieces["counterweight"]


def moments(centers, hubs, counter, g, observed):
    """Distance is positive toward the rear. Only project the *vertical* components."""
    def d(xyz):
        return inward(hubs["fr"], hubs["fl"], xyz)

    arm = {key: d(hubs[key]) for key in ("rl", "rr")}
    need(min(arm.values()) > 0 and g > 0, "Reversed front axle or gravity")
    span = (arm["rl"] + arm["rr"])/2
    mass = math.fsum(m for _, m, _ in centers)
    height = math.fsum(m*p[2] for _, m, p in centers)/mass
    truck = math.fsum(g*m*d(p) for group, m, p in centers if group == "rover")
    load = math.fsum(g*m*d(p) for group, m, p in centers if group != "rover")
    cw = g * counter[0] * d(counter[1])
    net = truck + load
    row = dict(ht_m=height, setback_m=net/(mass*g), span_m=span, cw_nm=cw, other_truck_nm=truck-cw,
               payload_nm=load, net_nm=net, predicted_rear_n=net/span)
    for w in ORDER:
        row[w+"_n"] = observed.get(w)
    complete = set(observed) == set(ORDER)
    row["rear_n"] = observed["rl"] + observed["rr"] if complete else None
    row["reaction_nm"] = math.fsum(observed[k]*a for k, a in arm.items()) if complete else None
    return row


def measure(folder, entry, plan, geometry, window):
    trial = json.loads(get(folder / "trial.json", entry["trial_sha256"]))
    src = entry["sources"]
    need(trial["run_id"] == entry["run"] and trial["donor_run"] == plan["donor_run"] and
         (trial["mode"], trial["height"], trial["step_s"]) == CASES[entry["case"]] and
         all(trial["files"][k] == h for k, h in src.items()) and trial["world_sha256"] == src["world.sdf"],
         "Wrong truck, pose or wrench source")
    world = ElementTree.fromstring(get(folder / "world.sdf", src["world.sdf"])).find("world")
    g = geometry["gravity_mps2"]
    floor, radii, masses, weight = floor_geometry(world)
    need([float(n) for n in world.findtext("gravity").split()] == [0., 0., -g] and floor == 0 and
         set(radii.values()) == {geometry["wheel_radius_m"]} and math.fsum(masses.values()) == 100,
         "Calibration requires the original level floor, wheels and load")
    history = json.loads(gzip.decompress(get(folder / "poses.json.gz", src["poses.json.gz"])))
    order = history["link_order"]
    links = bodies(world, order, trial["mass_readback_kg"], geometry)
    idx = order["rover"].index("mast_assembly")
    component, = [(m, loc) for group, i, m, loc in links if group == "rover" and i == idx]
    kg, offset = ballast(world, component, geometry)
    get(folder / "contact-packets.json.gz", src["contact-packets.json.gz"])
    at = at_tick(wheel_packets(folder)[0])
    rows = []
    need(trial["plan_sha256"] == sha256(get(BASE/"plan.json")).hexdigest() and
         history["run_id"] == entry["run"] and trial["control_s"] == plan["controller_step_s"],
         "Wrong control clock")
    for seq in window:
        frame = history["frames"][seq-1]
        tick = seq * NS
        need(seq == frame["seq"] and tick == round(frame["time_s"]*1e9), "Wrong static sample")
        poses = frame["poses"]
        hubs = {key: poses["rover"][order["rover"].index("wheel_"+key)] for key in ORDER}
        centers = [(group, mass, world_point(poses[group][i], local)) for group, i, mass, local in links]
        counter = kg, world_point(poses["rover"][idx], offset)
        rows.append(dict(seq=seq, **moments(centers, hubs, counter, g, at.get(tick, {}))))
    kept = [r for r in rows if r["reaction_nm"] is not None]
    need(len(kept) == len(window), "Incomplete stationary calibration")
    errors = [abs(r["reaction_nm"] - r["net_nm"]) for r in kept]
    total = [math.fsum(r[w+"_n"] for w in ORDER) for r in kept]

    def mean(key):
        return round(fmean(r[key] for r in kept), 8)

    return dict(case=entry["case"], run=entry["run"], trial=entry["trial_sha256"], complete=len(kept),
                mean_predicted_rear_n=mean("predicted_rear_n"), mean_rear_n=mean("rear_n"),
                peak_abs_moment_difference_nm=round(max(errors), 8),
                peak_abs_weight_difference_n=round(max(abs(n-weight) for n in total), 8),
                rows=[[None if r[k] is None else round(r[k], 9) for k in FIELDS] for r in rows])


def evaluate():
    plan_bytes = get(BASE/"plan.json")
    original = get(FILE)
    meta = json.loads(original)
    plan = json.loads(plan_bytes)
    donor = json.loads(get(BANK/DONOR/"trial.json"))
    geometry = json.loads(get(BANK/"plan.json", donor["plan_sha256"]))
    a, b = plan["measured_outcomes"]["static_calibration_window_s"]
    need(meta["plan"] == sha256(plan_bytes).hexdigest() and donor["run_id"] == plan["donor_run"] and
         plan["donor_slot"] == DONOR and [a, b] == [.8, 1.4] and b < plan["warmup_s"] and
         plan["controller_step_s"] == NS / 1e9 and len(meta["runs"]) == 9, "Different trial plan")
    window = range(round(a*1e9/NS), round(b*1e9/NS)+1)
    runs = []
    for entry, (root, case) in zip(meta["runs"], [(BASE, k) for k in CASES]+[(BASE/REPEAT, k) for k in EXTRA],
                                   strict=True):
        need(entry["case"] == case and entry["repeat"] == (root.name == REPEAT), "Unregistered case")
        runs.append(measure(root/case, entry, plan, geometry, window))
    need(len({r["run"] for r in runs}) == len(runs), "Duplicated calibration")
    return dict(schema="lw-static-moments/1", source=sha256(original).hexdigest(), plan=meta["plan"],
                donor=donor["run_id"], unit=DONOR, static_s=[a, b], dt_s=plan["controller_step_s"],
                gravity_mps2=geometry["gravity_mps2"], fields=list(FIELDS), runs=runs)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--record", type=Path)
    args = cli.parse_args()
    result = evaluate()
    if args.record:
        with args.record.open("x", encoding="utf8", newline="\n") as out:
            json.dump(result, out, separators=(",", ":"), allow_nan=False)
            out.write("\n")
    else:
        need(result == json.loads(get(OUT)), "Moment observations changed")
    for item in result["runs"]:
        print(item["run"], item["case"], item["complete"], item["mean_predicted_rear_n"],
              item["mean_rear_n"], item["peak_abs_moment_difference_nm"])
    print("PASS", len(result["runs"]), "static intervals from existing loaded turns")
