"""Independently check the factory replay photos and frames against native journals."""
import argparse
import bisect
import csv
import gzip
import hashlib
import json
from pathlib import Path
import struct
import subprocess


ROOT = Path(__file__).resolve().parents[1]


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def jpeg_dimensions(path):
    with path.open("rb") as stream:
        assert stream.read(2) == b"\xff\xd8"
        while stream.read(1) == b"\xff":
            marker = stream.read(1)
            length = struct.unpack(">H", stream.read(2))[0]
            if marker in (b"\xc0", b"\xc1", b"\xc2"):
                bits, height, width = struct.unpack(">BHH", stream.read(5))
                assert bits == 8
                return (width, height)
            stream.seek(length-2, 1)
    raise ValueError(f"Invalid JPEG {path.name}")


def check(folder, ffmpeg=None):
    if not __debug__:
        raise RuntimeError("Run the evidence check with Python assertions enabled.")
    meta = json.loads((folder / "media.json").read_bytes())
    assert meta["schema"] == "loadwise-endurance-optical/1"
    assert meta["mode"] == "RECORDED REPLAY" and meta["physics_timeline"] == "paused"
    assert meta["vehicle_id"] == "endurance-v2" and meta["dimensions"] == [1920, 1080]
    model = ROOT / "sim/endurance-v2.json"
    canonical = json.dumps(json.loads(model.read_bytes()), sort_keys=True, separators=(",",":"), allow_nan=False)
    assert meta["model_sha256"] == hashlib.sha256(canonical.encode("utf8")).hexdigest()
    for name, recorded in meta["sources_sha256_lf"].items():
        assert hashlib.sha256((ROOT/name).read_bytes().replace(b"\r\n", b"\n")).hexdigest() == recorded, name
    sources = {}
    for entry in meta["inputs"].values():
        src = ROOT / entry["folder"]
        native = json.loads((src/"native.json").read_bytes())
        assert entry["native_sha256"] == digest(src/"native.json")
        assert native["status"] == "passed" and native["protocol"] == "LW3"
        assert native["guest_identity"]["system"] == "QNX" and native["guest_identity"]["release"] == "8.0.0"
        assert native["model_sha256"] == meta["model_sha256"] and native["run_id"] == entry["run_id"]
        for filename, key in (("world.sdf", "world_sha256"), ("mission.json", "mission_sha256"),
                              ("trace.csv", "trace_sha256"), ("poses.json.gz", "poses_sha256"),
                              ("packets.csv.gz", "wire_sha256")):
            assert digest(src/filename) == entry["files_sha256"][filename] == native[key], filename
        mission = json.loads((src/"mission.json").read_bytes())
        journal = json.loads(gzip.decompress((src/"poses.json.gz").read_bytes()))
        with (src/"trace.csv").open(encoding="utf8", newline="") as stream:
            rows = list(csv.DictReader(stream))
        assert len(journal["link_order"]) == 9 and journal["run_id"] == mission["run_id"] == native["run_id"]
        assert mission["completed"] == entry["completed"]
        sources[entry["profile"], entry["policy"]] = (mission, journal["frames"], rows,
                                                        [float(row["time_s"]) for row in rows])
    def join(src, witness):
        mission, frames, rows, times = src
        t = witness["sim_time_s"]; step = witness["physical_step"]
        assert frames[step]["step"] == step and frames[step]["time_s"] == t
        row = rows[bisect.bisect_right(times, t+1e-8)-1]
        assert len(frames[step]["poses"]) == 9
        assert int(row["command_seq"]) == witness["command_seq"] and row["reason"] == witness["reason"]
        assert float(row["target_mps"]) == witness["approved_mps"]
    assert set(meta["photos"]) == {"hero","side","overhead","low-hero","low-side","low-overhead","rollover"}
    for key, shot in meta["photos"].items():
        path = folder / shot["file"]
        assert digest(path) == shot["sha256"] and jpeg_dimensions(path) == (1920,1080)
        assert shot["render_mode"] == "PathTracing" and shot["samples_setting"] == 128
        src = sources[shot["profile"], shot["policy"]]
        join(src, shot)
        if key == "rollover":
            assert src[0]["terminal"]["rollover"] and src[0]["terminal"]["time_s"] == shot["sim_time_s"]
        else:
            assert shot["reason"] == "TURN" and shot["command_seq"] > 0
    witness = meta["hero"]; photo = meta["photos"]["hero"]
    assert photo["sha256"] == witness["sha256"] and photo["sim_time_s"] == witness["time_s"]
    assert witness["run_id"] == sources["raised_offset","adaptive"][0]["run_id"]
    assert set(meta["movies"]) == {"low","high","nominal_crossing","adaptive_crossing"}
    sequences = {}
    for key, shot in meta["movies"].items():
        path = folder / shot["file"]; seq = shot["sequence"]
        assert digest(path) == shot["sha256"]
        assert shot["render_mode"] == "RealTimePathTracing" and shot["aa"] == "DLAA native"
        src = sources[shot["profile"], shot["policy"]]
        assert shot["source"] == src[0]["run_id"]
        for witness in seq:
            join(src, witness)
        sequences[key] = [round(s["sim_time_s"]*1000) for s in seq]
        assert all(b-a == 40 for a,b in zip(sequences[key], sequences[key][1:]))
        ff = shot["ffprobe"]
        if ffmpeg:
            ff = json.loads(subprocess.check_output([str(ffmpeg.with_name("ffprobe"+ffmpeg.suffix)),"-v","error",
                "-count_frames","-select_streams","v:0","-show_entries","stream=width,height,nb_read_frames,r_frame_rate,duration",
                "-of","json",str(path)]))["streams"][0]
            subprocess.run([str(ffmpeg),"-v","error","-xerror","-i",str(path),"-f","null","-"],check=True)
        assert (ff["width"], ff["height"], ff["r_frame_rate"], int(ff["nb_read_frames"])) == (1920,1080,"25/1",len(seq))
    assert sequences["low"] == sequences["high"]
    assert sequences["nominal_crossing"] == sequences["adaptive_crossing"] == list(range(960,2921,40))
    assert all(meta["movies"][key]["view"] == "crossing" for key in ("nominal_crossing","adaptive_crossing"))
    return dict(status="PASS",inputs=len(sources),photos=len(meta["photos"]),movies=len(sequences),
                frame_joins=sum(map(len,sequences.values())),codec_full_decode=bool(ffmpeg))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folder", type=Path, default=ROOT/"results/endurance-review")
    parser.add_argument("--ffmpeg", type=Path)
    args = parser.parse_args()
    print(json.dumps(check(args.folder,args.ffmpeg),indent=2))
