"""Verify the product photographs and the recovery clip against their archived poses."""
import argparse
import copy
import gzip
import hashlib
import json
import math
from pathlib import Path

from isaac_bridge.check_industrial import ROOT, check, jpeg_size, read_json


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify(photos, motion, folder):
    records = read_json(ROOT / "results/vehicle-atlas/atlas.json")["shots"]
    check(photos["mode"] == motion["mode"] == "RECORDED REPLAY", "Unexpected operating mode")
    check(photos["resolution"] == [3840, 2160] and photos["requested_samples"] == 128,
          "Portrait settings differ from the release")
    check([p["index"] for p in photos["photos"]] == [8, 23, 26], "Wrong portrait selection")
    for p in photos["photos"]:
        src = records[p["index"]]
        check(all(p[key] == src[key] for key in ("inputs", "directory", "run", "frame", "time_sim_s")),
              "Portrait source differs")
        image = folder / p["file"]
        check(p["render_mode"] == "PathTracing" and digest(image) == p["sha256"] and
              jpeg_size(image.read_bytes()) == (3840, 2160), "Portrait image differs")
        geo = p["geometry"]
        check(len(geo["links"]) >= 3 and math.dist(geo["eye_m"], geo["target_m"]) > 0 and
              geo["field_of_view_deg"] == 26, "Invalid camera geometry")
    base = records[23]
    check(motion["directory"] == base["directory"] and motion["run"] == base["run"] and
          motion["inputs"] == base["inputs"] and motion["render_mode"] == "PathTracing", "Wrong film source")
    source_dir = ROOT / "results" / base["directory"]
    for name, value in base["inputs"].items():
        check(digest(source_dir / name) == value, "Physical input bytes differ")
    check(digest(source_dir.parent / "native.json") == motion["native_receipt_sha256"], "Wrong native session")
    runtime = read_json(source_dir.parent / "native.json")
    check(runtime["session_id"] == base["run"] and runtime["direction"] == "front", "Wrong recovery trial")
    frames = {}
    with gzip.open(source_dir / "frames.ndjson.gz", "rt", encoding="utf8") as stream:
        for line in stream:
            frame = json.loads(line)
            frames[frame["seq"]] = frame
    check(len(motion["frames"]) == 100, "Unexpected number of movie samples")
    for i, sample in enumerate(motion["frames"]):
        frame = frames[sample["source_seq"]]
        poses = json.dumps(frame["poses"], separators=(",", ":")).encode()
        check(sample["frame"] == i and sample["time_sim_s"] == frame["time_s"] and
              abs(frame["time_s"] - 16 - i / 25) < 1e-6 and sample["phase"] == frame["phase"] and
              sample["poses_sha256"] == hashlib.sha256(poses).hexdigest(), "Unmatched physical movie sample")
    media = motion["media"]["streams"][0]
    check((media["codec_name"], media["width"], media["height"], media["r_frame_rate"], int(media["nb_frames"]))
          == ("h264", 1920, 1080, "25/1", 100), "Wrong encoded video format")
    check(float(motion["media"]["format"]["duration"]) == 4. and
          digest(folder / "motion" / motion["file"]) == motion["sha256"], "Video bytes differ")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--negative", action="store_true")
    parser.add_argument("--output", type=Path)
    opts = parser.parse_args()
    folder = ROOT / "results/product-studio"
    photos = read_json(folder / "portraits.json")
    motion = read_json(folder / "motion/motion.json")
    verify(photos, motion, folder)
    rejected = 0
    if opts.negative:
        for target, key, value, message in [
            ("photo", "frame", -1, "Portrait source differs"),
            ("photo", "sha256", "0" * 64, "Portrait image differs"),
            ("movie", "poses_sha256", "0" * 64, "Unmatched physical movie sample"),
        ]:
            image, film = copy.deepcopy(photos), copy.deepcopy(motion)
            entry = image["photos"][1] if target == "photo" else film["frames"][42]
            entry[key] = value
            try:
                verify(image, film, folder)
            except ValueError as exc:
                if str(exc) != message:
                    raise
                rejected += 1
            else:
                raise AssertionError("Accepted altered " + key)
    result = dict(schema="loadwise-product-audit/1", status="PASS", portraits=3,
                  resolution_px=photos["resolution"], recorded_link_pose_samples=100,
                  native_session=motion["run"], frames_per_sim_second=25, duration_s=4,
                  rejected_mutations=rejected)
    data = json.dumps(result, indent=2) + "\n"
    if opts.output:
        opts.output.write_text(data, encoding="utf8", newline="\n")
    print(data, end="")


if __name__ == "__main__":
    main()
