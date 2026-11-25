"""Register the driving camera images and build on-demand textures for local HTML."""
import argparse
import base64
import hashlib
import json
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.judge_photo_renditions import dimensions

DIRECTORY = "results/endurance-review/factory-square/drive-plates/"
VIEWS = ("start", "gate", "dock")
SUBJECT_COLOR = "../isaac/carrier.jpg"


def registered_assets(directory):
    """Read only the predeclared original files and verify their capture identities."""
    receipt = json.loads((directory / "plates.json").read_bytes())
    if receipt.get("schema") != "loadwise-square-drive-plates/1" or set(receipt["views"]) != set(VIEWS):
        raise ValueError("The three surveyed camera views are required")
    files = {}

    def read(name, registered, expected):
        if registered != name:
            raise ValueError(f"Unexpected file for registered texture {name}")
        raw = (directory / name).read_bytes()
        if hashlib.sha256(raw).hexdigest() != expected:
            raise ValueError(f"Camera texture digest differs: {name}")
        files[name] = raw
        return raw

    def full_hd_png(raw):
        return (raw[:16] == b"\x89PNG\r\n\x1a\n\0\0\0\rIHDR"
                and struct.unpack(">II",raw[16:24]) == (1920,1080))

    for key in VIEWS:
        view = receipt["views"][key]
        color = f"{key}.jpg"
        read(color, view["file"], view["sha256"])
        depth = read(f"{key}-depth.png", view["depth_file"], view["depth_sha256"])
        if ([view["width"], view["height"]] != [1920, 1080]
                or dimensions(directory / color) != [1920, 1080]
                or not full_hd_png(depth)):
            raise ValueError(f"The color and depth frames do not register at full HD: {key}")
    probe = receipt["environment"]
    hdr = read("square-drive.hdr", probe["file"], probe["sha256"])
    if not hdr.startswith((b"#?RADIANCE", b"#?RGBE")):
        raise ValueError("The reflection environment is not a Radiance HDR image")
    if "reference_car" in receipt:
        car = receipt["reference_car"]
        for kind, name in (("depth", "gate-with-car-depth.png"), ("mask", "gate-car-mask.png")):
            if not full_hd_png(read(name,car[kind+"_file"],car[kind+"_sha256"])):
                raise ValueError(f"The reference carrier's {kind} does not register at full HD")
        color_path = directory / SUBJECT_COLOR
        if dimensions(color_path) != [3840,2160]:
            raise ValueError("The carrier projection requires the original UHD photograph")
        read(SUBJECT_COLOR,SUBJECT_COLOR,car["native_rgb_sha256"])
        if not (0 < car["mask_pixel_count"] < 1920*1080 and car["restored_instances"]>0):
            raise ValueError("The registered image has no isolated carrier surface")
    return files


def local_wrappers(directory, check):
    """file:// cannot safely upload an arbitrary second local image as a WebGL texture."""
    files = registered_assets(directory)
    source = {key: {"color": (f"{key}.jpg", "image/jpeg"),
                    "depth": (f"{key}-depth.png", "image/png")} for key in VIEWS}
    source["environment"] = {"hdr": ("square-drive.hdr", "application/octet-stream")}
    if SUBJECT_COLOR in files:
        source["subject"]={"color":(SUBJECT_COLOR,"image/jpeg"),"depth":("gate-with-car-depth.png","image/png"),
                           "mask":("gate-car-mask.png","image/png")}
    for key, channels in source.items():
        uris = {channel: f"data:{mime};base64," + base64.b64encode(files[file]).decode("ascii")
                for channel, (file, mime) in channels.items()}
        assignment = (f"window.squareDrivePlates ||= {{}};\nwindow.squareDrivePlates[{json.dumps(key)}]="
                      + json.dumps(uris, separators=(",", ":")) + ";\n").encode("ascii")
        out = directory / f"{key}-assets.js"
        if check:
            if out.read_bytes() != assignment:
                raise ValueError(f"The local texture copy differs from its measured original: {out.name}")
        else:
            out.write_bytes(assignment)
    return files


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=ROOT / DIRECTORY)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    assets = local_wrappers(args.source, args.check)
    print(f"{len(assets)} registered image inputs; on-demand offline wrappers match the captured sources.")
