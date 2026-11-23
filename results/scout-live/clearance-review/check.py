"""Review archived rigid-body and visual-guide envelopes against fixed machine and table solids."""
import argparse
import base64
import gzip
import hashlib
import json
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT))
from sim.scout_factory import factory_world
from sim.scout_floor_scene import world_bindings
from gazebo_bridge.crossing_contacts import decode

ENV = {"source", "receiver", "north_wall", "south_wall"}
AGENT = {"body", "left", "right", "trim", "forearm_l", "forearm_r", "carriage_l", "carriage_r", "pad_l", "pad_r"}


def point(body, local):
    center, axes = body
    return center + np.einsum("tij,i->tj", axes, local)


def frame(p):
    q = p[:, 3:]
    assert np.allclose(np.linalg.norm(q, axis=1), 1)
    v, w = q[:, :3], q[:, 3:]
    axes = []
    for axis in np.eye(3):
        twice = 2*np.cross(v, axis)
        axes.append(axis + w*twice + np.cross(v, twice))
    return p[:, :3], np.stack(axes, axis=1)


def read_solids(sdf, poses):
    shapes = {}
    root = ET.fromstring(sdf)
    for name, (model, link) in world_bindings(sdf).items():
        if name not in ENV | AGENT | {"specimen"}:
            continue
        node = root.find(f"world/model[@name='{model}']/link[@name='{link}']")
        for solid in node.findall("collision"):
            local = [float(v) for v in solid.findtext("pose", "0 0 0 0 0 0").split()]
            assert local[3:] == [0., 0., 0.]
            geom = solid.find("geometry")[0]
            if geom.tag == "box":
                half = np.fromstring(geom.findtext("size"), sep=" ")/2
            else:
                assert geom.tag == "sphere"
                half = float(geom.findtext("radius"))
            shapes[name+"/"+solid.get("name")] = point(poses[name], local[:3]), poses[name][1], half
    return shapes


def guides(bodies):
    """Rebuild the square cross-section beams of the pre-review ScoutFactory linkage()."""
    shapes = {}

    def beam(name, a, b, width):
        delta = b-a
        length = np.linalg.norm(delta, axis=1)
        axis = delta / np.maximum(length[:, None], 1e-15)
        ref = np.where((np.abs(axis[:, 2]) > .9)[:, None], [0., 1., 0.], [0., 0., 1.])
        side = np.cross(axis, ref)
        side /= np.maximum(np.linalg.norm(side, axis=1)[:, None], 1e-15)
        axes = np.stack([axis, side, np.cross(axis, side)], axis=1)
        half = np.column_stack([length/2, np.full(len(a), width/2), np.full(len(a), width/2)])
        shapes[name] = ((a+b)/2, axes, half)

    for side, sign in [("l", 1), ("r", -1)]:
        c, f, j = (bodies[k+"_"+side] for k in ("carriage", "forearm", "pad"))
        for name, a, b, width in [("lift", point(bodies["body"], [.025, sign*.035, .037]), c[0], .006),
                                  ("reach", c[0], f[0], .005)]:
            beam(f"{side}/{name}_core", a, b, width*.64)
            beam(f"{side}/{name}_sleeve", a, a + .56*(b-a), width)
        beam(side+"/tip", point(f, [.020, 0, 0]), j[0], .0036)
    return shapes


def signed_gap(moving, fixed):
    """Signed separating-axis gap (boxes); Euclidean surface gap (sphere/box)."""
    center, axes, extent = moving
    origin, fixed_axes, half = fixed
    assert np.allclose(origin, origin[0]) and np.allclose(fixed_axes, np.eye(3))
    d = center - origin
    if np.isscalar(extent):
        dist = np.abs(d) - half
        return np.linalg.norm(np.maximum(dist, 0), axis=1) + np.minimum(dist.max(axis=1), 0) - extent
    ext = np.broadcast_to(extent, (len(d), 3))
    # Face normals, then the nine normalized cross-product axes for edge/edge separation.
    world_proj = np.einsum("tij,ti->tj", np.abs(axes), ext)
    sep = (np.abs(d) - half - world_proj).max(axis=1)
    face = np.abs(np.einsum("ti,tji->tj", d, axes)) - ext - np.einsum("tij,j->ti", np.abs(axes), half)
    sep = np.maximum(sep, face.max(axis=1))
    for a in range(3):
        for e in np.eye(3):
            raw = np.cross(axes[:, a], e)
            length = np.linalg.norm(raw, axis=1)
            unit = raw / np.maximum(length[:, None], 1e-15)
            gap = (np.abs((unit*d).sum(axis=1)) - (np.abs(unit)*half).sum(axis=1)
                   - (np.abs(np.einsum("tij,tj->ti", axes, unit))*ext).sum(axis=1))
            sep = np.maximum(sep, np.where(length > 1e-10, gap, -np.inf))
    if np.ndim(extent) == 2:  # display omits beams with endpoint separation <= 0.4 mm
        sep = np.where(ext[:, 0] > .0002, sep, np.inf)
    return sep


def intervals(mask):
    edges = np.diff(np.r_[False, mask, False].astype(int))
    return zip(np.flatnonzero(edges == 1), np.flatnonzero(edges == -1)-1)


def check_known_geometry():
    center = np.zeros((1, 3))
    identity = np.eye(3)[None]
    fixed = (center, identity, np.ones(3))
    n = 1/np.sqrt(2)
    angle = np.array([[[n,n,0],[-n,n,0],[0,0,1.]]])
    # The corner of the fixed box is diagonally separated from this thin rotated rail.
    # A world-axis bounding box comparison alone reports a false overlap.
    dynamic = (np.array([[1.2,1.2,0.]]), angle, np.array([.02,.4,.1]))
    assert np.isclose(signed_gap(dynamic, fixed)[0], .4*n-.02)
    assert np.isclose(signed_gap((np.array([[2.,2.,0]]), identity, .5), fixed)[0], np.sqrt(2)-.5)
    assert np.isclose(signed_gap((np.array([[1.4,0.,0.]]), identity, np.full(3,.5)), fixed)[0], -.1)


def pair_summary(name, shape, fixed, t):
    sep = signed_gap(shape, fixed)
    if not np.isfinite(sep).any():
        return None
    k = int(sep.argmin())
    out = dict(part=name, gap_mm=round(float(1000*sep[k]), 4), at_s=float(t[k]))
    events = [(i, j) for i, j in intervals(sep < -.00001)]
    if events:
        out["overlap_gt_0_01mm_s"] = [[float(t[i]), float(t[j])] for i, j in events]
    d = shape[0]-fixed[0]
    center_in = (np.abs(d) < fixed[2]).all(axis=1) & (sep < 0)
    if center_in.any():
        out["shape_center_inside_s"] = [[float(t[i]), float(t[j])] for i, j in intervals(center_in)]
    # Linear interpolation between adjacent samples at the fixed solid's x-center plane.
    # A sign change while Y and Z lie strictly inside is an inter-sample centerline witness.
    crossed = np.flatnonzero(d[:-1, 0]*d[1:, 0] < 0)
    through = []
    for i in crossed:
        q = -d[i, 0]/(d[i+1, 0]-d[i, 0])
        yz = d[i, 1:] + q*(d[i+1, 1:]-d[i, 1:])
        if (np.abs(yz) < fixed[2][1:]).all():
            through.append(round(float(t[i]+q*(t[i+1]-t[i])), 5))
    if through:
        out["interpolated_centerline_crossing_s"] = through
    if np.ndim(shape[2]) == 2:  # Test the actual longitudinal center segment of a drawn rod.
        longitudinal = shape[1][:, 0]*shape[2][:, :1]
        a = d-longitudinal
        b = 2*longitudinal
        still = np.abs(b)<1e-12
        low = (-fixed[2]-a)/np.where(still, 1., b)
        high = (fixed[2]-a)/np.where(still, 1., b)
        enter = np.maximum(0., np.where(still, -np.inf, np.minimum(low, high)).max(axis=1))
        leave = np.minimum(1., np.where(still, np.inf, np.maximum(low, high)).min(axis=1))
        pierced = ((leave-enter > 1e-7) & (~(still & (np.abs(a)>=fixed[2])).any(axis=1))
                   & (shape[2][:, 0]>.0002))
        if pierced.any():
            out["beam_axis_inside_s"] = [[float(t[i]), float(t[j])] for i,j in intervals(pierced)]
    return out


def physical_contacts(folder):
    packet_path = folder/"contact-packets.json.gz"
    meta = json.loads((folder/"handling.json").read_bytes())
    assert hashlib.sha256(packet_path.read_bytes()).hexdigest() == meta["artifact_sha256"][packet_path.name]
    groups = {}
    for packet in json.loads(gzip.decompress(packet_path.read_bytes())):
        for event in decode(base64.b64decode(packet, validate=True)):
            pair = sorted([event["collision1"]["name"], event["collision2"]["name"]])
            if not event["points"]:
                continue
            if not any(n.startswith(("source_table::","receiving_table::","north_wall::","south_wall::")) for n in pair):
                continue
            label = " / ".join(pair)
            group = groups.setdefault(label, {"records":0, "first_s":float("inf"), "last_s":0})
            group["records"] += 1
            group["first_s"] = min(group["first_s"], event["sim_s"])
            group["last_s"] = max(group["last_s"], event["sim_s"])
    return dict(sorted(groups.items()))


def run(key, entry):
    base = HERE.parent
    display = base/entry["journal"]
    content = gzip.decompress(display.read_bytes())
    assert hashlib.sha256(content).hexdigest() == entry["journal_sha256"]
    raw = display.with_name("control.ndjson.gz")
    if raw.exists():
        assert hashlib.sha256(raw.read_bytes()).hexdigest() == json.loads((raw.parent/"handling.json").read_bytes())["artifact_sha256"]["control.ndjson.gz"]
        content = gzip.decompress(raw.read_bytes())
    rows = [json.loads(line) for line in content.splitlines()]
    t = np.array([r["time_s"] for r in rows])
    assert np.all(np.diff(t) > 0)
    data = np.asarray([r["poses"] for r in rows])
    bodies = {name: frame(data[:, i]) for i, name in enumerate(rows[0]["links"])}
    mode = key.split("-")[0]
    mass = int(key.split("-")[1][:-1]) if mode == "handling" else 2
    sdf = factory_world(mode, mass_g=mass)
    assert hashlib.sha256(sdf).hexdigest() == entry["world_sha256"]
    solids = read_solids(sdf, bodies)
    groups = {"robot": {k: s for k, s in solids.items() if k.split("/")[0] in AGENT}}
    if mode == "handling":
        groups.update(specimen={"specimen/loose": solids["specimen/loose"]}, visual_guides=guides(bodies))
    fixed = {k: s for k, s in solids.items() if k.split("/")[0] in ENV}
    clearance = {}
    for obstacle, box in fixed.items():
        clearance[obstacle] = {}
        for group, moving in groups.items():
            records = [pair_summary(n, s, box, t) for n, s in moving.items()]
            records = sorted((r for r in records if r), key=lambda r: r["gap_mm"])
            clearance[obstacle][group] = dict(closest=records[0], other_overlaps=[r for r in records[1:] if r["gap_mm"] < -.01 or "interpolated_centerline_crossing_s" in r])
    out = dict(world_sha256=entry["world_sha256"], displayed_journal_sha256=entry["journal_sha256"],
               pose_source=(raw if raw.exists() else display).relative_to(ROOT).as_posix(),
               frame_count=len(rows), start_s=float(t[0]), end_s=float(t[-1]), max_interval_s=round(float(np.diff(t).max()), 6),
               obstacles=clearance)
    if mode == "handling":
        pitch = np.array([r["telemetry"]["pitch_deg"] for r in rows])
        roll_axis = bodies["body"][1][:, 1]
        up_axis = bodies["body"][1][:, 2]
        roll = np.rad2deg(np.arctan2(roll_axis[:, 2], up_axis[:, 2]))
        for label, values in [("pitch", pitch), ("roll", roll)]:
            im = int(np.argmax(np.abs(values)))
            out["largest_abs_"+label] = dict(degrees=round(float(values[im]), 5), at_s=float(t[im]))
        tilt = np.rad2deg(np.arccos(np.clip(bodies["specimen"][1][:, 2, 2], -1., 1.)))
        im = int(tilt.argmax())
        out["specimen_up_axis_tilt"] = dict(peak_deg=round(float(tilt[im]), 5), at_s=float(t[im]),
                                             final_deg=round(float(tilt[-1]), 5),
                                             final_center_m=bodies["specimen"][0][-1].round(7).tolist())
        out["instrumented_table_machine_solver_records"] = physical_contacts(raw.parent)
    elif (display.parent/"crossing_contacts.json").exists():
        match = json.loads((display.parent/"crossing_contacts.json").read_bytes())
        out["crossing_solver_pair_summary"] = match["pairs"]
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    check_known_geometry()
    registry = json.loads((HERE.parent/"factory-recordings.json").read_bytes())
    results = {}
    for key in sorted(registry, key=lambda s: (not s.startswith("handling"), s)):
        results[key] = run(key, registry[key])
        print(key, [(k,v["robot"]["closest"]["gap_mm"],v.get("visual_guides",{}).get("closest",{}).get("gap_mm")) for k,v in results[key]["obstacles"].items()], flush=True)
    doc = {"schema":"factory-clearance-review/1", "runs":results}
    dst = HERE/"audit.json"
    if args.check:
        from scripts.evidence_compare import check_record
        check_record(json.loads(dst.read_bytes()), doc)
    else:
        dst.write_text(json.dumps(doc, indent=2, allow_nan=False)+"\n", encoding="utf-8")


if __name__ == "__main__":
    main()
