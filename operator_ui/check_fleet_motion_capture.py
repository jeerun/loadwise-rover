"""Assemble or check the matched browser captures. No QNX target is contacted."""
import argparse
import hashlib
import json
import math
import re
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT = ROOT / "results/endurance-review/factory-square/usability/warehouse-motion"
PAGE = ROOT / "submission/Fleet-Orders.html"
JOURNAL = ROOT / "results/endurance-v2/square-dispatch/report.json"
BASE_COMMIT = "c73560424eb6ffac8741696f3d1055766d0bf16b"
BASE_HASH = "a52cb89d3cf0c69eef93efb34da5b8dd48315f49dd225bc3fb05880e6b91adb9"
METRICS = {"front_parked", "front_moving_while_recording", "map_lifting_and_departing_while_recording"}
MEDIA = {"packing-parked-before.jpg", "packing-parked-after.jpg", "packing-front-before.jpg",
         "packing-front-after.jpg", "packing-moving.jpg", "packing-motion.mp4"}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def require(condition, message):
    if not condition:
        raise ValueError(message)


def summarize(run):
    return {key: run[key] for key in ("html_sha256", "browser", "gpu", "browser_viewport", "front_resolution", "metrics",
                                      "optics", "errors")}


def pose(frame):
    facts = frame["facts"]
    return {key: facts[key] for key in ("station", "state", "xy", "heading_rad", "kind", "carrying", "rendered",
                                         "camera", "rotation", "orthographic", "projection", "front")}


def verify(target):
    evidence = read(target / "receipt.json")
    require(evidence["schema"] == "loadwise-warehouse-motion/1", "Unknown evidence format")
    before, after = (evidence[key] for key in ("before", "after"))
    require(before["html_sha256"] == BASE_HASH and evidence["source_commits"]["before"] == BASE_COMMIT,
            "Wrong prior operator release")
    require(bool(re.fullmatch("[a-f0-9]{40}", evidence["source_commits"]["after"])), "Invalid final revision")
    require(after["html_sha256"] == digest(PAGE), "Current operator HTML differs from the recorded page")
    require(before["html_sha256"] != after["html_sha256"], "Two distinct builds are required")
    require(evidence["presentation"]["html_sha256"] == after["html_sha256"], "Film and measurement builds differ")
    require(before["browser_viewport"] == after["browser_viewport"] and before["gpu"] == after["gpu"]
            and before["browser"] == after["browser"], "Mismatched capture environment")
    require(before["front_resolution"]["display"] == after["front_resolution"]["display"], "Camera view sizes differ")
    for sample in [before, after]:
        require(set(sample["metrics"]) == METRICS, "Missing required renderer interval")
        require(sample["errors"] == {"javascript": [], "console": [], "webgl": []}, "Browser reported graphics or JS errors")
        require(len(sample["front_resolution"]["buffer"]) == 2 and all(x > 0 for x in sample["front_resolution"]["buffer"]),
                "Missing front camera image")
        require(math.isclose(sample["optics"]["horizontal_fov_deg"], 100, abs_tol=0.001), "Unexpected forklift lens")
        for name, metric in sample["metrics"].items():
            require(all(math.isfinite(x) and x > 0 for x in metric.values()) and metric["wall_s"] >= 2.8
                    and metric["raf_count"] > 5, "Invalid measurement window or sample")
            if name.startswith("front_"):
                rate = (metric["front_frames"] - 1) / metric["front_interval_s"]
                require(metric["front_frames"] > 5 and math.isclose(rate, metric["front_observed_fps"]),
                        "Invalid delivered front-camera measurements")
            else:
                require(metric["map_paint_count"] > 5 and metric["map_p95_gap_ms"] >= metric["map_median_gap_ms"] > 0,
                        "Invalid observed map paints")
    require(set(evidence["files"]) == MEDIA, "Missing recorded asset")
    require(set(evidence["comparison"]) == {"packing-parked", "packing-front"}, "Missing comparison view")
    require(after["optics"]["roof_in_front_draw"] is True and after["optics"]["roof_after_return"] is False,
            "Camera roof did not switch with the actual viewpoint")
    require(set(after["optics"]["tire_shades"]) == {"forklift", "forklift-2", "carrier", "carrier-2", "scout"},
            "Missing a fleet contact shade")
    for filename, sha in evidence["files"].items():
        require(Path(filename).name == filename and digest(target / filename) == sha, "Changed capture " + filename)
    for name, pair in evidence["comparison"].items():
        require(set(pair) == {"before", "after"}, "Incomplete view pair")
        require(pair["before"] == pair["after"], "Comparison pictures use different coordinates or optics")
        require(pair["before"]["pose"]["state"] == "Ready", "Comparison must start at the original parked pose")
        require(evidence["files"][name + "-before.jpg"] != evidence["files"][name + "-after.jpg"], "Unchanged picture")
        require(pair["before"]["pose"]["xy"] == [49.5, 16.12] and pair["before"]["pose"]["heading_rad"] == 0,
                "Different parked forklift position")
    require(evidence["comparison"]["packing-front"]["after"]["pose"]["front"] is not None,
            "Missing front-camera eye and aim")
    journal = read(JOURNAL)
    route = next(row for row in journal["cases"] if row["seq"] == 99)
    require(route["decision"] == "ADMIT" and route["origin_station"] == "packing" and route["destination"] == "shipping",
            "The archived route differs")
    samples = evidence["presentation"]["job_samples"]
    require(all(p["authority"] == "RECORDED_QNX" and p["seq"] == 99 and p["run"] == journal["run_id"]
                and p["rate"] == 1 and not p["paused"] for p in samples), "Dispatch or time source differs")
    require(any(p["state"] == "Lifting" and p["handling_progress"] is not None and 0 < p["handling_progress"] < 1
                and p["mass_kg"] == 33 for p in samples), "No observed pickup of the 33 kg pallet")
    require(any(p["state"] == "Moving" and p["cargo_visible"] for p in samples), "No observed laden travel")
    onboard = [p for p in samples if p["camera_vehicle"] == "forklift"]
    displacement = math.dist(onboard[0]["xy"], onboard[-1]["xy"])
    require(displacement > 2 and math.isclose(displacement, evidence["presentation"]["observed_front_displacement_m"]),
            "Insufficient observed displacement in the onboard view")
    movie = evidence["presentation"]["movie"]
    require(evidence["files"]["packing-motion.mp4"] == movie["sha256"] and movie["bytes"] == (target / "packing-motion.mp4").stat().st_size,
            "Movie bytes differ")
    require(movie["fps"] == 60 and 12 <= movie["duration_s"] <= 20 and math.isclose(movie["frames"] / movie["fps"], movie["duration_s"]),
            "Movie timeline differs")
    require(0 < movie["distinct_compositor_frames_used"] <= min(movie["frames"], movie["captured_compositor_frames"]),
            "Missing compositor frame count")


def assemble(args):
    before, after, film = (read(path / "measurements.json") for path in (args.before, args.after, args.film))
    evidence = {"schema": "loadwise-warehouse-motion/1", "before": summarize(before), "after": summarize(after),
                "source_commits": {"before": args.old_commit, "after": args.new_commit},
                "comparison": {}, "files": {}, "presentation": {key: film[key] for key in
                    ("html_sha256", "movie", "job_samples", "observed_front_displacement_m", "scope")}}
    args.out.mkdir(parents=True, exist_ok=True)

    def copy(folder, name, dest, expected):
        require(digest(folder / name) == expected, "Capture changed after acquisition: " + name)
        shutil.copyfile(folder / name, args.out / dest)
        evidence["files"][dest] = expected

    for view in ["packing-parked", "packing-front"]:
        pair = {}
        for label, run, folder in [("before", before, args.before), ("after", after, args.after)]:
            frame = run["frames"][view]
            copy(folder, frame["file"], view + "-" + label + ".jpg", frame["sha256"])
            pair[label] = {"clip": frame["clip"], "pose": pose(frame)}
        evidence["comparison"][view] = pair
    moving = film["frames"]["moving-pallet"]
    copy(args.film, moving["file"], "packing-moving.jpg", moving["sha256"])
    copy(args.film, film["movie"]["file"], "packing-motion.mp4", film["movie"]["sha256"])
    (args.out / "receipt.json").write_text(json.dumps(evidence, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--before", type=Path)
    parser.add_argument("--after", type=Path)
    parser.add_argument("--film", type=Path)
    parser.add_argument("--old-commit")
    parser.add_argument("--new-commit")
    parser.add_argument("--out", type=Path, default=DEFAULT)
    options = parser.parse_args()
    if not options.check:
        if not all((options.before, options.after, options.film, options.old_commit, options.new_commit)):
            parser.error("Assembly requires both paired captures, the film capture and both source revisions")
        assemble(options)
    verify(options.out)
    print("PASS matched warehouse camera geometry, recorded route, measured browser cadence and media identities")
