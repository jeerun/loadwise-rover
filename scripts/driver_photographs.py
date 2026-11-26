"""Prepare full-frame photographs and lightweight previews for the public driving feature."""
import argparse
import hashlib
import json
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


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", type=Path, default=ROOT / "build/driver-gallery/playable")
    parser.add_argument("--isaac", type=Path, default=ROOT / "build/driver-gallery/isaac")
    parser.add_argument("--exterior", default="operator-side", choices=["front-quarter", "operator-side"])
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    photos = verified() if args.check else make(args.browser, args.isaac, args.exterior)
    print(f"{len(photos)} registered full-frame photographs and previews, {sum(map(len, photos.values())):,} bytes")
