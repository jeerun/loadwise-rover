"""A display-only, sample-for-sample transform stream for the paired pickup study."""
import gzip
from hashlib import sha256
import json
from pathlib import Path
import struct
import xml.etree.ElementTree as ET

from operator_ui.export_freight_loading import require, unpack_page
from operator_ui.export_twin_mobile_pick import ARCHIVE, OPTICS
from scripts.judge_fleet_orders import register_extension, registered_extension

MEMBER = Path(__file__).with_name("static") / "shared_pages" / "Pickup-poses.bin"
STUDY = "submission/Twin-Mobile-Pick.html"
SCENE = "submission/pickup-scene.js"
POSES = "submission/pickup-poses.bin"
SCALE = 4000  # nearest 0.25 mm for XYZ, nearest 0.00025 for XYZW before normalization


def box_spec(raw):
    """The truck dressing is visual. Source physical contact surfaces from this trial's SDF."""
    world = ET.fromstring(raw).find("world")
    result = {}
    for kind in ("forklift", "pallet"):
        pairs = []
        for bay in ("a", "b"):
            shapes = {}
            model = world.find(f"model[@name='{kind}_{bay}']")
            for link in model.findall("link"):
                for collision in link.findall("collision"):
                    key = collision.attrib["name"]
                    size = collision.findtext("geometry/box/size")
                    if size:
                        pose = list(map(float, collision.findtext("pose").split()))
                        require(pose[3:] == [0, 0, 0], "Rotated pickup shape needs a matching orientation")
                        shapes[key] = [link.attrib["name"], pose[:3], list(map(float, size.split()))]
                    else:
                        radius = float(collision.findtext("geometry/sphere/radius"))
                        require(key == "tire" and radius == shapes.get(key, radius), "Unmatched wheel")
                        shapes[key] = radius
            pairs.append(shapes)
        require(pairs[0] == pairs[1], "Mismatched trucks or pallets")
        result.update(pairs[0])
    return result


def planes(frames, links):
    """Encode XYZ + XYZW for each link. Deltas wrap modulo 65536, absolute values must fit int16."""
    result = bytearray()
    pack = struct.Struct(f"<{len(frames)}H").pack
    for model, names in links.items():
        for index in range(len(names)):
            poses = [f["poses"][model][index] for f in frames]
            require(all(len(pose) == 7 and abs(sum(q*q for q in pose[3:]) - 1) < 1e-5 for pose in poses),
                    "Invalid link transform")
            for values in zip(*poses):
                units = [round(SCALE * x) for x in values]
                require(min(units) >= -32768 and max(units) <= 32767, "Unrepresentable pickup motion")
                result.extend(pack(*(v - prev & 0xffff for v, prev in zip(units, [0] + units))))
    return result


def packet(application):
    records = json.loads(unpack_page(application)[1])
    runs, streams = [], []
    for key, folder in (("aligned", "native"), ("offset", "native-offset")):
        case = records["cases"][key]
        source = ARCHIVE / folder
        camera = json.loads((OPTICS / folder / "camera.json").read_bytes())
        raw = (source / "poses.json.gz").read_bytes()
        sdf = (source / "world.sdf").read_bytes()
        require(sha256(raw).hexdigest() == case["poses"] == camera["source_files"]["poses.json.gz"] and
                sha256(sdf).hexdigest() == case["world"] == camera["source_files"]["world.sdf"],
                "Scene and motion must belong to the recorded study")
        data = json.loads(gzip.decompress(raw))
        frames, links = data["frames"], data["link_order"]
        require(data["run_id"] == case["run_id"] == camera["run_id"] and
                data["frame"] == "world xyz m, quaternion xyzw" and
                frames[case["shutter"]]["seq"] == camera["seq"], "Wrong trial or shutter")
        for seq, (frame, row) in enumerate(zip(frames, case["rows"], strict=True), 1):
            require(seq == frame["seq"] == row["seq"] and frame["time_s"] == row["t"],
                    "Unmatched pickup sample")
            require(all(len(frame["poses"][name]) == len(names) for name, names in links.items()),
                    "Missing pickup link")
        layout = dict(links=list(links.items()), shapes=box_spec(sdf), lens=camera["lens"],
                      count=len(frames), period=records["period"])
        if runs:
            require(layout == common and case["run_id"] != runs[0]["id"], "Incompatible pair")
        else:
            common = layout
        runs.append(dict(key=key, id=case["run_id"], sha256=case["poses"]))
        streams.append(planes(frames, links))
    header = dict(version=1, scale=SCALE, runs=runs, lanes=records["lanes"], **common)
    return json.dumps(header, separators=(",", ":"), allow_nan=False).encode() + b"\n" + b"".join(streams)


def register(files, scene, refresh=False):
    encode = register_extension if refresh else registered_extension
    data = encode(packet(files[STUDY]), path=MEMBER)
    files[POSES] = data
    files[SCENE] = scene
    return sha256(data).hexdigest()
