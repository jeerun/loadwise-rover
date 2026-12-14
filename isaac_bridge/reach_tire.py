"""Prepare two independent 50 Hz Gazebo tracks for optical inspection.

The archive's gap is the measured hub height minus the specified radius.
The visible tread is faceted, turns with the wheel and has finite width.
Keep the two heights, and the retained contact messages, distinct.
"""
import argparse
import base64
import gzip
import json
import math
from pathlib import Path
import struct
from xml.etree import ElementTree

from operator_ui.export_reach_stop import BASE, CASES, JOINTS, ORDER, ROOT, brief, get, need, pack, sha
from scripts.check_reach_projection import world_point

ACCOUNT = ROOT / "results/web-sweep/reach-balance"
OPTICAL = ACCOUNT / "optics/film.json"
FOLDER = ACCOUNT / "tire"
NAMES = [*JOINTS, "load", "parcel"]
KEYS = ("direct-high", "direct-low")
RANGE = range(267, 313)
HUB = "wheel_rl"
# The tire follows the left rear knuckle. Keep the floor fixed in world Z.
SPAN = 128.  # mm
CENTER = 32.  # mm above ground
HEIGHT = 80.  # mm
TREAD = 744
WIDTH = 1536
SIZE = (WIDTH, round(WIDTH * HEIGHT / SPAN))
VIEWS = ("rig", "tire")


def corners(raw, matrix):
    """Project only indexed vertices. The label atlas has unused vertices for 29 other bays."""
    points = list(struct.iter_unpack("<fff", base64.b64decode(raw["p"], validate=True)))
    hidden = raw.get("i")
    ids = sorted(set(i for i, in struct.iter_unpack("<I", base64.b64decode(hidden, validate=True)))) if hidden else range(len(points))
    need(len(ids) >= 3 and 0 <= min(ids) and max(ids) < len(points), "Bad index buffer")
    need(len(matrix) == 16 and matrix[3::4] == [0, 0, 0, 1], "Projective part")
    result = []
    for i in ids:
        x, y, z = points[i]
        result.append(tuple(matrix[a]*x + matrix[a+4]*y + matrix[a+8]*z + matrix[a+12] for a in range(3)))
    return result


def bounds(mesh):
    return [[round(f(a)*1000, 3) for a in zip(*mesh)] for f in (min, max)]


def isolate(path):
    """Split the browser's single package back into the two independent recorded links."""
    claim = json.loads(get(OPTICAL))
    source = json.loads(gzip.decompress(get(path, claim["scene"])))
    need(set(source["links"]) == set(JOINTS) | {"package"}, "Wrong donor")
    instances, material_ids, geometry_ids = [], [], []
    parcel, pallet, tires = [], [], {}
    for p, g, m, transform in source["instances"]:
        if not p.startswith("reach/"):
            continue
        link = p.split("/")[1]
        raw = source["geometry"][g]
        transform = transform[:]
        if link == "package":
            # Browser package origin is carton center. Pallet origin is on the runner feet.
            if g == 706:
                transform[14] += .355
                link = "load"
                pallet.extend(corners(raw, transform))
            else:
                link = "parcel"
                parcel.extend(corners(raw, transform))
        elif link == HUB:
            need(g not in tires, "Duplicated rear wheel part")
            tires[g] = corners(raw, transform)
        if m not in material_ids:
            material_ids.append(m)
        if g not in geometry_ids:
            geometry_ids.append(g)
        instances.append(["truck/"+link, geometry_ids.index(g), material_ids.index(m), transform])
    need({i[0] for i in instances} == {"truck/"+name for name in NAMES} and len(instances) == 88,
         "Wrong wheel, truck or load geometry")
    need(bounds(pallet) == [[-342.5, -395., 0.], [342.5, 395., 110.]] and
         bounds(parcel) == [[-340.999, -397., -245.], [341., 395., 247.]], "Package split or printed film changed")
    tread = tires.pop(TREAD)

    def radius(points):
        return max(math.hypot(x, z) for x, _, z in points)

    need(len(tires) == 11 and max(map(radius, tires.values())) < .079 and
         abs(radius(tread) - .08) < 2e-6, "Unexpected outer surface")
    visual = dict(instances=instances, materials=[source["materials"][m] for m in material_ids],
                  geometry=[source["geometry"][g] for g in geometry_ids])
    return visual, sorted(set(tread))


def calibrated_height(pose, vertices):
    """The lowest point of a planar triangle is at one or more of its vertices."""
    _, _, z, a, b, c, d = pose
    zz = 1-2*(a*a+b*b)
    xz, yz = 2*(a*c-b*d), 2*(b*c+a*d)
    return 1000*(z + min(xz*p + yz*q + zz*r for p, q, r in vertices))


def optical_axis(wheel):
    x, y = wheel[:2]
    a, b, _ = world_point(wheel, (0, 1, 0))
    angle = math.atan2(b-y, a-x)
    return [math.cos(angle), math.sin(angle), 0.]


def unit(row, meta, vertices):
    poses = dict(zip(NAMES, row["pose"], strict=True))
    need(all(len(p) == 7 and all(map(math.isfinite, p)) and abs(math.hypot(*p[3:])-1) < 1e-7
             for p in poses.values()), "Invalid pose")
    pose = poses[HUB]
    axis = optical_axis(pose)
    gap = row["gap"][ORDER.index("rl")]
    need(abs(gap-(1000*pose[2]-80)) < 1e-7 and abs(row["seq"]*.02-row["t"]) < 1e-8 and
         math.dist(optical_axis(poses["knuckle_rl"]), axis) < 1e-5, "Wrong axle, gap or pose")
    # The tire camera can translate and yaw. It can never pitch, follow the
    # rising wheel vertically, or use a different scale for one truck.
    aim = [pose[0], pose[1], CENTER/1000]
    eye = [aim[j] + .4*axis[j] for j in range(3)]
    minimum = calibrated_height(pose, vertices)
    need(abs(minimum-gap) < .12, "Visible tread deviates from declared radius")
    return dict(run=meta["run"], seq=row["seq"], time=row["t"], links=poses,
                gap_mm=round(gap, 9), mesh_mm=round(minimum, 9), speed=row["speed_mps"],
                stroke=row["mast_m"], forces=row["forces"], stop=row["phase"] == "HOST_STOP",
                eye=eye, aim=aim)


def trace(key, plan, report, vertices):
    mode, height, dt = CASES[key]
    ref, = (r for r in report["runs"] if (r["mode"], r["initial_height"], r["step_s"]) == (mode, height, dt))
    index = json.loads(get(ACCOUNT / "stop/cases.json"))
    meta, frames = pack(key, plan, ref)
    need(all(index["runs"][key][k] == v for k, v in brief(meta, frames).items()),
         "Independent stop check does not match")
    need(meta["mode"] == "HOST_DIRECT" and meta["floor"] == 0 and meta["radii"]["rl"] == .08 and
         meta["request"] == 75 and meta["stop"] == 275, "Different test")
    world = ElementTree.fromstring(get(BASE/key/"world.sdf", meta["sources"]["world.sdf"]))
    for name, dims in (("pallet", [.68, .79, .02]), ("selected_carton", [.68, .79, .49])):
        unit_size = world.findtext(f".//model[@name='{name}']/link/collision/geometry/box/size")
        need(list(map(float, unit_size.split())) == dims, "Unexpected pallet or carton")
    timeline = [unit(frames[i-meta["request"]], meta, vertices) for i in RANGE]
    return dict(sources=meta["sources"], run=meta["run"], frames=timeline)


def movement(scene_hash, vertices):
    report = json.loads(get(BASE/"report.json"))
    plan = json.loads(get(BASE/"plan.json", report["plan_sha256"]))
    data = {k: trace(k, plan, report, vertices) for k in KEYS}
    for i in RANGE:
        a, b = [d["frames"][i-RANGE.start] for d in data.values()]
        need(a["seq"] == b["seq"] == i and a["stop"] == b["stop"] == (i >= 275)
             and a["time"] == b["time"] and a["run"] != b["run"] and a["stroke"] > b["stroke"]+2.,
             "Mixed records or brake clocks")
    return dict(schema="lw-tire-motion/1", scene=scene_hash, plan=report["plan_sha256"],
                indexed_tread_vertices=len(vertices), axis=list(ORDER), links=NAMES,
                width_mm=SPAN, height_mm=HEIGHT, center_mm=CENTER, jobs=data)


def create(scene):
    visual, vertices = isolate(scene)
    return visual, movement(sha(get(scene)), vertices)


def program(prefix, probe=False):
    """Interleave neither cameras nor settings within a take."""
    parts = []
    seq = [289, 277, 267, 312] if probe else list(RANGE)
    for view in VIEWS:
        for key in KEYS:
            tight = view == "tire"
            settings = dict(id=prefix+"_"+view+"_"+key[7:], seq=seq, view=view, key=key, iso=148 if tight else 265,
                            lights=[1540, 1670, 1350, 1200, 4900, 3250] if tight else [2670, 2740, 1520, 1810, 0, 0],
                            dome=320, aperture=SPAN/100 if tight else 36.,
                            focal=50 if tight else 83, samples=24 if probe else 128)
            if not tight:
                settings.update(eye=[1.45, -5., 1.1], aim=[-1.96, 1.5, 1.69])
            parts.append(settings)
    return parts


def write_sweep(scene, where):
    _, vertices = isolate(scene)
    data = movement(sha(get(scene)), vertices)
    where.mkdir(parents=True, exist_ok=False)
    raw = json.dumps(data, separators=(",", ":"), allow_nan=False).encode("ascii")
    (where/"motion.json.gz").write_bytes(gzip.compress(raw, mtime=0))
    (where/"vertices.bin.gz").write_bytes(gzip.compress(
        b"".join(struct.pack("<ddd", *p) for p in vertices), mtime=0))
    for slug in ("probe", "film"):
        (where/f"{slug}.json").write_text(json.dumps(program(slug, slug=="probe"), indent=2)+"\n",
                                          encoding="utf-8", newline="\n")
    for key, job in data["jobs"].items():
        frames = job["frames"]
        top = max(frames, key=lambda x: x["gap_mm"])
        print(key, len(frames), "peak", top["seq"], top["gap_mm"], "mesh", top["mesh_mm"],
              "max discrepancy", max(abs(x["mesh_mm"]-x["gap_mm"]) for x in frames))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("scene", type=Path)
    cli.add_argument("where", type=Path)
    args = cli.parse_args()
    write_sweep(args.scene, args.where)
