"""Stage the two optional cab films and join their shutters to the original pickup trial."""
import csv
import gzip
import hashlib
import json
import math
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
MEDIA = "results/endurance-review/twin-mobile-pick/rtx-front"
NATIVE = ROOT / "results/endurance-v2/twin-mobile-pick/native"


def require(condition, message):
    if not condition:
        raise ValueError("Twin front replay: " + message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def register(files):
    static = ROOT / "operator_ui/static"
    assets = {}
    for ext, name in (("html", "Twin-Front-Replay.html"), ("css", "twin-front.css"), ("js", "twin-front.js")):
        assets["submission/" + name] = (static / ("twin_front_replay." + ext)).read_text(encoding="utf-8").encode()
    source = ROOT / MEDIA
    receipt = json.loads((source / "camera.json").read_bytes())
    trial = json.loads((NATIVE / "trial.json").read_bytes())
    require(receipt["schema"] == "loadwise-twin-rtx-front/1" and receipt["run_id"] == trial["run_id"]
            and trial["case"] == "aligned" and trial["mode"] == "QNX", "wrong acquisition")
    require(receipt["fps"] == 25 and receipt["width"] == 1920 and receipt["height"] == 1080
            and len(receipt["frames"]) == receipt["frame_count"] == 367, "unexpected film extent")
    views = {}
    for lane in ("a", "b"):
        view = receipt["views"][lane]
        views[lane] = {}
        for key, ext, hash_key in (("file", "mp4", "sha256"), ("poster", "jpg", "poster_sha256")):
            require(view[key] == f"front-{lane}.{ext}", "unregistered camera file")
            path = MEDIA + "/" + view[key]
            raw = (ROOT / path).read_bytes()
            require(digest(raw) == view[hash_key], "changed " + path)
            assets[path] = raw
            views[lane][key] = "../" + path
    for name in ("poses.json.gz", "trace.csv", "wire.json.gz", "native.json", "trial.json", "world.sdf", "../report.json"):
        require(digest((NATIVE / name).read_bytes()) == receipt["sources"][name], "source mismatch for " + name)
    trace = list(csv.DictReader((NATIVE / "trace.csv").read_text(encoding="utf-8").splitlines()))
    journal = json.loads(gzip.decompress((NATIVE / "wire.json.gz").read_bytes()))
    frames = []
    for index, shutter in enumerate(receipt["frames"]):
        seq = 1 + 4 * index
        row, packet = trace[seq - 1], journal[seq - 1]
        require(seq == int(row["seq"]) == packet["seq"] == shutter["seq"]
                and math.isclose(shutter["time_s"], float(row["time_s"]), abs_tol=1e-8)
                and packet["command"] == shutter["native_reply"], "unmatched shutter " + str(seq))
        frame = dict(seq=seq, time_s=shutter["time_s"], native_reply=packet["command"])
        for lane in ("a", "b"):
            cab = shutter[lane]
            recording = {key:float(row[lane + "_" + column]) for key, column in (
                ("measured_mps", "forward_mps"), ("drive_n", "drive_n"), ("mast_n", "mast_n"),
                ("bottom_m", "bottom_m"), ("yaw_rad", "yaw_rad"))}
            require(all(math.isclose(value, cab[key], rel_tol=1e-6, abs_tol=1e-7) for key, value in recording.items()),
                    "readings differ at " + str(seq))
            xy = [float(row[lane + suffix]) for suffix in ("_x_m", "_y_m")]
            require(math.dist(xy, cab["xy_m"]) < 1e-6 and row[lane + "_phase"] == cab["phase"],
                    "position or phase differs at " + str(seq))
            frame[lane] = dict(**recording, xy_m=xy, phase=cab["phase"],
                               pallet_xy_m=[float(row[lane + suffix]) for suffix in ("_pallet_x_m", "_pallet_y_m")])
        frames.append(frame)
    timeline = dict(run_id=receipt["run_id"], fps=receipt["fps"], views=views, frames=frames)
    assets["submission/twin-front.json"] = json.dumps(timeline, allow_nan=False, separators=(",", ":")).encode()
    size = sum(map(len, assets.values()))
    require(size < 24 * 1024 * 1024, "the two on-demand films and desk together exceed 24 MiB")
    files.update(assets)
    return size
