"""Stage the original UHD Scout photographs and verify their physical source frames."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path

from isaac_bridge.check_industrial import ROOT, check, jpeg_size, read_json


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify_subject(subject, portrait, atlas, gallery):
    name = "scout-" + subject + ".jpg"
    check(portrait["file"] == name and portrait["render_mode"] == "PathTracing",
          f"Unexpected portrait for {subject}")
    keys = ("inputs", "directory", "run", "frame", "time_sim_s")
    check(all(portrait[k] == atlas[k] for k in keys)
          and portrait["source_frame_sha256"] == atlas["evaluated_frame_sha256"],
          f"The warehouse frame and product photograph differ for {subject}")
    image = gallery / name
    check(sha(image) == portrait["sha256"] and jpeg_size(image.read_bytes()) == (3840, 2160),
          f"Invalid UHD photograph for {subject}")
    check(portrait["tiles_per_axis"] == 2 and portrait["guard_pixels"] == 32
          and 0 <= portrait["reference_rgb_mae"] <= 12,
          f"Optical tile assembly check failed for {subject}")
    folder = ROOT / "results" / portrait["directory"]
    native_path = folder.parent / "native.json"
    native = read_json(native_path)
    check(native["status"] == "completed" and native["session_id"] == portrait["run"]
          and native["guest_identity"]["system"] == "QNX", f"Unmatched QNX receipt for {subject}")
    for name, digest in portrait["inputs"].items():
        check(sha(folder / name) == digest == native["artifact_sha256"]["motion/" + name],
              f"Changed recorded physics source for {subject}: {name}")
    with gzip.open(folder / "frames.ndjson.gz", "rt", encoding="utf8") as stream:
        frame = next((sample for line in stream if (sample := json.loads(line))["time_s"] == portrait["time_sim_s"]),
                     None)
    check(frame is not None and frame["session_id"] == native["session_id"], "Missing physical sample")
    anchor = atlas["physical"]["anchor"]
    pose = frame["poses"][frame["links"].index(anchor)]
    check(pose == atlas["physical"]["anchor_pose_m_xyzw"], "Recorded body pose differs from the evaluated frame")
    return {
        "file": image.name, "sha256": portrait["sha256"], "resolution": [3840, 2160],
        "run_id": native["session_id"], "simulation_time_s": frame["time_s"], "phase": frame["phase"],
        "frame_index": portrait["frame"], "source_seq": frame["seq"], "anchor_pose_m_xyzw": pose,
        "source_dir": folder.relative_to(ROOT).as_posix(), "source_files": portrait["inputs"],
        "evaluated_frame_sha256": portrait["source_frame_sha256"], "native_receipt_sha256": sha(native_path),
        "guest_identity": native["guest_identity"], "camera": portrait["geometry"],
        "reference_rgb_mae": portrait["reference_rgb_mae"], "guard_pixels": portrait["guard_pixels"],
        "tiles_per_axis": portrait["tiles_per_axis"],
    }


def stage(out):
    gallery = ROOT / "results/product-studio"
    portraits_path = gallery / "portraits.json"
    atlas_path = ROOT / "results/vehicle-atlas/atlas.json"
    portraits = read_json(portraits_path)
    shots = read_json(atlas_path)["shots"]
    check(portraits["mode"] == "RECORDED REPLAY" and portraits["resolution"] == [3840, 2160]
          and portraits["requested_samples"] == 128, "Unexpected capture settings")
    images = []
    for subject, frame in (("grip", 26), ("recovery", 23)):
        portrait = next(p for p in portraits["photos"] if p["index"] == frame)
        images.append(verify_subject(subject, portrait, shots[frame], gallery))
    receipt = {
        "schema": "loadwise-scout-uhd-review/1", "mode": portraits["mode"],
        "renderer": portraits["renderer"], "gpu": portraits["gpu"], "samples_requested": 128,
        "renderer_sha256_at_capture": portraits["renderer_sha256"],
        "portrait_manifest_sha256": sha(portraits_path), "atlas_manifest_sha256": sha(atlas_path),
        "images": images,
    }
    out.mkdir(parents=True, exist_ok=True)
    artifacts = {p["file"]: (gallery / p["file"]).read_bytes() for p in images}
    artifacts["receipt.json"] = (json.dumps(receipt, indent=2, allow_nan=False) + "\n").encode("utf8")
    for name, data in artifacts.items():
        path = out / name
        if path.exists() and path.read_bytes() != data:
            raise FileExistsError(f"Existing master differs: {path}. Choose a new output directory.")
    for name, data in artifacts.items():
        path = out / name
        if not path.exists():
            with path.open("xb") as stream:
                stream.write(data)
    return receipt


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT / "build/master-4k/scout")
    options = parser.parse_args()
    for image in stage(options.out)["images"]:
        print(f"{image['file']}  {image['run_id']}  {image['simulation_time_s']:.2f} s  {image['sha256']}")
