"""Verify the private recorded RTX film against the native packet and pose archives offline."""
import argparse
import json
import sys
from pathlib import Path

from isaac_bridge.command_witness import for_frame
from isaac_bridge.render_motion import CUTS, FPS, ROOT, SIZE, STAGES, frame_name, sha, shot_list, text_hash


def require(ok, error):
    if not ok:
        raise ValueError(error)


def verify(path, stage_receipts=ROOT / "results/replay-cameras"):
    sys.path.insert(0, str(ROOT / "scripts"))
    from package_submission import video_duration

    movie = path / "QNX-Turn.mp4"
    receipt = json.loads((path / "receipt.json").read_bytes())
    require(receipt["mode"] == "RECORDED REPLAY" and receipt["look"] == "finished"
            and receipt["source_physics"] == "Gazebo Sim 8 DART" and receipt["physics_steps"] == 0,
            "Film mode, artwork, or source differs")
    require(receipt["movie_sha256"] == sha(movie), "MP4 digest differs")
    require(receipt["fps"] == FPS and tuple(receipt["resolution"]) == SIZE, "Image format differs")
    for field, source in (("finish", "finish.py"), ("still_renderer", "render_replay.py"),
                          ("motion_renderer", "render_motion.py"), ("command_witness", "command_witness.py")):
        require(receipt[field + "_sha256_lf"] == text_hash(ROOT / "isaac_bridge" / source),
                f"Production source differs: {source}")
    for name, digest in receipt["poster_sha256"].items():
        require(name in ("departure.jpg", "matched-turn.jpg", "docked.jpg") and digest == sha(path / name),
                f"Poster digest differs: {name}")
    require(len(receipt["poster_sha256"]) == 3, "Poster list incomplete")
    for policy, stem in STAGES.items():
        upstream = json.loads((stage_receipts / f"{stem}.json").read_bytes())
        require(receipt["source"][policy] == upstream, f"{policy} stage receipt differs")
        folder = ROOT / "results/robot_motion" / ("raised_offset_" + policy)
        for asset, digest in upstream["source_files"].items():
            require(sha(folder / asset) == digest, f"Recorded {asset} differs")
        require(sha(folder / "native.json") == upstream["native_receipt_sha256"], "Native receipt differs")
    expected_sources = {frame_name(policy, camera, cs) for (policy, camera), times in shot_list().items() for cs in times}
    require(set(receipt["frames"]) == expected_sources, "GPU capture list differs")
    for cs in shot_list()["adaptive", "Turn"]:
        entries = [receipt["frames"][frame_name(policy, "Turn", cs)] for policy in STAGES]
        require(entries[0]["camera_world_matrix"] == entries[1]["camera_world_matrix"]
                and entries[0]["timecode"] == entries[1]["timecode"], "Matched camera or timecode differs")

    index = 0
    for cut, camera, policies, times, speed in CUTS:
        for cs in times:
            frame = receipt["edit"][index]
            require((frame["index"], frame["segment"], frame["camera"], frame["time_sim_s"], frame["playback"])
                    == (index, cut, camera, cs / 100, speed), f"Wrong edit at frame {index}")
            require(frame["inputs"] == {p: frame_name(p, camera, cs) for p in policies}, "Frame inputs differ")
            require(frame["commands"] == {p: for_frame(p, cs / 100) for p in policies},
                    f"Displayed decisions differ from native evidence at frame {index}")
            index += 1
    require(index == len(receipt["edit"]), "Unexpected trailing frames")
    require(video_duration(movie.read_bytes()) == index / FPS, "MP4 duration differs from edit")
    return index, len(expected_sources)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folder", type=Path, default=ROOT / "results/replay-cameras/motion")
    parser.add_argument("--receipts", type=Path, default=ROOT / "results/replay-cameras")
    args = parser.parse_args()
    verified, sources = verify(args.folder, args.receipts)
    print(f"PASS: {verified} encoded frames, {sources} recorded views, {verified/FPS:.2f} seconds")
