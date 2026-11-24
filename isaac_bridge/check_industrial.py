"""Verify industrial replay photographs against their recorded Gazebo frames and native LW2 packets."""
import argparse
import copy
import csv
import gzip
import hashlib
import json
import math
import re
import shutil
import struct
import tempfile
from functools import lru_cache
from pathlib import Path

from operator_ui.rack_records import read_packets
from operator_ui.target_records import route_proof
from scripts.recorded_source import source_matches

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results"
REPLAYS = RESULTS / "replay-cameras"
GALLERY = REPLAYS / "industrial/gallery.json"
SCRIPTS = {"industrial_gallery.py", "industrial_vehicle.py", "industrial_racks.py", "finish.py", "render_replay.py"}
TEXTURES = {"epoxy-srgb.png", "epoxy-roughness.png", "epoxy-normal.png", "plate.png", "consignment.png"}
# Aisle and detail mounts are expressed in the simulated base frame. Overview is world-fixed.
SHOTS = {
    "aisle": ("low_centered", 1.36, (1.55, -.76, .32), (0, 0, .214), 42.),
    "detail": ("low_centered", 1.36, (.79, -.42, .40), (.185, -.024, .236), 57.),
    "overview": ("raised_offset", 3.80, (9.6, -2.35, 7.25), (2.35, 1.50, .20), 25.0),
}
STAGES = {"low_centered": ("industrial/low.json", "low-film.usdc"),
          "raised_offset": ("dock.json", "dock-film.usdc")}


def check(ok, message):
    if not ok:
        raise ValueError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def read_json(path):
    def unique(pairs):
        obj = dict(pairs)
        check(len(obj) == len(pairs), f"Duplicate JSON field in {path.name}")
        return obj

    def nonfinite(value):
        raise ValueError(f"Nonfinite JSON number in {path.name}: {value}")

    return json.loads(path.read_bytes(), object_pairs_hook=unique, parse_constant=nonfinite)


def jpeg_size(data):
    """Read the baseline three-component frame and its scan from the renderer's JPEG bitstream."""
    check(data.startswith(b"\xff\xd8") and data.endswith(b"\xff\xd9"), "Invalid JPEG boundaries")
    pos, size, tables = 2, None, set()
    while pos < len(data) - 2:
        check(data[pos] == 255, "Invalid JPEG marker")
        while pos < len(data) and data[pos] == 255:
            pos += 1
        check(pos + 3 <= len(data), "Truncated JPEG segment")
        marker = data[pos]
        length = int.from_bytes(data[pos + 1:pos + 3], "big")
        end = pos + 1 + length
        check(length >= 2 and end <= len(data) - 2, "Invalid JPEG segment length")
        payload = data[pos + 3:end]
        if marker == 0xc0:
            check(size is None and len(payload) == 15, "Invalid baseline JPEG frame")
            precision, height, width, channels = struct.unpack(">BHHB", payload[:6])
            check(precision == 8 and channels == 3 and width and height, "Unexpected JPEG frame")
            size = (width, height)
        elif marker in (0xdb, 0xc4):
            tables.add(marker)
        elif marker == 0xda:
            check(size and tables == {0xdb, 0xc4} and len(payload) == 10 and payload[0] == 3,
                  "Missing JPEG frame, tables or component scan")
            scan = data[end:-2]
            check(scan and not re.search(rb"\xff(?!\x00|[\xd0-\xd7])", scan), "Invalid JPEG scan")
            return size
        pos = end
    raise ValueError("Missing JPEG scan")


def cross(a, b):
    return (a[1]*b[2] - a[2]*b[1], a[2]*b[0] - a[0]*b[2], a[0]*b[1] - a[1]*b[0])


def transform(pose, local):
    # Apply the recorded xyzw world-from-base unit quaternion to a local point.
    q = pose[3:6]
    qv = cross(q, local)
    qqv = cross(q, qv)
    return [pose[i] + local[i] + 2*(pose[6]*qv[i] + qqv[i]) for i in range(3)]


def near(actual, expected, tolerance=1e-5):
    return (type(actual) in (int, float) and math.isfinite(actual)
            and abs(actual - expected) <= tolerance)


def check_vector(actual, expected, name):
    check(isinstance(actual, list) and len(actual) == 3 and
          all(near(a, b) for a, b in zip(actual, expected)), f"Camera {name} differs from recorded transform")


@lru_cache(maxsize=2)
def trial(profile):
    folder = RESULTS / "robot_motion" / (profile + "_adaptive")
    stage = read_json(REPLAYS / STAGES[profile][0])
    mission = read_json(folder / "mission.json")
    receipt = read_json(folder / "native.json")
    proof = route_proof(RESULTS, folder, mission)
    check(proof and stage["mode"] == "RECORDED REPLAY" and stage["policy"] == mission["policy"] == "adaptive"
          and stage["profile"] == mission["profile"] == profile and stage["run_id"] == proof["run_id"],
          "Stage and native mission differ")
    check(stage["native_receipt_sha256"] == digest((folder / "native.json").read_bytes()),
          "Native receipt digest mismatch")
    generator = ROOT / "isaac_bridge/replay_stage.py"
    check((stage["generator_sha256"] == digest(generator.read_bytes()) or source_matches(generator,stage["generator_sha256"]))
          and 0 <= stage["max_position_error_m"] <= 1e-6 and 0 <= stage["max_angular_error_rad"] <= 1e-5,
          "Stage generator or world-transform receipt mismatch")
    for file, field in (("poses.json.gz", "poses_sha256"), ("world.sdf", "world_sha256"), ("mission.json", "mission_sha256")):
        check(digest((folder / file).read_bytes()) == stage["source_files"][file] == receipt[field],
              "Stage input digest mismatch for " + file)
    poses = json.loads(gzip.decompress((folder / "poses.json.gz").read_bytes()))
    check(poses["frame"] == "world" and poses["units"] == "m" and poses["link_order"][0] == "base"
          and poses["pose_components"] == ["x", "y", "z", "qx", "qy", "qz", "qw"]
          and poses["run_id"] == mission["run_id"] and poses["profile"] == profile
          and poses["physics_step_s"] == stage["sampled_gazebo_dt_s"], "Invalid recorded pose frame/clock")
    with (folder / "trace.csv").open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    states, commands = read_packets(folder / "packets.csv.gz", mission)
    return stage, mission, poses, rows, states, commands, proof


def audit_shot(shot, directory, stage_directory):
    key = shot["key"]
    profile, seconds, eye, target, focal = SHOTS[key]
    stage, mission, poses, rows, states, commands, proof = trial(profile)
    check(shot["profile"] == profile and shot["policy"] == "adaptive" and shot["time_sim_s"] == seconds
          and shot["run_id"] == stage["run_id"] and shot["stage_sha256"] == stage["stage_sha256"]
          and shot["pose_sha256"] == stage["source_files"]["poses.json.gz"]
          and shot["native_receipt_sha256"] == stage["native_receipt_sha256"], "Shot provenance mismatch: " + key)
    if stage_directory:
        check(digest((stage_directory / STAGES[profile][1]).read_bytes()) == shot["stage_sha256"],
              "Local USD digest mismatch")
    check(shot["file"] == key + ".jpg", "Shot filename mismatch")
    file = directory / shot["file"]
    check(file.resolve().parent == directory.resolve(), "Image escapes gallery")
    data = file.read_bytes()
    check(digest(data) == shot["sha256"], "JPEG digest mismatch: " + key)
    check(jpeg_size(data) == (1920, 1080) and shot["resolution"] == [1920, 1080], "JPEG dimensions mismatch")
    check(shot["overlay"] == ("recorded world-space base trajectory" if key == "overview" else "none"),
          "Invalid overlay")
    tick = round(seconds / mission["control_period_s"]) + 1
    step = round(seconds / poses["physics_step_s"])
    frame = poses["frames"][step]
    row = rows[tick - 1]
    check(step % stage["export_stride"] == 0 and frame["step"] == step and near(frame["time_s"], seconds, 1e-8)
          and int(row["tick"]) == tick and near(float(row["time_s"]), seconds, 1e-8), "Wrong simulation sample")
    pose = frame["poses"][0]
    check(len(pose) == 7 and all(map(math.isfinite, pose)) and near(sum(v*v for v in pose[3:]), 1, 1e-6)
          and near(float(row["x_m"]), pose[0], 1e-6) and near(float(row["y_m"]), pose[1], 1e-6),
          "Base pose does not agree with the sampled trace")
    if key != "overview":
        eye, target = transform(pose, eye), transform(pose, target)
    lens = shot["camera"]
    check_vector(lens["eye_m"], eye, "eye")
    check_vector(lens["target_m"], target, "target")
    check_vector(lens["up"], (0, 0, 1), "up")
    check(near(lens["focal_mm"], focal) and near(lens["horizontal_aperture_mm"], 36.)
          and near(lens["vertical_aperture_mm"], 20.25) and near(lens["f_stop"], 0.)
          and near(lens["focus_distance_m"], math.dist(eye, target)), "Lens/focus mismatch: " + key)
    expected = command_at(mission, row, states, commands)
    check(expected["authority"] == "QNX" and shot["command"] == expected,
          "Gallery command differs from recorded LW2 decision: " + key)
    return dict(key=key, bytes=len(data), sha256=shot["sha256"], resolution=shot["resolution"],
                run_id=mission["run_id"], sim_time_s=seconds, physics_step=step, control_tick=tick,
                state_seq=expected["source_seq"], command_seq=expected["sequence"], proof_sha256=proof["receipt_sha256"])


def command_at(mission, row, states, commands):
    seconds = float(row["time_s"])
    tick = int(row["tick"])
    if row["reason"] in ("HOST_EXPIRED", "HOST_REARM"):
        check(float(row["target_mps"]) == float(row["curvature_1pm"]) == 0 and row["steer_reason"] == "STOP",
              "Host fallback failed to request stop")
        return dict(authority="HOST", run_id=mission["run_id"], sequence=0, source_seq=0, source_tick=0,
                    sample_time_s=seconds, reason=row["reason"], steer_reason="STOP",
                    requested_speed_mps=float(row["nominal_mps"]), approved_speed_mps=0.,
                    observed_speed_mps=float(row["speed_mps"]), applied_target_mps=0., curvature_1pm=0.)
    command = commands[int(row["command_seq"])]
    state = states[int(row["source_seq"])]
    check(command[4:6] == state[3:5] and command[6] == row["governor_elapsed_ms"] and 0 < int(command[5]) <= tick
          and row["reason"] == command[9] and row["steer_reason"] == command[15]
          and float(row["target_mps"]) == min(float(command[8]), float(state[16]))
          and float(row["curvature_1pm"]) == float(command[11]), "Uncorrelated native command")
    return dict(authority="QNX", run_id=mission["run_id"], sequence=int(command[3]), source_seq=int(state[3]),
                    source_tick=int(state[4]), sample_time_s=seconds, reason=command[9], steer_reason=command[15],
                    requested_speed_mps=float(state[16]), approved_speed_mps=float(command[8]),
                    observed_speed_mps=float(row["speed_mps"]), applied_target_mps=float(row["target_mps"]),
                    curvature_1pm=float(command[11]))


def box_data(data, name):
    """Read one named ISO BMFF box from the bounded, single-track FFmpeg export."""
    pos, matches = 0, []
    while pos < len(data):
        check(pos + 8 <= len(data), "Truncated MP4 box")
        size, tag = struct.unpack_from(">I4s", data, pos)
        check(8 <= size <= len(data) - pos, "Invalid MP4 box size")
        if tag == name:
            matches.append(data[pos + 8:pos + size])
        pos += size
    check(len(matches) == 1, "Missing or duplicate MP4 box: " + name.decode())
    return matches[0]


def check_movie(movie, directory):
    stage, mission, poses, rows, states, commands, _ = trial("low_centered")
    check(movie["file"] == "Aisle-Run.mp4" and movie["mode"] == "RECORDED REPLAY"
          and movie["profile"] == "low_centered" and movie["policy"] == "adaptive"
          and movie["run_id"] == stage["run_id"] and movie["native_receipt_sha256"] == stage["native_receipt_sha256"]
          and movie["pose_sha256"] == stage["source_files"]["poses.json.gz"] and movie["stage_sha256"] == stage["stage_sha256"],
          "Movie provenance mismatch")
    path = directory / movie["file"]
    check(path.resolve().parent == directory.resolve(), "Movie escapes gallery")
    data = path.read_bytes()
    check(digest(data) == movie["sha256"], "Movie digest mismatch")
    track = box_data(box_data(data, b"moov"), b"trak")
    check(struct.unpack(">II", box_data(track, b"tkhd")[-8:]) == (1920 << 16, 1080 << 16), "MP4 dimensions mismatch")
    media = box_data(track, b"mdia")
    sample_table = box_data(box_data(media, b"minf"), b"stbl")
    count = int.from_bytes(box_data(sample_table, b"stsz")[8:12], "big")
    timing = box_data(sample_table, b"stts")
    check(len(timing) == 16 and int.from_bytes(timing[4:8], "big") == 1, "Variable MP4 frame duration")
    samples_timed, delta = struct.unpack(">II", timing[8:16])
    header = box_data(media, b"mdhd")
    check(header[0] == 0, "Unexpected media time-header version")
    scale, duration = struct.unpack(">II", header[12:20])
    check(samples_timed == count and delta and scale == delta * 25 and duration == delta * count
          and count == len(movie["frames"]) == movie["frame_count"] == 140
          and movie["fps"] == 25 and movie["duration_s"] == count/25 and movie["resolution"] == [1920,1080]
          and movie["source_duration_s"] == stage["duration_sim_s"] == 4.96, "MP4 timing or resolution mismatch")
    host_frames = 0
    _, _, eye, target, _ = SHOTS["aisle"]
    for i, frame in enumerate(movie["frames"]):
        t = min(i, 124) / 25
        row = rows[round(t / mission["control_period_s"])]
        pose = poses["frames"][round(t / poses["physics_step_s"])]["poses"][0]
        check(frame["index"] == i and frame["key"] == "aisle" and frame["time_sim_s"] == t
              and frame["hold"] is (i > 124) and frame["run_id"] == mission["run_id"]
              and near(float(row["time_s"]), t, 1e-8), "Movie sample clock mismatch")
        check_vector(frame["eye_m"], transform(pose, eye), "movie eye")
        check_vector(frame["target_m"], transform(pose, target), "movie target")
        decision = command_at(mission, row, states, commands)
        check(frame["command"] == decision, "Movie authority/command differs from physical trace")
        host_frames += decision["authority"] == "HOST"
    return dict(file=movie["file"], sha256=movie["sha256"], bytes=len(data), encoded_frames=count, fps=25,
                unique_physical_samples=125, final_holds=15, host_authority_frames=host_frames,
                qnx_authority_frames=count-host_frames)


def audit(report, directory, stages=None, textures=None):
    check(report["schema"] == "loadwise-industrial-gallery/1" and report["mode"] == "RECORDED REPLAY"
          and report["renderer"] == "Isaac Sim 6.2.0" and report["render_mode"] in ("PathTracing", "RayTracedLighting")
          and type(report["requested_samples"]) is int and report["requested_samples"] > 0, "Capture identity mismatch")
    scripts = report["source_hashes_lf"]
    check(set(scripts) == SCRIPTS and report["render_source_sha256_lf"] == scripts["industrial_gallery.py"],
          "Unexpected renderer sources")
    for name, value in scripts.items():
        check(digest((ROOT / "isaac_bridge" / name).read_bytes().replace(b"\r\n", b"\n")) == value,
              "Changed render source: " + name)
    check(set(report["texture_sha256"]) == TEXTURES, "Texture inventory mismatch")
    for name, value in report["texture_sha256"].items():
        check(isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value), "Invalid texture digest")
        if textures:
            check(digest((textures / name).read_bytes()) == value, "Local texture digest mismatch: " + name)
    shots = report["shots"]
    check(len(shots) == len(SHOTS) and {s["key"] for s in shots} == set(SHOTS), "Missing or duplicate camera")
    return [audit_shot(shot, directory, stages) for shot in shots], check_movie(report["movie"], directory)


def negative_checks(report, directory):
    tests = []
    def reject(name, bad, image_directory):
        try:
            audit(bad, image_directory)
        except ValueError:
            tests.append(name)
        else:
            raise ValueError("Mutation incorrectly passed: " + name)

    for name, fields, value in (
        ("mode", ("mode",), "LIVE QNX"),
        ("renderer digest", ("source_hashes_lf", "industrial_vehicle.py"), "f" * 64),
        ("sample clock", ("shots", 0, "time_sim_s"), .42),
        ("pose digest", ("shots", 0, "pose_sha256"), "f" * 64),
        ("native digest", ("shots", 0, "native_receipt_sha256"), "f" * 64),
        ("wrong profile", ("shots", 0, "profile"), "raised_centered"),
        ("lens", ("shots", 0, "camera", "focal_mm"), 17),
        ("eye transform", ("shots", 0, "camera", "eye_m"), [0, 0, 0]),
        ("command sequence", ("shots", 0, "command", "sequence"), 0),
        ("false actuation", ("shots", 0, "command", "applied_target_mps"), 99),
        ("image traversal", ("shots", 0, "file"), "../aisle.jpg"),
        ("misattributed startup frame", ("movie", "frames", 0, "command", "authority"), "QNX"),
        ("invented terminal motion", ("movie", "frames", 139, "hold"), False),
    ):
        bad = copy.deepcopy(report)
        owner = bad
        for field in fields[:-1]:
            owner = owner[field]
        owner[fields[-1]] = value
        reject(name, bad, directory)
    with tempfile.TemporaryDirectory(prefix="loadwise-industrial-") as tmp:
        scratch = Path(tmp)
        for shot in report["shots"]:
            shutil.copyfile(directory / shot["file"], scratch / shot["file"])
        first = report["shots"][0]
        image = scratch / first["file"]
        data = bytearray(image.read_bytes())
        image.write_bytes(data[:-2])
        reject("truncated image", report, scratch)
        i = data.find(b"\xff\xc0")
        check(i > 0, "Missing baseline SOF")
        data[i + 7:i + 9] = struct.pack(">H", 17)
        image.write_bytes(data)
        bad = copy.deepcopy(report)
        bad["shots"][0]["sha256"] = digest(data)
        reject("rehashed image with false dimensions", bad, scratch)
    return tests


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gallery", type=Path, default=GALLERY)
    parser.add_argument("--stages", type=Path, help="Also hash the two locally generated USD stage files")
    parser.add_argument("--textures", type=Path, help="Also hash locally generated material textures")
    parser.add_argument("--negative-checks", action="store_true", help="Reject temporary corrupt records and JPEGs")
    parser.add_argument("--output", type=Path, help="Write the independent receipt")
    args = parser.parse_args()
    try:
        report = read_json(args.gallery)
        shots, movie = audit(report, args.gallery.parent, args.stages, args.textures)
        result = dict(schema="loadwise-industrial-audit/1", status="PASS", mode=report["mode"],
                      gallery_sha256=digest(args.gallery.read_bytes()), shots=shots, movie=movie,
                      local_stage_bytes_verified=bool(args.stages), local_texture_bytes_verified=bool(args.textures),
                      rejected_mutations=negative_checks(report, args.gallery.parent) if args.negative_checks else [])
        record = json.dumps(result, indent=2, allow_nan=False) + "\n"
        if args.output:
            check(args.output.resolve() != args.gallery.resolve() and args.output.suffix.lower() == ".json",
                  "Choose a separate JSON audit output")
            args.output.write_text(record, encoding="utf-8", newline="\n")
        print(record, end="")
    except (ValueError, KeyError, TypeError, IndexError, OSError) as error:
        parser.exit(1, f"Industrial replay verification failed: {error}\n")


if __name__ == "__main__":
    main()
