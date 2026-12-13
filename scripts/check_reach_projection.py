"""Where did the recorded truck carry its combined mass during straight rack pickup?

Read archived link transforms and inertial offsets directly, independently of the
browser mass estimator. This is a gravitational projection, not a zero-moment
point, tire load, safety rating or prediction of what would happen in a turn.
"""
import argparse
import csv
import gzip
import hashlib
import io
import json
import math
from pathlib import Path
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
BANK = ROOT / "results/endurance-v2/shipping-pallet-matrix"
OUTPUT = ROOT / "results/web-sweep/reach-balance/placement.json"
PHASES = ("RETRACT", "TRAVEL_HEIGHT", "CARRY")  # check_shipping_matrix's loaded support interval
DONOR = "F-N2-L3-B5"


def need(condition, label):
    if not condition:
        raise ValueError(label)


def get(path, expected=None):
    data = path.read_bytes()
    if expected:
        need(hashlib.sha256(data).hexdigest() == expected, "Different source " + path.name)
    return data


def world_point(pose, point):
    """Translate + rotate a link-local point by its recorded XYZ/xyzw pose."""
    x, y, z, a, b, c, d = pose
    u, v, w = point
    need(abs(a*a + b*b + c*c + d*d - 1) < 1e-7, "Invalid link quaternion")
    i, j, k = 2*(b*w-c*v), 2*(c*u-a*w), 2*(a*v-b*u)
    return (x+u+d*i+b*k-c*j, y+v+d*j+c*i-a*k, z+w+d*k+a*j-b*i)


def inward(a, b, center):
    """Signed distance in the floor plane, going counterclockwise around the tires."""
    dx, dy = b[0]-a[0], b[1]-a[1]
    return (dx*(center[1]-a[1]) - dy*(center[0]-a[0])) / math.hypot(dx, dy)


def bodies(world, order, readback, plan):
    origin = "0 0 0 0 0 0"
    need(set(order) == set(readback) == {"rover", "selected_carton", "pallet"}, "Unexpected assembly")
    ground = world.find("./model[@name='ground']/link/collision")
    z = float(ground.findtext("pose").split()[2])
    depth = float(ground.findtext("geometry/box/size").split()[2])
    need(z + depth/2 == 0, "Different floor")
    links = []
    for group, names in order.items():
        model = world.find(f"./model[@name='{group}']")
        need(set(names) == set(readback[group]) and len(set(names)) == len(names), "Link list changed")
        for index, name in enumerate(names):
            link = model.find(f"./link[@name='{name}']")
            mass = float(link.findtext("inertial/mass"))
            offset = link.find("inertial/pose")
            need(mass == readback[group][name] and (offset is None or not offset.get("relative_to")),
                 "Inertial frame or mass changed")
            local = tuple(map(float, link.findtext("inertial/pose", origin).split()[:3]))
            if name.startswith("wheel_"):
                tire = link.find("collision")
                need(float(tire.findtext("geometry/sphere/radius")) == plan["wheel_radius_m"] and
                     tire.findtext("pose", origin) == origin, "Expected centered tire spheres")
            links.append((group, index, mass, local))
    need(len(links) == 13 and sum(readback["selected_carton"].values()) == plan["carton_mass_kg"]
         and sum(readback["pallet"].values()) == plan["pallet_mass_kg"] and
         math.isclose(sum(readback["rover"].values()), plan["truck_mass_kg"]), "Unexpected loaded mass")
    return links


def at_frame(poses, links, wheels, mass, radius):
    mx = my = mz = 0.
    for group, index, m, offset in links:
        x, y, z = world_point(poses[group][index], offset)
        mx += m*x
        my += m*y
        mz += m*z
    cg = mx/mass, my/mass, mz/mass
    tire = [poses["rover"][i] for i in wheels]
    sides = list(zip(tire, tire[1:] + tire[:1]))
    distances = [inward(a, b, cg) for a, b in sides]
    return cg[2], distances[0], min(distances), max(0., max(w[2]-radius for w in tire))


def address(folder, plan, evidence, slot, mode):
    trial = json.loads(get(folder / "trial.json", evidence["trial_sha256"]))
    run = trial["run_id"]
    need(run == evidence["run_id"] and trial["mode"] == mode and trial["slot"] == slot
         and trial["model_id"] == plan["model_id"] and trial["control_s"] == plan["control_s"],
         "Wrong trial identity")
    get(BANK / "plan.json", trial["plan_sha256"])
    def data(key):
        return get(folder / key, trial["files"][key])
    sdf = ET.fromstring(data("world.sdf")).find("world")
    track = json.loads(gzip.decompress(data("poses.json.gz")))
    rows = list(csv.DictReader(io.StringIO(data("trace.csv").decode("utf8"))))
    wire = json.loads(gzip.decompress(data("wire.json.gz")))
    need(track["frame"] == "world XYZ metres, quaternion xyzw" and track["run_id"] == run and
         len(rows) == len(track["frames"]) == trial["samples"] == len(wire), "Unpaired sources")
    if mode == "QNX":
        native = json.loads(data("native.json"))
        need(native["run_id"] == run and native["guest_elf_sha256"] == evidence["control_elf_sha256"],
             "Wrong guest record")
    order = track["link_order"]
    links = bodies(sdf, order, trial["mass_readback_kg"], plan)
    mass = math.fsum(body[2] for body in links)
    wheels = [order["rover"].index("wheel_"+k) for k in ("fr", "fl", "rl", "rr")]
    groups = {name: [] for name in PHASES}
    for index, (row, frame, packet) in enumerate(zip(rows, track["frames"], wire), 1):
        phase = row["phase"]
        if phase not in groups:
            continue
        t = frame["time_s"]
        need(index == frame["seq"] == packet["seq"] == int(row["seq"]) and float(row["time_s"]) == t
             and row["slot"] == slot and packet["command"].split()[:5] ==
             ["LWPM1", "C", run, str(index), phase], "Pose, address or command mismatch")
        z, front, nearest, up = at_frame(frame["poses"], links, wheels, mass, plan["wheel_radius_m"])
        groups[phase].append((index, z, front, nearest, up, int(row["wheel_mask"]), abs(float(row["forward_mps"]))))
    phases = {}
    for phase, samples in groups.items():
        seq, z, front, nearest, up, mask, speed = zip(*samples)
        need(seq[-1]-seq[0]+1 == len(seq), "Noncontiguous transfer phase")
        phases[phase] = {
            "first_seq": seq[0], "last_seq": seq[-1], "samples": len(seq),
            "cg_height_mm": [round(min(z)*1000, 3), round(max(z)*1000, 3)],
            "min_front_mm": round(min(front)*1000, 3), "min_front_seq": seq[front.index(min(front))],
            "min_edge_mm": round(min(nearest)*1000, 3), "max_positive_gap_mm": round(max(up)*1000, 6),
            "four_contact_masks": mask.count(15), "peak_abs_forward_mps": round(max(speed), 6),
        }
    return dict(slot=slot, tier=trial["registration"]["tier"], mode=mode, run=run,
                step_s=trial["step_s"], trial_sha256=evidence["trial_sha256"], phases=phases)


def evaluate():
    report = json.loads(get(BANK / "report.json"))
    plan = json.loads(get(BANK / "plan.json", report["plan_sha256"]))
    trials = [address(BANK/slot, plan, row, slot, "QNX") for slot, row in sorted(report["cases"].items())]
    need(len(trials) == len({t["run"] for t in trials}) == 30, "Missing shelf or repeated trial")
    fine = address(BANK/("host-fine-"+DONOR), plan, report["finer"][DONOR], DONOR, "HOST")
    return {
        "schema": "loadwise-rack-projection/1",
        "scope": "Straight Gazebo picks. Rigid COM projection inside wheel centers. Fixed archived mass at every bay. No PT1 transfer.",
        "model": plan["model_id"], "truck_kg": plan["truck_mass_kg"], "carton_kg": plan["carton_mass_kg"],
        "pallet_kg": plan["pallet_mass_kg"], "control_s": plan["control_s"], "contact_memory_s": plan["contact_memory_s"],
        "trials": trials, "fine": fine,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--record", type=Path, help="Write to a fresh location instead of checking the committed result")
    args = parser.parse_args()
    result = evaluate()
    if args.record:
        with args.record.open("x", encoding="utf-8", newline="\n") as f:
            json.dump(result, f, indent=2, allow_nan=False)
            f.write("\n")
    else:
        need(result == json.loads(get(OUTPUT)), "Different recorded mass projection")
    intervals = [s for r in result["trials"] for s in r["phases"].values()]
    print("PASS", len(result["trials"]), "archived picks and one separate host repeat")
    print(sum(s["four_contact_masks"] for s in intervals), "four-wheel masks among",
          sum(s["samples"] for s in intervals), "loaded samples")
    print("Minimum projected front distance", min(s["min_front_mm"] for s in intervals), "mm")
