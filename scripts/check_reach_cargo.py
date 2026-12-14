"""Measure two free loads relative to their supports in nine archived cornering trials.

Pallet movement in the fork frame differs from carton movement in the pallet
frame. A rear tire's clearance cannot establish either measurement.
"""
import argparse
from bisect import bisect_right
import gzip
from hashlib import sha256
import json
import math
from pathlib import Path
from xml.etree import ElementTree

from gazebo_bridge.check_shipping_loaded_turn import BASE, CASES, SUPPORT, floor_geometry, wheel_packets
from scripts.check_reach_projection import get, inward, need, world_point

REPEAT = "recheck-20261127"
EXTRA = ("direct-high", "direct-low", "direct-high-fine")
FILE = Path(__file__).resolve().parents[1]/"results/web-sweep/reach-balance/tire/cargo.json"
FIELDS = ("pallet_mm", "box_mm", "roll_deg", "tip_mm", "gap_mm")


def local(link, point):
    """Express a world point in the local coordinates of a rotating support."""
    x, y, z, a, b, c, d = link
    return world_point((0, 0, 0, -a, -b, -c, d), (point[0]-x, point[1]-y, point[2]-z))


def shadow(link, xy, level):
    """Intersect the world vertical through xy with a local plane of constant Z."""
    a = local(link, (*xy, link[2]))
    b = local(link, (*xy, link[2]+1))
    need(b[2]-a[2] > .99, "Support plane too steep for this study")
    k = (level-a[2])/(b[2]-a[2])
    return tuple(p+k*(q-p) for p, q in zip(a, b))


def geometry(world, trial):
    floor, radii, kg, _ = floor_geometry(world)
    gravity = [float(v) for v in world.findtext("gravity").split()]
    need(floor == 0 and radii["rl"] == .08 and gravity == [0., 0., -9.80665]
         and float(world.findtext("physics/max_step_size")) == trial["step_s"], "Different pad")
    positions, parts = [], {}
    for group, name, mass in (("pallet", "load", 4), ("selected_carton", "parcel", 12)):
        link = world.find(f"./model[@name='{group}']/link[@name='{name}']")
        weight = trial["free_body_gravity"][group]
        need(kg[group] == mass == trial["mass_readback_kg"][group][name] == weight["mass_kg"]
             and math.dist(weight["world_force_n"], [mass*v for v in gravity]) < 1e-8
             and link.find("inertial/pose").get("relative_to") is None, "Load inertia frame changed")
        parts[name] = (mass, tuple(map(float, link.findtext("inertial/pose").split()[:3])))

    def box(name, piece):
        shape = world.find(f"./model/link[@name='{name}']/collision[@name='{piece}']")
        pose = tuple(map(float, shape.findtext("pose").split()))
        dims = tuple(map(float, shape.findtext("geometry/box/size").split()))
        need(pose[3:] == (0.,)*3 and not shape.find("pose").get("relative_to") and min(dims)>0,
             "Unexpected support shape")
        return tuple((x-w/2, x+w/2) for x, w in zip(pose, dims))

    for side in ("right", "left"):
        (start, tip), width, (_, z) = box("fork", "tine_"+side)
        need(start < tip, "Reversed fork")
        positions.extend((tip, y, z) for y in width)
    need(positions == sorted(positions, key=lambda p: p[1]) and len({(x, z) for x, _, z in positions}) == 1,
         "Uneven tips")
    return parts, positions, box("load", "deck"), [box("load", "runner_"+s) for s in ("left", "center", "right")]


def place(frame, handles, geo):
    fork, base, wheel = [frame["poses"]["rover"][i] for i in handles]
    load, parcel = (frame["poses"][g][0] for g in ("pallet", "selected_carton"))
    parts, tips, deck, runners = geo
    # Project the combined pallet and carton mass vertically. Positive distance
    # means behind the projected end line of the two tines. No inertial term.
    centres = [(parts[k][0], world_point(p, parts[k][1])) for k, p in (("load", load), ("parcel", parcel))]
    xy = [sum(m*v[i] for m, v in centres)/sum(m for m, _ in centres) for i in (0, 1)]
    ends = [world_point(fork, p) for p in tips]
    points = [shadow(load, end[:2], deck[2][0]) for end in ends]
    for a, b in zip(points[::2], points[1::2]):
        # Both outside corners must project inside the underside of the deck,
        # and the segment joining them must miss each full-length runner.
        need(all(lo < p < hi for point in (a, b) for (lo, hi), p in zip(deck[:2], point))
             and all(max(a[0], b[0]) < r[0][0] or min(a[0], b[0]) > r[0][1] for r in runners),
             "Tip outside a pallet pocket")
    x, y, z, w = base[3:]
    return dict(seq=frame["seq"], t=frame["time_s"], pallet=local(fork, load), box=local(load, parcel),
                tip_mm=1000*inward(ends[0], ends[-1], xy), gap_mm=1000*(wheel[2]-.08),
                roll_deg=math.degrees(math.atan2(2*(w*x+y*z), 1-2*(x*x+y*y))))


def trajectory(track, geo):
    names = track["link_order"]
    handles = [names["rover"].index(k) for k in ("fork", "base", "wheel_rl")]
    need(names["pallet"] == ["load"] and names["selected_carton"] == ["parcel"] and
         len(track["frames"]) == 1650, "Different bodies or duration")
    rows = []
    for n, frame in enumerate(track["frames"], 1):
        need(frame["seq"] == n and abs(frame["time_s"]-.02*n) < 1e-9, "Pose clock")
        if n >= 75:
            row = place(frame, handles, geo)
            rows.append(row)
            for k in ("pallet", "box"):
                row[k+"_mm"] = 1000*math.dist(row[k][:2], rows[0][k][:2])
    return rows


def history(rows, contact, report):
    # A missing pair in a retained message is not a measured zero. Save
    # the age of the last actual observation for each of the three pairs.
    period = report["preceding_s"]
    need(set(contact) == set(SUPPORT) and period == .070 and report["observations"] == len(rows),
         "Missing contact pair or wrong observation window")
    for label in SUPPORT:
        ticks = contact[label]
        need(ticks == sorted(set(ticks)), "Inconsistent contact timestamps")
        seen = 0
        for r in rows:
            i = bisect_right(ticks, r["t"]+1e-9)
            age = r["t"]-ticks[i-1] if i else math.inf
            retained = age <= period+1e-9
            r[label+"_ms"] = round(age*1000, 5) if retained else None
            seen += int(retained)
        need(seen == report["with_contact"][label], "Recent contact coverage changed")


def snapshot(row):
    return dict(seq=row["seq"], time_s=round(row["t"], 8),
                **{k: round(row[k], 7) for k in FIELDS},
                recent_ms={k: row[k+"_ms"] for k in SUPPORT})


def inspect(root, key, report):
    folder = root/key
    identity = CASES[key]
    ref, = [r for r in report["runs"] if (r["mode"], r["initial_height"], r["step_s"]) == identity]
    trial = json.loads(get(folder/"trial.json", ref["trial_sha256"]))
    need((trial["mode"], trial["height"], trial["step_s"]) == identity and
         trial["plan_sha256"] == report["plan_sha256"] and trial["run_id"] == ref["run_id"] and
         trial["world_sha256"] == ref["world_sha256"] == trial["files"]["world.sdf"] and
         trial["stop_request_s"] == ref["authorization"]["stop_request_s"], "Trial changed")
    sources = {k: trial["files"][k] for k in ("world.sdf", "poses.json.gz", "contact-packets.json.gz")}
    world = ElementTree.fromstring(get(folder/"world.sdf", sources["world.sdf"])).find("world")
    track = json.loads(gzip.decompress(get(folder/"poses.json.gz", sources["poses.json.gz"])))
    need(track["run_id"] == trial["run_id"], "Wrong trajectory")
    rows = trajectory(track, geometry(world, trial))
    get(folder/"contact-packets.json.gz", sources["contact-packets.json.gz"])
    _, contacts = wheel_packets(folder)
    motion = ref["motion"]
    history(rows, contacts, motion["observed_support"])
    extreme = {k: (min(rows, key=lambda r: r[k]) if k == "tip_mm" else
                   max(rows, key=lambda r: abs(r[k]) if k == "roll_deg" else r[k])) for k in FIELDS}
    for field, expected in (("pallet_mm", motion["maximum_pallet_fork_xy_shift_m"]*1000),
                            ("box_mm", motion["maximum_carton_pallet_xy_shift_m"]*1000),
                            ("roll_deg", motion["maximum_base_roll_deg"]),
                            ("gap_mm", motion["maximum_wheel_floor_gap_m"]["rl"]*1000)):
        need(abs(abs(extreme[field][field])-expected) < 1e-8, "Different measured "+field)
    out = dict(run=trial["run_id"], case=key, repeat=root.name == REPEAT, step_s=trial["step_s"],
               stop_s=trial["stop_request_s"], trial_sha256=ref["trial_sha256"], sources=sources,
               observation=motion["observed_support"], outcome=ref["outcome"], last=snapshot(rows[-1]),
               extremes={k: snapshot(r) for k, r in extreme.items()})
    if root == BASE and key in ("direct-high", "direct-low"):
        out["detail"] = [snapshot(r) for r in rows if 267 <= r["seq"] <= 312]
    return out


def evaluate():
    plan = get(BASE/"plan.json")
    v = json.loads(plan)
    need(v["warmup_s"] == 1.5 and v["controller_step_s"] == .02 and v["end_s"] == 33
         and v["donor_slot"] == "F-N2-L3-B5", "Different clock or source carton")
    runs, receipts = [], []
    for root, cases in ((BASE, tuple(CASES)), (BASE/REPEAT, EXTRA)):
        raw = get(root/"report.json")
        report = json.loads(raw)
        need(report["plan_sha256"] == sha256(plan).hexdigest() and len(cases) == len(report["runs"]),
             "Unmatched cases")
        receipts.append(sha256(raw).hexdigest())
        for key in cases:
            runs.append(inspect(root, key, report))
    need(len({r["run"] for r in runs}) == 9, "Missing independent run")
    for r in runs[6:]:
        base, = [b for b in runs[:6] if b["case"] == r["case"]]
        need(base["sources"]["world.sdf"] == r["sources"]["world.sdf"], "Repeat on different geometry")
    return dict(schema="lw-free-load-braking/1", plan=sha256(plan).hexdigest(), reports=receipts,
                reference_s=v["warmup_s"], poses=sum(r["observation"]["observations"] for r in runs),
                scope="Gravity projection to the tine end line. Each maximum uses its own sample. "
                      "Contact ages refer to retained solver messages. No hardware rating.", runs=runs)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--record", type=Path)
    arg = cli.parse_args()
    data = evaluate()
    if arg.record:
        with arg.record.open("x", encoding="utf8", newline="\n") as f:
            json.dump(data, f, indent=2, allow_nan=False)
            f.write("\n")
    else:
        need(json.loads(get(FILE)) == data, "Different free-load observations")
    print("PASS", data["poses"], "observations from", len(data["runs"]), "trials")
    for trial in data["runs"]:
        print(trial["run"], trial["case"], {k: abs(r[k]) for k, r in trial["extremes"].items()})
