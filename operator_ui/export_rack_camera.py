"""Build the offline stock selector from a registered RTX shutter and its visible carton faces."""
import argparse
import hashlib
import json
import math
import re
from pathlib import Path

from isaac_bridge.check_endurance_media import jpeg_dimensions
from isaac_bridge.shipping_stock_picks import verify_picks
from operator_ui.shelf_label_picks import shelf_labels

ROOT = Path(__file__).resolve().parents[1]
REL = "results/endurance-review/factory-square/shipping-stock-optics"
OPTICS = ROOT / REL
PAGE = ROOT / "submission/Shipping-Rack-Camera.html"
TEMPLATE = ROOT / "operator_ui/static/rack_camera.html"


def assets():
    """Public runtime files, relative to the repository/staged site root."""
    return (f"{REL}/rack.jpg",)


def digest(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()


def load(file):
    return json.loads(file.read_text(encoding="utf-8"))


def require(value, message):
    if not value:
        raise ValueError(message)


def coordinates(a, b):
    return len(a) == len(b) and all(math.isfinite(x) and abs(x-y)<.00002 for x, y in zip(a, b))


def payload():
    camera_file, picks_file, photo = OPTICS/"camera.json", OPTICS/"picks.json", OPTICS/"rack.jpg"
    camera, picks = load(camera_file), load(picks_file)
    require(camera["schema"]=="loadwise-shipping-stock-photography/1" and camera["renderer"]=="PathTracing"
            and camera["optical_physics_steps"]==0, "Missing registered static RTX camera")
    require(picks["schema"]=="loadwise-shipping-stock-photo-picks/1" and picks["origin"]=="top-left", "Missing visible carton registration")
    recorded = camera["views"]["rack"]
    require(recorded["file"]=="rack.jpg" and recorded["sha256"]==picks["image_sha256"]==digest(photo), "Photo/pick registration mismatch")
    require(recorded["picks_file"]=="picks.json" and recorded["picks_sha256"]==digest(picks_file),
            "Pick regions differ from the camera receipt")
    depth_file=picks["depth_file"]
    require(Path(depth_file).name==depth_file and digest(OPTICS/depth_file)==picks["depth_sha256"],
            "Depth visibility image differs from the shutter proof")
    width, height = picks["width"], picks["height"]
    require([width,height]==recorded["dimensions"]==[3840,2160] and list(jpeg_dimensions(photo))==[width,height], "Wrong shutter dimensions")
    slots = {s["id"]:s for s in camera["slots"]}
    expected = {f"F-N{r}-L{l}-B{b}" for r in (1,2) for l in (1,2,3) for b in range(1,6)}
    require(set(slots)==expected and len(camera["slots"])==30 and len(picks["items"])==30
            and {s["id"] for s in picks["items"]}==expected, "Missing or duplicate surveyed slot")
    verify_picks(OPTICS,recorded,camera["slots"])
    labels=shelf_labels(recorded,camera["slots"],load(ROOT/"sim/shipping_f.json")["fixtures"],OPTICS/depth_file)
    require("F-N1-L1-B4" in labels, "The fourth orange shelf label has no visible pick pixels")
    spots=[]
    for row in sorted(picks["items"], key=lambda s:s["id"]):
        key = row["id"]
        slot = slots[key]
        require(coordinates(row["center_xyz_m"],slot["center_xyz_m"]) and coordinates(row["size_m"],slot["size_m"]),
                f"Camera/stock physical mismatch for {key}")
        if not row["visible"]:
            require(not row.get("pick_polygon_px"), f"Hidden slot has a hit polygon: {key}")
            continue
        poly = row["pick_polygon_px"]
        require(len(poly)>=3 and all(len(p)==2 and all(math.isfinite(v) for v in p)
                and 0<=p[0]<=width and 0<=p[1]<=height for p in poly), f"Invalid photo footprint: {key}")
        rack, level, bay = re.fullmatch(r"F-(N[12])-L([1-3])-B([1-5])",key).groups()
        z = slot["center_xyz_m"][2]-slot["size_m"][2]/2
        require(abs(z-slot["bottom_m"])<.00002, f"Invalid base elevation: {key}")
        # A positive-weight average of the vertices lies inside a nondegenerate convex face.
        point=[sum(v[k] for v in poly)/len(poly) for k in (0,1)]
        path="M"+" L".join(" ".join(str(v) for v in xy) for xy in poly)+" Z"
        spots.append(dict(id=key,rack=rack,level=int(level),bay=int(bay),bottom_m=slot["bottom_m"],
                          point=point,hit=path,outline=path,polygon=poly,beam_hit=labels.get(key,""),
                          verified_pixels=row["verified_pixels"]))
    require(spots,"No cartons have independently verified visible faces")
    return dict(schema="loadwise-registered-rack-camera/1",camera_sha256=digest(camera_file),picks_sha256=digest(picks_file),
                views=[dict(id="rack",label="North racks",alt="Registered photograph of cartons on the two north Shipping F racks",
                            image="../"+assets()[0],sha256=recorded["sha256"],w=width,h=height,spots=spots)])


def render():
    raw=TEMPLATE.read_text(encoding="utf-8")
    require(raw.count("@@DATA@@")==1,"Missing rack camera data binding")
    data=json.dumps(payload(),separators=(",",":"),allow_nan=False).replace("<","\\u003c")
    return raw.replace("@@DATA@@",data).encode("utf-8")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check",action="store_true")
    parser.add_argument("--out",type=Path,default=PAGE)
    args=parser.parse_args()
    result=render()
    if args.check:
        require(args.out.read_bytes()==result,"Regenerate the registered rack camera")
    else:
        args.out.parent.mkdir(parents=True,exist_ok=True)
        args.out.write_bytes(result)
    print(args.out.name,len(result),"bytes",hashlib.sha256(result).hexdigest())
