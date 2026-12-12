"""Encode the inspected Isaac shutters once. Publishing needs only the standard library."""
import argparse
import hashlib
import json
import math
import struct
from pathlib import Path

from isaac_bridge import capture_traffic_stop as capture
from operator_ui.traffic_stop import records, require, RUN

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "results/endurance-review/factory-square/traffic-stop"
SIZE = (1280, 720)
QUALITY = 81


def digest(data):
    return hashlib.sha256(data).hexdigest()


def verify_camera(camera, trace):
    require(camera["run"] == trace["run"] == RUN and not camera["proof"]
            and camera["optical_physics_steps"] == 0 and camera["dimensions"] == [2560, 1440],
            "Wrong run, test frame or physics integration")
    settings = camera["settings"]
    require(settings["rendermode"] == "PathTracing" and settings["pathtracing/totalSpp"] == 256
            and not settings["post/motionblur/enabled"], "Unexpected optical settings")
    require(camera["application_sha256"] == capture.sha(capture.SITE_PAGE)
            and camera["instances"] == 9663 and camera["triangles"] == 746857, "Unexpected hall")
    require(camera["code"] == {s: capture.sha(ROOT/s, True) for s in capture.SOURCES},
            "The capture pipeline changed. Check the archived revision before regenerating.")
    finishes = camera["finishes"]
    require(set(capture.ASSETS) <= finishes.keys() and all(
        (s in capture.ASSETS or (ROOT/s).resolve().is_relative_to(ROOT/"assets/factory-optics"))
        and capture.sha(ROOT/s) == sha for s, sha in finishes.items()), "Wrong surface assets")
    require(camera["lenses"] == json.loads(json.dumps(capture.LENSES)) and camera["target"] == list(capture.TARGET),
            "Camera calibration changed")
    shots = camera["observations"]
    images = {}
    for shot, sample in zip(shots, trace["samples"], strict=True):
        p = sample["plant"]
        x, y, yaw = p["x"], p["y"], p["yaw"]
        require((shot["t"], shot["seq"], shot["pose"], shot["line"], shot["lens"]) ==
                (p["t"], sample["seq"], [x, y, yaw], p["line"], 1), "Shutter differs from the source observation")
        a, b = math.cos(yaw), math.sin(yaw)
        mat = [[a, b, 0, 0], [-b, a, 0, 0], [0, 0, 1, 0], [x, y, 0, 1]]
        require(all(abs(m-n) < 1e-9 for row, target in zip(shot["usd"], mat, strict=True)
                    for m, n in zip(row, target, strict=True)), "Wrong camera subject transform")
        lo, hi = shot["bounds_uv"]
        require(all(.005 < a < b < .995 for a, b in zip(lo, hi, strict=True)) and 30 < shot["mean"] < 200,
                "Vehicle clipping or misexposure")
        # The same position can share one optical image only if the yaw also matches.
        key = (x, y, yaw)
        source = images.setdefault(key, (f"cv2-1-{p['t']}.png", shot["sha256"]))
        require(source == (shot["file"], shot["sha256"]), "Wrong image reuse")
    require(len(images) == len({h for _, h in images.values()}) == 19, "Frozen or missing shutter")
    return dict(images.values())


def encode(directory, archive=ARCHIVE):
    from PIL import Image, __version__
    import io

    camera = json.loads((directory/"capture.json").read_bytes())
    images = verify_camera(camera, records())
    output = {}
    entries = {}
    for name, sha in images.items():
        raw = (directory/name).read_bytes()
        require(digest(raw) == sha, "Unregistered shutter " + name)
        with Image.open(io.BytesIO(raw)) as source:
            require(list(source.size) == camera["dimensions"], "Wrong source dimensions")
            buf = io.BytesIO()
            source.resize(SIZE, Image.Resampling.LANCZOS).save(buf, format="WebP", quality=QUALITY, method=6)
            web = buf.getvalue()
        with Image.open(io.BytesIO(web)) as decoded:
            require(decoded.size == SIZE and not decoded.is_animated, "Invalid WebP")
        filename = Path(name).with_suffix(".webp").name
        entries[name] = dict(file=filename, bytes=len(web), sha256=digest(web))
        output[filename] = web
    camera["web"] = dict(dimensions=SIZE, quality=QUALITY, pillow=__version__, files=entries)
    output["camera.json"] = (json.dumps(camera, indent=2, allow_nan=False)+"\n").encode()
    archive.mkdir(exist_ok=True, parents=True)
    for name, raw in output.items():
        (archive/name).write_bytes(raw)


def photographs(trace, archive=ARCHIVE):
    raw = (archive/"camera.json").read_bytes()
    camera = json.loads(raw)
    images = verify_camera(camera, trace)
    web = camera["web"]
    require(web["dimensions"] == list(SIZE) and web["quality"] == QUALITY and web["files"].keys() == images.keys(),
            "Missing delivery asset")
    result = {}
    for name, file in web["files"].items():
        require(file["file"] == Path(name).with_suffix(".webp").name, "Wrong image path")
        blob = (archive/file["file"]).read_bytes()
        require(blob[:4] == b"RIFF" and blob[8:16] == b"WEBPVP8 " and blob[23:26] == b"\x9d\x01\x2a"
                and struct.unpack_from("<HH", blob, 26) == SIZE and len(blob) == file["bytes"]
                and digest(blob) == file["sha256"], "Wrong WebP " + name)
        result[name] = blob
    require(len(set(result.values())) == len(images), "Repeated image across different poses")
    for sample, shot in zip(trace["samples"], camera["observations"], strict=True):
        sample["image"] = web["files"][shot["file"]]["file"]
    trace["camera"] = dict(receipt_sha256=digest(raw), scene_sha256=camera["scene_sha256"],
                           eye=camera["lenses"][1][0], target=camera["target"], dimensions=web["dimensions"],
                           web=web["files"])
    return {web["files"][name]["file"]: data for name, data in result.items()}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--encode", type=Path, help="Capture directory from isaac_bridge.capture_traffic_stop")
    parser.add_argument("--archive", type=Path, default=ARCHIVE)
    args = parser.parse_args()
    if args.encode:
        encode(args.encode, args.archive)
    frames = photographs(records(), args.archive)
    print(f"CV2 camera verified. {len(frames)} shutters, {sum(map(len, frames.values())):,} bytes")
