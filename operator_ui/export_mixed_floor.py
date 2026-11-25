"""Build the offline three-vehicle floor desk from one physical recording and its two native UHD views."""
import argparse
import base64
import csv
import gzip
import hashlib
import json
import math
from pathlib import Path
import sys
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from isaac_bridge.check_industrial import jpeg_size
from operator_ui.display_font import display_font

TRIAL = ROOT / "results/endurance-v2/mixed-floor"
STUDIO = ROOT / "results/endurance-review/mixed-floor"
OUTPUT = ROOT / "submission/Mixed-Floor.html"
LAYOUT = ROOT / "results/endurance-v2/portal-fleet/layout.json"
ACTORS = {"forklift": "rover", "endurance": "carrier", "scout": "balance_scout", "pallet": "pallet"}


def require(check, message):
    if not check:
        raise ValueError(message)


def read(path):
    return json.loads(path.read_bytes())


def digest(content):
    return hashlib.sha256(content).hexdigest()


def encode(content):
    return base64.b64encode(content).decode("ascii")


def shape_points(geometry):
    """Vertices for a metric top-down projection. The cylinder approximation is inscribed."""
    shape = geometry[0]
    if shape.tag == "box":
        dx, dy, dz = (float(s)/2 for s in shape.findtext("size").split())
        return [[x, y, z] for x in (-dx, dx) for y in (-dy, dy) for z in (-dz, dz)]
    if shape.tag == "cylinder":
        radius = float(shape.findtext("radius"))
        dz = float(shape.findtext("length"))/2
        return [[radius*math.cos(i*math.pi/8), radius*math.sin(i*math.pi/8), z]
                for z in (-dz, dz) for i in range(16)]
    if shape.tag == "sphere":
        radius = float(shape.findtext("radius"))
        return [[radius*math.sin(j*math.pi/4)*math.cos(i*math.pi/8),
                 radius*math.sin(j*math.pi/4)*math.sin(i*math.pi/8), radius*math.cos(j*math.pi/4)]
                for j in range(5) for i in range(16)]
    raise ValueError("Unsupported projected collision shape: " + shape.tag)


def projectable_shapes(world, orders):
    """Bake SDF collision vertices into the recorded link's local metre frame."""
    bodies = {}
    for id_, model_name in ACTORS.items():
        model = world.find(f".//world/model[@name='{model_name}']")
        require(model is not None, "Missing actor " + model_name)
        shapes = []
        for i, name in enumerate(orders[model_name]):
            link = model.find(f"link[@name='{name}']")
            require(link is not None, "Missing physical link " + model_name + "/" + name)
            for part in link.findall("collision"):
                local = part.find("pose")
                require(local is None or local.get("relative_to", name) == name, "Unregistered collision reference frame")
                x, y, z, roll, pitch, yaw = map(float,part.findtext("pose", "0 0 0 0 0 0").split())
                sr, cr, sp, cp, sy, cy = (fn(angle) for angle in (roll,pitch,yaw) for fn in (math.sin,math.cos))
                points = []
                for u,v,w in shape_points(part.find("geometry")):
                    a, b = cr*v-sr*w, sr*v+cr*w
                    c, d = cp*u+sp*b, -sp*u+cp*b
                    points.append([round(x+cy*c-sy*a,6), round(y+sy*c+cy*a,6), round(z+d,6)])
                shapes.append({"link":i, "name":part.get("name"), "points":points})
        require(shapes, "No source collision geometry for " + model_name)
        bodies[id_] = shapes
    return bodies


def build(preview=None):
    optical_dir = preview or STUDIO
    trial, audit, cameras = read(TRIAL/"trial.json"), read(TRIAL/"report.json"), read(optical_dir/"camera.json")
    plan, native = read(TRIAL/"plan.json"), read(TRIAL/"native-session/native.json")
    journal = (TRIAL/"poses.json.gz").read_bytes()
    motion = json.loads(gzip.decompress(journal))
    frames, orders = motion["frames"], motion["link_order"]
    run = trial["run_id"]
    require(run == audit["run_id"] == motion["run_id"] == cameras["run_id"] == native["run_id"]
            and audit["status"] == "PASS" and native["status"] == "passed"
            and native["guest_identity"]["system"] == "QNX" and native["forklift_authority"] == "speed and steering"
            and native["mast_authority"] == "host finite servo" and native["scout_authority"] == "host finite balance and arm servos",
            "Mixed floor identity, physical audit or controller authority mismatch")
    for file, sha in trial["files"].items():
        require(digest((TRIAL/file).read_bytes()) == sha, "Changed physical artifact " + file)
    require(set(orders) >= set(ACTORS.values()) and len(frames) > 1, "Missing four-body recording")
    require(cameras["mode"] == "RECORDED REPLAY" and cameras["source"] == TRIAL.relative_to(ROOT).as_posix(),
            "Photographs use a different source or timeline")
    for file, sha in cameras["source_sha256"].items():
        require(digest((TRIAL/file).read_bytes()) == sha, "Stale optical source " + file)
    require(cameras["source_sha256"]["poses.json.gz"] == digest(journal), "Unbound recorded pose journal")
    ticks = {frame["tick"]: i for i,frame in enumerate(frames)}
    require(len(ticks) == len(frames) and all(a["time_s"] < b["time_s"] for a,b in zip(frames,frames[1:])),
            "Invalid clock ordering in source frames")
    layout = read(LAYOUT)
    require(digest(LAYOUT.read_bytes()) == plan["layout_sha256"], "Packing apron was redrawn after the trial")
    shapes = projectable_shapes(ElementTree.parse(TRIAL/"world.sdf"), orders)
    with (TRIAL/"trace.csv").open(newline="",encoding="utf8") as trace:
        controls = []
        for frame, row in zip(frames,csv.DictReader(trace),strict=True):
            require(int(row["tick"]) == frame["tick"] and abs(float(row["time_s"]) - frame["time_s"]) < 1e-7,
                    "Controls and poses have different timestamps")
            controls.append([float(row[k]) for k in ("nominal_mps","approved_mps","forklift_speed_mps","carrier_drive_nm","scout_per_wheel_nm")]
                            + [row["drive_reason"],int(row["drive_source_tick"])])
    views, images = {}, {}
    for key in ("floor", "fork", "fork-before"):
        shot = cameras["views"][key]
        index = ticks[shot["tick"]]
        frame = frames[index]
        require(abs(frame["time_s"] - shot["time_s"]) < 1e-8, "Camera has a different physical time")
        pose_bytes = json.dumps(frame["poses"],separators=(",",":"),allow_nan=False).encode()
        require(shot["pose_sha256"] == digest(pose_bytes), "Different physical assembly in photograph")
        require(set(shot["actors"]) == set(ACTORS), "Mixed floor photograph missing a registered actor")
        for name, model in ACTORS.items():
            base = frame["poses"][model][0]
            require(math.dist(base[:3],shot["actors"][name]["base_xyz_m"]) < 1e-6, "Different actor pose for "+name)
        raw = (optical_dir/shot["file"]).read_bytes()
        require(shot["file"] == key+".jpg" and digest(raw) == shot["sha256"]
                and jpeg_size(raw) == (shot["width"],shot["height"])
                and (preview or (shot["width"],shot["height"]) == (3840,2160)), "Wrong registered photograph")
        views[key] = {k:shot[k] for k in ("tick","time_s","file","sha256","width","height")} | {"index":index}
        images[key] = encode(raw)
    require(views["fork"]["sha256"] != views["fork-before"]["sha256"] and
            views["fork"]["index"] == views["fork-before"]["index"] and
            cameras["views"]["fork"]["camera"] == cameras["views"]["fork-before"]["camera"],
            "Mast comparison requires an identical camera and physical time")
    files = {name:digest((TRIAL/name).read_bytes()) for name in ("world.sdf","plan.json","trial.json","trace.csv","report.json","poses.json.gz","native-session/native.json")}
    data = dict(run=run, source=TRIAL.relative_to(ROOT).as_posix(), hashes=files, camera_sha256=digest((optical_dir/"camera.json").read_bytes()),
                ids=ACTORS, views=views, shapes=shapes, layout=layout, controls=controls,
                fork_authority="QNX "+native["guest_identity"]["release"]+" approves forklift speed and steering. A finite host servo raises the mast.")
    template = (ROOT/"operator_ui/static/mixed_floor.html").read_text(encoding="utf-8")
    slots = {"/* display-font */":display_font(), "__STATION_DATA__":json.dumps(data,separators=(",",":"),allow_nan=False).replace("<","\\u003c"),
             "__STATION_POSES__":encode(journal), "__FLOOR_IMAGE__":images["floor"], "__FORK_IMAGE__":images["fork"],
             "__PRIOR_IMAGE__":images["fork-before"]}
    for marker, value in slots.items():
        require(template.count(marker) == 1, "Missing or repeated slot "+marker)
        template = template.replace(marker,value)
    return template.encode("utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path,default=OUTPUT)
    parser.add_argument("--check",action="store_true")
    parser.add_argument("--preview-capture",type=Path,help="Inspect lower-resolution photographs of the verified trajectory")
    args = parser.parse_args()
    require(not args.preview_capture or args.out.resolve() != OUTPUT, "Specify a separate preview --out")
    page = build(args.preview_capture)
    if args.check:
        require(args.out.read_bytes() == page, "Mixed floor page needs rebuilding")
    else:
        args.out.parent.mkdir(parents=True,exist_ok=True)
        args.out.write_bytes(page)
    print(args.out.name, len(page), "bytes", digest(page))
