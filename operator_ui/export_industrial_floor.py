"""Export the measured cable and service-deck route as a self-contained operator review."""
import argparse
import base64
import gzip
import hashlib
import json
import math
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from gazebo_bridge.industrial_floor_course import load_rows, review
from isaac_bridge.check_industrial import jpeg_size
from operator_ui.export_endurance import STATIC, factory_hdr_loader
from operator_ui.export_scout_grip import require

FLOOR = ROOT / "results/industrial-floor-course"
PICKUP = ROOT / "results/scout-industrial-grip"
OUTPUT = ROOT / "submission/Floor-Course.html"


def read(path):
    return json.loads(path.read_bytes())


def packed(raw):
    return base64.b64encode(raw).decode("ascii")


def compact(obj):
    return json.dumps(obj, separators=(",", ":"), allow_nan=False)


def camera_record(receipt_name, filename, report, poses, geometry):
    camera = read(FLOOR / receipt_name)
    data = (FLOOR / filename).read_bytes()
    actual = hashlib.sha256(data).hexdigest()
    require(camera["run_id"] == report["run_id"] and camera["world_sha256"] == geometry["world_sha256"]
            and camera["sha256"] == actual, "Wrong floor camera source or JPEG")
    index = camera["seq"] - 1
    require(0 <= index < len(poses) and poses[index]["seq"] == camera["seq"]
            and abs(poses[index]["time_s"] - camera["time_s"]) < 1e-8, "Floor camera and sample disagree")
    size = jpeg_size(data)
    require(size == (camera["width"], camera["height"]), "Incorrect floor photograph dimensions")
    return dict(frame=index, sha256=actual, width=size[0], height=size[1]), packed(data)


def build():
    record = read(FLOOR / "review.json")
    require(record == json.loads(compact(review(FLOOR))), "Floor review differs from solver evidence")
    source = FLOOR / "1ms"
    poses = load_rows(source / "frames.ndjson.gz")
    geometry = read(source / "geometry.json")
    frames = record["frames"]
    require(len(poses) == len(frames) and all(math.isclose(p["time_s"], f["t"], abs_tol=1e-9) and p["session_id"] == record["run_id"]
            for p, f in zip(poses, frames, strict=True)), "Wrong course pose stream")
    photo, wide_data = camera_record("camera.json", "crossing.jpg", record, poses, geometry)
    cable_photo, detail_data = camera_record("cable-camera.json", "cable-detail.jpg", record, poses, geometry)
    contact = frames[cable_photo["frame"]]
    require(all(any(tag.startswith("cover") for tag in contact[side]) for side in ("left", "right")),
            "Cable close-up must show actual bilateral cover contact")
    plan = read(FLOOR / "plan.json")
    points = record["profile_xz_m"]
    patches = {k:[points[i] for i in v] for k,v in plan["patches"].items()}
    cover = patches["cover_top"]
    cable = dict(start_m=patches["cover_up"][0][0], end_m=patches["cover_down"][1][0],
                 center_m=(cover[0][0]+cover[1][0])/2, rise_m=cover[0][1])
    ramp = dict(start_m=patches["ramp_up"][0][0], top_start_m=patches["crown"][0][0],
                top_end_m=patches["crown"][1][0], end_m=patches["ramp_down"][1][0], rise_m=patches["crown"][0][1])
    require(geometry["world_sha256"] == hashlib.sha256((source/"world.sdf").read_bytes()).hexdigest(),
            "Floor renderer geometry does not match the solved world")
    names = poses[0]["links"]
    require(all(p["links"] == names for p in poses), "Link ordering changed")
    art = json.loads(gzip.decompress((PICKUP/"mechanism.json.gz").read_bytes()))
    pickup_geom = read(PICKUP/"native/motion/geometry.json")
    require(art["source_geometry_sha256"] == hashlib.sha256((PICKUP/"native/motion/geometry.json").read_bytes()).hexdigest()
            and art["source_world_sha256"] == pickup_geom["world_sha256"], "Unregistered industrial optical asset")
    robot = ET.parse(source/"world.sdf").find("world/model[@name='balance_scout']")
    robot_names = {link.get("name") for link in robot.findall("link")}
    take_links = {v["name"]:v for v in pickup_geom["links"]}
    course_links = {v["name"]:v for v in geometry["links"]}
    require(all(k in names and take_links[k] == course_links[k] for k in robot_names), "Changed visible Scout body in floor trial")
    art["instances"] = [part for part in art["instances"] if part["link"] in robot_names]
    inspect = dict(names=names, geometry=geometry, poses=[p["poses"] for p in poses])
    waypoints = []
    for name,match in [("Cable cover","cover_top"),("Up ramp","ramp_up"),("Deck","crown"),("Down ramp","ramp_down")]:
        index = next((i for i,f in enumerate(frames) if all(match in f[s] for s in ("left","right"))),None)
        if index is not None:
            waypoints.append(dict(name=name,frame=index))
    waypoints.append(dict(name="Final position",frame=len(frames)-1))
    summary = record["summary"]
    note = (f"Both fixed-step trials passed the registered crossing criteria. " if record["passed"]
            else "One or more registered crossing or repeat criteria failed. ")
    note += (f"The 1 ms trial ended at {summary['final_x_m']:.3f} m. Peak absolute pitch was "
             f"{summary['peak_pitch_deg']:.2f}°. Contact lists include positive solver contacts since the previous pose.")
    from runtime.check_scout_qnx import parse_command
    native_dir=FLOOR/"native"
    proof=read(native_dir/"native.json")
    native_review=read(native_dir/"review.json")
    require(proof["status"]=="completed" and proof["run_id"]==native_review["run_id"] and
            native_review["native_receipt_sha256"]==hashlib.sha256((native_dir/"native.json").read_bytes()).hexdigest(),
            "Wrong native crossing")
    for name,expected in proof["artifact_sha256"].items():
        require(hashlib.sha256((native_dir/name).read_bytes()).hexdigest()==expected,"Changed native crossing "+name)
    controls=load_rows(native_dir/"motion/control.ndjson.gz")
    exchange=load_rows(native_dir/"exchange.jsonl.gz")
    samples=[]
    for c,p in zip(controls,exchange,strict=True):
        command=parse_command(p["reply"])
        torque=command["wheel_torque_nm"]
        require(c["tick"]==p["tick"]==command["tick"] and torque==c["efforts"]["left_drive"]==c["efforts"]["right_drive"],
                "Native torque and applied efforts differ")
        samples.append([c["time_s"],c["tick"],torque,c["axle_x_m"],c["pitch_deg"],p["host_roundtrip_ns"]/1e6])
    record["native_course"]=dict(run_id=proof["run_id"], model=proof["model"], source=native_dir.relative_to(ROOT).as_posix(),
                                 guest=proof["guest_identity"],sha256=proof["downloaded_guest_elf_sha256"],
                                 samples=samples,ipc=proof["guest_ipc"],gates=native_review["gates"])
    record.update(photo=photo, cable_photo=cable_photo, features=dict(cable=cable,ramp=ramp), waypoints=waypoints,
                  verification=note, archive=source.relative_to(ROOT).as_posix())
    vendor = ROOT/"operator_ui/vendor/three-r160"
    render_scripts = ["factory_shop_light.js", "factory_gripper_mechanism.js","industrial_floor_orbit.js","industrial_floor.js"]
    substitutions = {
        "/* STYLE */":(STATIC/"industrial_floor.css").read_text("utf8"),
        "/* APP */":"\n".join([factory_hdr_loader()]+[(STATIC/f).read_text("utf8") for f in render_scripts]),
        "<!-- RECORD -->":compact(record).replace("<","\\u003c"),
        "<!-- PHOTO -->":"data:image/jpeg;base64,"+wide_data,
        "<!-- DETAIL -->":detail_data,
        "<!-- THREE -->":packed(gzip.compress((vendor/"three.min.js").read_bytes(),mtime=0)),
        "<!-- LINKS -->":packed(gzip.compress(compact(inspect).encode(),mtime=0)),
        "<!-- MECHANISM -->":packed(gzip.compress(compact(art).encode(),mtime=0)),
        "<!-- HDR -->":packed((ROOT/"assets/factory-optics/machine_shop_01_1k.hdr").read_bytes()),
    }
    html = (STATIC/"industrial_floor.html").read_text("utf8")
    for tag,val in substitutions.items():
        require(html.count(tag)==1, "Unexpected floor template field "+tag)
        html = html.replace(tag,val)
    return html.replace("</head>","<!-- Three.js MIT license\n"+(vendor/"LICENSE").read_text("utf8")+"-->\n</head>").encode()


def comparable(data):
    import re
    def normalized(match):
        raw = gzip.decompress(base64.b64decode(match[2],validate=True))
        return match[1] + hashlib.sha256(raw).hexdigest().encode()
    return re.sub(rb'(<script type="application/octet-stream" id="(?:threeSource|mesh|links)">)([A-Za-z0-9+/=]+)', normalized, data)


if __name__ == "__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out",type=Path,default=OUTPUT)
    cli.add_argument("--check",action="store_true")
    args=cli.parse_args()
    data=build()
    if args.check:
        require(comparable(data)==comparable(args.out.read_bytes()),"Regenerate the offline service crossing")
    else:
        args.out.write_bytes(data)
    print(f"{args.out.name} | recorded cable and ramp | {len(data):,} bytes")
