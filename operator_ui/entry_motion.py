"""Register the factory opening against the original RTX shutters and QNX exchange."""
import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path
import re
import struct
import subprocess
import tempfile

from isaac_bridge.check_industrial import box_data, jpeg_size
from runtime.check_ground_freight import verify as audit_freight
from scripts.judge_ground_media import DIRECTORY, STUDY, registered


ROOT = Path(__file__).resolve().parents[1]
PUBLIC_DIR = "results/endurance-review/factory-square/entry-motion/"
OUTPUT = ROOT / PUBLIC_DIR
MASTER = DIRECTORY + "passage.mp4"
FIRST, COUNT, FPS = 380, 98, 25
WIDTH, HEIGHT = 1152, 648
CRF = "30.5"
BUDGET = 280 * 1024


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read(relative):
    return (ROOT / relative).read_bytes()


def sha(data):
    return hashlib.sha256(data).hexdigest()


def motion_data(*, preview=False):
    camera_sha, guide_sha, _ = registered(read("submission/Ground-Freight.html"), read)
    camera = json.loads(read(DIRECTORY + "camera.json"))
    guide = json.loads(read(DIRECTORY + "guide/frames.json"))
    audit = audit_freight(ROOT / STUDY)
    native = json.loads(read(STUDY + "native.json"))
    require(camera_sha == guide["camera_sha256"] and guide_sha and
            audit == json.loads(read(STUDY + "audit.json")), "Freight audit or guided shutter identities differ")
    journal = [json.loads(line) for line in gzip.decompress(read(STUDY + "wire.jsonl.gz")).splitlines()]
    occupied = {packet["tick"]: packet for packet in journal if packet["case"] == camera["case"]}
    movie = camera["movie"]
    first = FIRST if preview else 0
    source = movie["frames"][FIRST:FIRST + COUNT] if preview else movie["frames"]
    frames = []
    for index, frame in enumerate(source, start=first):
        packet = occupied[frame["tick"]]
        require(frame["time_s"] == index / FPS and int(packet["reply"].split()[3]) == frame["seq"],
                "Frame time or native command sequence differs")
        frames.append([frame["seq"], frame["reason"], frame["v_m_s"], frame["command_m_s"],
                       packet["request"], packet["reply"]])
    guest = native["guest_identity"]
    return {
        "schema": "loadwise-entry-motion/1", "run_id": camera["run_id"], "case": camera["case"],
        "site_sha256": camera["site_sha256"], "wire_sha256": camera["wire_sha256"],
        "elf_sha256": native["guest_elf_sha256"], "guest": " ".join(guest[k] for k in ("system", "release", "processor")),
        "payload_kg": audit["load_kg"], "fps": FPS, "first_frame": first, "poster_frame": FIRST, "frames": frames,
        "events": {key: view["frame_index"] for key, view in guide["views"].items()},
        "movie": PUBLIC_DIR + "opening.mp4" if preview else MASTER,
        "poster": PUBLIC_DIR + "opening.jpg", "full_movie": MASTER,
    }


def media_clock(movie):
    """Check the single H.264 video track, dimensions and all 98 consecutive presentation timestamps."""
    track = box_data(box_data(movie, b"moov"), b"trak")
    media = box_data(track, b"mdia")
    require(box_data(media, b"hdlr")[8:12] == b"vide", "Opening must contain one video track")
    table = box_data(box_data(media, b"minf"), b"stbl")
    require(box_data(table, b"stsd")[12:16] == b"avc1" and
            struct.unpack(">II", box_data(track, b"tkhd")[-8:]) == (WIDTH << 16, HEIGHT << 16),
            "Opening codec or dimensions differ")
    mdhd = box_data(media, b"mdhd")
    scale, duration = struct.unpack(">II", mdhd[12:20])
    timing = box_data(table, b"stts")
    require(len(timing) == 16 and mdhd[0] == 0 and scale > 0, "Opening has a variable sample clock")
    entries, samples, delta = struct.unpack(">III", timing[4:])
    require(entries == 1 and samples == int.from_bytes(box_data(table, b"stsz")[8:12], "big") == COUNT and
            scale == delta * FPS and duration == COUNT * delta, "Opening is missing frames or changed speed")
    # x264 reorders B pictures. Their composition times must still form the original uniform shutter clock.
    ctts = box_data(table, b"ctts")
    offsets = []
    require(ctts[0] == 0 and len(ctts) == 8 + 8 * int.from_bytes(ctts[4:8], "big"),
            "Invalid opening composition-time table")
    for count, offset in struct.iter_unpack(">II", ctts[8:]):
        require(0 < count <= COUNT - len(offsets), "Invalid opening frame count")
        offsets.extend([offset] * count)
    times = sorted(i * delta + offset for i, offset in enumerate(offsets))
    require(len(times) == COUNT and times == [times[0] + i * delta for i in range(COUNT)],
            "Opening contains repeated or missing presentation shutters")
    return {"codec": "H.264", "width": WIDTH, "height": HEIGHT, "fps": FPS, "frames": COUNT}


def file_record(raw):
    return {"bytes": len(raw), "sha256": sha(raw)}


def source_identity():
    camera_bytes = read(DIRECTORY + "camera.json")
    camera = json.loads(camera_bytes)
    movie = camera["movie"]
    require(movie["fps"] == FPS and movie["sha256"] == sha(read(MASTER)), "Ground-trial master has changed")
    return {"run_id": camera["run_id"], "source_movie": MASTER, "source_movie_sha256": movie["sha256"],
            "camera_sha256": sha(camera_bytes), "first_frame": FIRST, "frame_count": COUNT, "poster_frame": FIRST}


def registered_assets(folder=OUTPUT):
    record = json.loads((folder / "receipt.json").read_bytes())
    require(record["schema"] == "loadwise-opening-encode/1" and record["source"] == source_identity(),
            "Opening is registered for different shutters or recording")
    clip = (folder / "opening.mp4").read_bytes()
    poster = (folder / "opening.jpg").read_bytes()
    require(media_clock(clip) == record["container"] and list(jpeg_size(poster)) == [WIDTH, HEIGHT],
            "Incorrect registered video or poster format")
    assets = {"opening.mp4": clip, "opening.jpg": poster}
    require(record["files"] == {name: file_record(raw) for name, raw in assets.items()} and
            sum(map(len, assets.values())) <= BUDGET, "Opening assets exceed budget or differ from the receipt")
    require(record["quality"]["frames_compared"] == COUNT and 0.90 <= record["quality"]["ssim_all"] <= 1 and
            record["quality"]["comparison"] == "decoded preview against the same scaled original shutters",
            "Incomplete source-to-preview quality check")
    return {PUBLIC_DIR + name: raw for name, raw in assets.items()}


def encode(ffmpeg, folder):
    if folder.exists():
        raise FileExistsError(f"Choose a fresh directory for the derived media: {folder}")
    folder.parent.mkdir(parents=True, exist_ok=True)
    source = source_identity()
    filter_chain = (f"trim=start_frame={FIRST}:end_frame={FIRST + COUNT},setpts=PTS-STARTPTS,"
                    f"scale={WIDTH}:{HEIGHT}:flags=lanczos")
    base = [str(ffmpeg), "-nostdin", "-hide_banner"]
    with tempfile.TemporaryDirectory(dir=folder.parent, prefix="encode-freight-") as temporary:
        ready = Path(temporary) / "ready"
        ready.mkdir()
        clip = ready / "opening.mp4"
        poster = ready / "opening.jpg"
        subprocess.run([*base, "-v", "error", "-i", str(ROOT / MASTER), "-map", "0:v:0", "-an",
                        "-map_metadata", "-1", "-vf", filter_chain, "-c:v", "libx264", "-preset", "slow",
                        "-crf", CRF, "-threads", "2", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(clip)], check=True)
        subprocess.run([*base, "-v", "error", "-i", str(clip), "-frames:v", "1", "-q:v", "7", str(poster)], check=True)
        # A separate full decode aligns every preview frame to its original shutter.
        comparison = f"[0:v]{filter_chain}[reference];[reference][1:v]ssim=stats_file=ssim.txt"
        result = subprocess.run([*base, "-nostats", "-xerror", "-i", str(ROOT / MASTER), "-i", str(clip),
                                 "-filter_complex", comparison, "-an", "-f", "null", os.devnull],
                                cwd=temporary, check=True, capture_output=True, text=True)
        match = re.search(r"\bAll:([0-9.]+)", result.stderr)
        rows = (Path(temporary) / "ssim.txt").read_text().splitlines()
        require(match and len(rows) == COUNT, "FFmpeg did not compare every source shutter")
        quality = {"frames_compared": len(rows), "ssim_all": float(match[1]),
                   "comparison": "decoded preview against the same scaled original shutters"}
        record = {"schema": "loadwise-opening-encode/1", "source": source, "container": media_clock(clip.read_bytes()),
                  "encoder": {"version": subprocess.check_output([str(ffmpeg), "-version"], text=True).splitlines()[0],
                              "sha256": sha(Path(ffmpeg).read_bytes()), "filter": filter_chain,
                              "preset": "slow", "crf": float(CRF), "jpeg_q": 7},
                  "quality": quality, "files": {p.name: file_record(p.read_bytes()) for p in (clip, poster)}}
        (ready / "receipt.json").write_text(json.dumps(record, indent=2, allow_nan=False) + "\n", encoding="utf-8", newline="\n")
        registered_assets(ready)
        # A directory moved out of Windows' private TemporaryDirectory retains its
        # private ACL. Create the published files beside the intended destination.
        publish = folder.parent / (folder.name + "-" + Path(temporary).name)
        publish.mkdir()
        names = ("opening.mp4", "opening.jpg", "receipt.json")
        try:
            for name in names:
                (publish / name).write_bytes((ready / name).read_bytes())
            registered_assets(publish)
            publish.rename(folder)
        finally:
            if publish.is_dir():
                for name in names:
                    (publish / name).unlink(missing_ok=True)
                publish.rmdir()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--encode", type=Path, metavar="FFMPEG", help="build the preview into a fresh output folder")
    group.add_argument("--check", action="store_true", help="verify the registered frames and media without FFmpeg")
    parser.add_argument("--out", type=Path, default=OUTPUT)
    options = parser.parse_args()
    if options.encode:
        encode(options.encode.resolve(), options.out.resolve())
    assets = registered_assets(options.out)
    print(f"PASS {len(motion_data()['frames'])} freight shutters, {COUNT} opening frames, "
          f"{sum(map(len, assets.values())):,} bytes of opening media")
