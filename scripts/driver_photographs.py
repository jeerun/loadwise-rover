"""Prepare full-frame photographs and lightweight previews for the public driving feature."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from scripts.check_review_master import tools_for
from scripts.judge_photo_renditions import dimensions


ROOT = Path(__file__).resolve().parents[1]
DIRECTORY = "results/endurance-review/factory-square/driver-gallery"
OUT = ROOT / DIRECTORY
SIZES = {"exterior": 1440, "front": 960, "rear": 960}
OPTICS = ROOT / "results/endurance-review/factory-square/isaac/camera.json"
ROUTES = ROOT / "results/endurance-v2/square-dispatch/report.json"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def prepare(browser, isaac, exterior, dest):
    ff = tools_for(None)[0]
    web = json.loads((browser / "gallery.json").read_bytes())
    rtx = json.loads((isaac / "capture.json").read_bytes())
    web_shots = {s["id"]: s for s in web["shots"]}
    hero = rtx["images"][exterior]
    record = {"schema": "loadwise-driver-photographs/1",
              "native_capture": rtx, "browser": web["source"], "photos": {}}
    for name, width in SIZES.items():
        shot = hero if name == "exterior" else web_shots["gate-onboard" + ("-rear" if name == "rear" else "")]
        source = (isaac if name == "exterior" else browser) / shot["file"]
        require(sha(source) == shot["sha256"], f"Unregistered shutter {name}")
        full, preview = dest / (name + ".jpg"), dest / (name + "-preview.jpg")
        def encode(dst, scale, quality):
            subprocess.run([ff, "-loglevel", "error", "-y", "-i", str(source), "-map_metadata", "-1",
                            "-frames:v", "1", "-vf", scale, "-pix_fmt", "yuvj444p",
                            "-q:v", str(quality), "-threads", "1", str(dst)], check=True)
        if name == "exterior":
            shutil.copyfile(source, full)
        else:
            encode(full, "setsar=1", 2)
        encode(preview, f"scale={width}:-2:flags=lanczos", 3)
        record["photos"][name] = {"capture": shot, "full_sha256": sha(full), "preview_sha256": sha(preview)}
    second = "front-quarter" if exterior == "operator-side" else "operator-side"
    record["originals"] = {}
    for name, view in (("reverse-angle", second), ("sensor-rtx", "onboard-front")):
        capture = rtx["images"][view]
        file = isaac / capture["file"]
        require(sha(file) == capture["sha256"], f"Unregistered shutter {view}")
        shutil.copyfile(file, dest / (name + ".jpg"))
        record["originals"][name] = capture
    (dest / "photographs.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8", newline="\n")


def make(browser, isaac, exterior):
    OUT.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=OUT.parent) as tmp:
        staging = Path(tmp)
        prepare(browser, isaac, exterior, staging)
        photos = verified(staging)
        for image in staging.glob("*.jpg"):
            image.replace(OUT / image.name)
        (staging / "photographs.json").replace(OUT / "photographs.json")
    return photos


def verified(folder=OUT):
    record = json.loads((folder / "photographs.json").read_bytes())
    target = json.loads(OPTICS.read_bytes())
    routes = json.loads(ROUTES.read_bytes())
    route = next(row for row in routes["cases"] if row["case"] == "carrier-dispatch-shipping-open")
    require(record["schema"] == "loadwise-driver-photographs/1" and set(record["photos"]) == set(SIZES),
            "Missing driving gallery photographs")
    native = record["native_capture"]
    require(native["source"] == target["views"]["carrier"]["source"]
            and native["source_photo_registration_sha256"] == sha(OPTICS)
            and native["scene_sha256"] == target["scene_sha256"], "Wrong recorded exterior source")
    require(record["browser"]["app_sha256"] == sha(ROOT / "submission/Fleet-Orders.html")
            and record["browser"]["route_report_sha256"] == sha(ROUTES),
            "Driving stills must come from the current operator build")
    files = {}
    for name, width in SIZES.items():
        row = record["photos"][name]
        for suffix, expected_size, field in (("", [3840, 2160], "full_sha256"),
                                             ("-preview", [width, width * 9 // 16], "preview_sha256")):
            file = folder / (name + suffix + ".jpg")
            require(dimensions(file) == expected_size and sha(file) == row[field], f"Changed image {file.name}")
            files[DIRECTORY + "/" + file.name] = file.read_bytes()
        source = row["capture"]
        if name == "exterior":
            require(source in native["images"].values() and source["sha256"] == row["full_sha256"],
                    "Exterior differs from its native render")
        else:
            pose = source["pose"]
            require(source["lens"] == "onboard-" + name and source["dimensions"] == [3840, 2160]
                    and pose["routeRun"] == routes["run_id"] and pose["route"] == route["case"]
                    and int(pose["routeSeq"]) == route["seq"] and pose["routeAuthority"] == "RECORDED_QNX"
                    and source["camera_state"]["link"] == "base", "Browser image or route differs")
    require(set(record["originals"]) == {"reverse-angle", "sensor-rtx"}, "Missing native camera originals")
    for name, capture in record["originals"].items():
        file = folder / (name + ".jpg")
        require(capture in native["images"].values() and sha(file) == capture["sha256"]
                and dimensions(file) == [3840, 2160], f"Changed original {name}")
        files[DIRECTORY + "/" + file.name] = file.read_bytes()
    return files


def verified_clip(folder=OUT):
    """Bind the moving browser preview to both lenses, surveyed assets and docking bays."""
    trip = json.loads((folder / "drive.json").read_bytes())
    app = "submission/Fleet-Orders.html"
    registry = ROOT / "results/endurance-review/factory-square/onboard-optics/optics.json"
    movie = trip["movie"]
    file = folder / "onboard-drive.mp4"
    require(trip["schema"] == "loadwise-onboard-round-trip/1" and trip["source"] == app
            and trip["app_sha256"] == sha(ROOT / app) and trip["optics_sha256"] == sha(registry),
            "Driving film belongs to a different application or camera survey")
    require(movie["file"] == file.name and movie["sha256"] == sha(file) and movie["codec"] == "h264"
            and (trip["width"], trip["height"]) == (1280, 720) and trip["composited_frames"] > 15
            and movie["duration_s"] > 0 and abs(movie["duration_s"] - trip["elapsed_s"]) < .35,
            "Driving film differs from its browser shutters")
    names = {v["id"] for v in json.loads(registry.read_bytes())["views"]}
    door = json.loads((ROOT / "sim/shipping_f.json").read_bytes())["door"]
    start, end = door["start_x_m"], door["exit_x_m"]
    for lens, a, b in (("front", start, end), ("rear", end, start)):
        row = trip["cameras"][lens]
        samples = row["observed_states"]
        covered = [s for s in samples if s["optics"]["active"] and s["optics"]["ground"]]
        stations = {n for s in covered for n in s["optics"]["stations"].split(",")}
        require(math.isclose(row["start_x_m"], a, abs_tol=.1) and math.isclose(row["end_x_m"], b, abs_tol=.1)
                and len(samples) == row["moving_samples"] >= 5 and abs(row["start_x_m"] - row["end_x_m"]) > 5
                and all(s["camera"] == "onboard-" + lens and s["speed"] * (b - a) > 0
                        and not s["optics"]["errors"] for s in samples)
                and len(covered) == row["samples_with_optics"] >= .9 * len(samples)
                and stations == set(row["stations"]) and len(stations) >= 2 and stations <= names,
                f"Missing dock-to-dock optical coverage in the {lens} feed")
        require(sampled_drive_traversal(row), f"Moving {lens} samples do not traverse the recorded aisle")
    return {DIRECTORY + "/" + file.name: file.read_bytes()}


def sampled_drive_traversal(leg):
    """Check one-way displacement in the measured positions of this straight-aisle film."""
    start, end = leg["start_x_m"], leg["end_x_m"]
    direction = 1 if end > start else -1
    progress = [(sample["x"] - start) * direction for sample in leg["observed_states"]]
    return (len(progress) >= 2 and progress[-1] - progress[0] > 5
            and all(0 <= distance <= abs(end - start) for distance in progress)
            and all(a <= b for a, b in zip(progress, progress[1:])))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", type=Path, default=ROOT / "build/driver-gallery/playable")
    parser.add_argument("--isaac", type=Path, default=ROOT / "build/driver-gallery/isaac")
    parser.add_argument("--exterior", default="operator-side", choices=["front-quarter", "operator-side"])
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    photos = verified() if args.check else make(args.browser, args.isaac, args.exterior)
    print(f"{len(photos)} registered full-frame photographs and previews, {sum(map(len, photos.values())):,} bytes")
    if args.check:
        print(f"Registered round-trip film, {sum(map(len, verified_clip().values())):,} bytes")
