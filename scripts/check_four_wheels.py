"""Check the phone loop's two trial clocks, four lenses, force packets and every video frame."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess

from scripts.check_reach_tire import digest, file_sha, ledger, lens, need, read, review_motion


ROOT = lens.FOLDER
FILE = "LoadWise-Four-Wheels.mp4"
STILLS = {267: 33, 275: 33, 281: 45, 289: 72, 312: 51}
MOMENTS = (
    (267, "Can it tip?"),
    (275, "Brakes requested"),
    (281, "Right side rises"),
    (285, "The truck rocks back"),
    (289, "Peak gap of 2.306 mm"),
    (291, "Below 2 mm again"),
    (312, "Both stopped upright"),
)


def clock(edit, tape=None, roll=None):
    tape = review_motion() if tape is None else tape
    roll = read(ROOT/"exposures.json") if roll is None else roll
    ledger(tape, roll)
    need(edit["schema"] == "lw-four-wheels/1" and edit["name"] == FILE and edit["rate"] == 30
         and edit["motion"] == file_sha(ROOT/"motion.json.gz") and edit["exposures"] == file_sha(ROOT/"exposures.json")
         and edit["clock"] == file_sha(ROOT/"wheel.cjs") and digest(edit["video"])
         and edit["headline"] == file_sha(lens.ROOT/"operator_ui/vendor/barlow-condensed/BarlowCondensed-SemiBold.ttf"),
         "Unmatched film inputs")
    tracks = [tape["jobs"][key]["frames"] for key in lens.KEYS]
    need([s["seq"] for s in tracks[0] if s["gap_mm"] > 2] == [289, 290] and
         all([s["seq"] for s in tr if s["stop"]] == list(range(275, 313)) for tr in tracks),
         "Wrong marked event")
    for i, (n, row) in enumerate(zip(lens.RANGE, edit["list"], strict=True)):
        frames = [tr[i] for tr in tracks]
        cue = next(title for first, title in reversed(MOMENTS) if first <= n)
        need(row["title"] == cue and row["subtitle"], "Missing or mistimed editorial cue")
        need(row["seq"] == n and row["length"] == STILLS.get(n, 6) and len({f["time"] for f in frames}) == 1
             and row["time"] == frames[0]["time"] and row["run"] == [f["run"] for f in frames]
             and row["sensors"] == [f["forces"] for f in frames] and row["gaps"] == [f["gap_mm"] for f in frames]
             and row["strokes"] == [f["stroke"] for f in frames] and digest(row["rgba"])
             and row["photos"] == [g["photos"][i]["image"] for g in roll["groups"]], "Unmatched shutter")
        pairs = {k: frames[0]["links"]["wheel_"+k][2]-.080 for k in tape["axis"]}
        if 281 <= n < 285:
            need(min(pairs["fr"], pairs["rr"]) > 0, "Unexpected right motion")
        if n in (289, 290):
            need(sum(v > 0 for v in pairs.values()) == 3 and pairs["fr"] < 0, "Unexpected peak")
    need(edit["frames"] == sum(q["length"] for q in edit["list"]) == 480 and
         len({q["rgba"] for q in edit["list"]}) == 46, "Repeated or missing shutter")


def decode(folder, edit):
    from PIL import Image
    import numpy as np
    ff = os.environ.get("LW_FF") or shutil.which("ffmpeg")
    need(ff, "Set LW_FF to the path of FFmpeg")
    probe = Path(ff).with_name("ffprobe.exe" if os.name == "nt" else "ffprobe")
    path = folder/FILE
    need(file_sha(path) == edit["video"], "Changed video")
    data = json.loads(subprocess.check_output([probe, "-v", "error", "-show_streams", "-show_frames",
                                              "-of", "json", path]))
    stream, = data["streams"]
    need(stream["width"] == 1080 and stream["height"] == 1920 and stream["codec_name"] == "h264"
         and stream["pix_fmt"] == "yuv420p" and stream.get("color_range") == "tv"
         and all(stream.get(key) == "bt709" for key in ("color_space", "color_transfer", "color_primaries"))
         and float(stream["duration"]) == 16 and len(data["frames"]) == 480
         and all(abs(float(f["pts_time"])-n/30) < 1e-6 for n, f in enumerate(data["frames"])),
         "Wrong stream or presentation timestamps")
    process = subprocess.Popen([ff, "-nostdin", "-xerror", "-v", "error", "-i", path,
                                "-vf", "scale=270:480:flags=area,format=rgb24", "-f", "rawvideo", "-"],
                               stdout=subprocess.PIPE)
    worst = 0.
    try:
        for row in edit["list"]:
            with Image.open(folder/(str(row["seq"])+".png")) as image:
                need(sha256(image.convert("RGBA").tobytes()).hexdigest() == row["rgba"], "Changed source plate")
                ref = np.asarray(image.convert("RGB").resize((270, 480), Image.Resampling.BOX), dtype=np.int16)
            for _ in range(row["length"]):
                b = np.frombuffer(process.stdout.read(ref.size), dtype=np.uint8).reshape(ref.shape)
                dev = abs(b-ref)
                # Whole image, both tire regions and both vehicle regions.
                worst = max(worst, float(dev.mean()), *(float(dev[y:y+99, x:x+w].mean())
                            for x, w in ((14, 74), (92, 164)) for y in (108, 238)))
        need(not process.stdout.read(1) and process.wait() == 0 and worst < 5, "Incomplete or damaged encode")
    finally:
        if process.poll() is None:
            process.kill()
            process.wait()
        process.stdout.close()
    return dict(schema="lw-wheel-decode/1", sha256=edit["video"], bytes=path.stat().st_size,
                frames=480, seconds=16, max_mean_code_error=round(worst, 5))


def verify(edit, report):
    clock(edit)
    need(report["schema"] == "lw-wheel-decode/1" and report["sha256"] == edit["video"]
         and (report["frames"], report["seconds"]) == (480, 16) and report["bytes"] > 0
         and 0 <= report["max_mean_code_error"] < 5, "Wrong video receipt")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--plates", type=Path, help="Check the 46 original composites against all decoded frames")
    cli.add_argument("--video", type=Path, help="Check a copy of the MP4")
    args = cli.parse_args()
    if args.plates:
        note = read(args.plates/"edit.json")
        clock(note)
        proof = decode(args.plates, note)
        with (args.plates/"decoded.json").open("x", encoding="utf8", newline="\n") as f:
            json.dump(proof, f, indent=2)
            f.write("\n")
    else:
        note, proof = read(ROOT/"edit.json"), read(ROOT/"decoded.json")
    verify(note, proof)
    if args.video:
        need(args.video.stat().st_size == proof["bytes"] and file_sha(args.video) == proof["sha256"], "Other MP4")
    print("PASS 16 s, 480 frames and 184 camera inputs", proof)
