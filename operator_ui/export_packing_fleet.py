"""Export the original packing doorway trial as an offline, time-aligned review."""
import argparse
import base64
import csv
import gzip
import hashlib
import json
import math
from pathlib import Path
import sys
from tempfile import NamedTemporaryFile
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from isaac_bridge.check_industrial import jpeg_size
from operator_ui.display_font import display_font
from operator_ui.factory_plan import packing_layout

TRIAL = ROOT / "results/endurance-v2/portal-fleet"
STUDIO = ROOT / "results/endurance-review/packing-map/studio"
PAGE = ROOT / "submission/Packing-Fleet.html"
TEMPLATE = ROOT / "operator_ui/static/packing_fleet.html"
NAMES = ("transfer", "standby_1", "standby_2", "standby_3")


def read(path):
    return json.loads(path.read_bytes())


def sha(data):
    return hashlib.sha256(data).hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def location(pose):
    x, y, z, qx, qy, qz, qw = pose
    norm_squared = qx*qx + qy*qy + qz*qz + qw*qw
    require(all(math.isfinite(n) for n in pose) and abs(norm_squared - 1) < 1e-5,
            "Invalid physical pose in the packing trial")
    yaw = math.atan2(2*(qw*qz + qx*qy), 1 - 2*(qy*qy + qz*qz))
    return [round(value, 7) for value in (x, y, yaw, z)]


def plan_shapes(path):
    """Project the principal fixed components and straight wheels of this four-carrier fixture."""
    model = ElementTree.parse(path).find(".//model[@name='transfer']")
    shapes = []
    for name in ("backbone", "front_crossmember", "rear_crossmember", "sill_l", "sill_r",
                 "crash_nose", "rear_crush", "tray", "cargo"):
        part = model.find(f"link[@name='base']/collision[@name='{name}']")
        x, y, _, roll, pitch, yaw = map(float, part.findtext("pose").split())
        require(max(abs(roll), abs(pitch), abs(yaw)) < 1e-7, "Map part has an unsupported rotation")
        length, width, _ = map(float, part.findtext("geometry/box/size").split())
        shapes.append([name, x, y, length, width])
    for name in ("wheel_fl", "wheel_fr", "wheel_rl", "wheel_rr"):
        wheel = model.find(f"link[@name='{name}']")
        x, y = map(float, wheel.findtext("pose").split()[:2])
        tire = wheel.find("collision/geometry/cylinder")
        shapes.append([name, x, y, 2 * float(tire.findtext("radius")), float(tire.findtext("length"))])
    return shapes


def check_optical_stamp(stamp, frame, sample, replies):
    poses = json.dumps(frame["poses"], separators=(",", ":"), allow_nan=False).encode()
    require(sha(poses) == stamp["pose_sha256"] and stamp["seq"] == sample[2]
            and stamp["source_seq"] == sample[3] and stamp["native_reply"] == replies.get(sample[2])
            and stamp["reason"] == sample[6] and abs(stamp["approved_mps"] - sample[4]) < 1e-7
            and abs(stamp["measured_mps"] - sample[5]) < 1e-7, "Optical frame differs from plant or native command")


def photo_binding(frames, samples, replies, run_id, folder):
    if folder != TRIAL:
        return None, ""
    receipt_file = STUDIO / "fleet-camera.json"
    if not receipt_file.exists():
        require(not (STUDIO / "fleet.jpg").exists(), "Fleet photograph has no source receipt")
        return None, ""
    photo = read(receipt_file)
    require(photo["run_id"] == run_id and photo["source"] == TRIAL.relative_to(ROOT).as_posix()
            and photo["file"] == "fleet.jpg", "Photograph belongs to another experiment")
    candidates = [i for i,frame in enumerate(frames)
                  if frame["tick"] == photo["tick"] and abs(frame["time_s"] - photo["time_s"]) < 1e-8]
    require(len(candidates) == 1, "The photograph has no exact physical sample")
    idx = candidates[0]
    check_optical_stamp(photo, frames[idx], samples[idx], replies)
    raw = (STUDIO / photo["file"]).read_bytes()
    require(sha(raw) == photo["sha256"] and jpeg_size(raw) == (photo["width"], photo["height"]) == (3840, 2160),
            "Different optical plate or wrong native resolution")
    require(set(photo["vehicles"]) == set(NAMES), "Photograph must register all four bodies")
    for name in NAMES:
        original = frames[idx]["poses"][name][0]
        require(math.dist(photo["vehicles"][name]["base_xyz_m"], original[:3]) < 1e-6,
                "Photograph link offset on " + name)
    for file, digest in photo["source_sha256"].items():
        require(sha((folder / file).read_bytes()) == digest, "Stale physical source for photograph: " + file)
    metadata = dict(index=idx, seq=photo["seq"], tick=photo["tick"], time_s=photo["time_s"],
                    sha256=photo["sha256"], width=photo["width"], height=photo["height"],
                    receipt=receipt_file.relative_to(ROOT).as_posix(), receipt_sha256=sha(receipt_file.read_bytes()))
    return metadata, base64.b64encode(raw).decode("ascii")


def movie_binding(frames, samples, replies, run, folder):
    receipt_path = STUDIO / "passage-camera.json"
    if folder != TRIAL or not receipt_path.exists():
        return None, ""
    receipt = read(receipt_path)
    require(receipt["source"] == TRIAL.relative_to(ROOT).as_posix() and receipt["run_id"] == run
            and receipt["file"] == "Passage.mp4" and receipt["fps"] == 25
            and receipt["width"] >= 1920 and receipt["height"] >= 1080, "Different passage camera recording")
    raw = (STUDIO / receipt["file"]).read_bytes()
    require(sha(raw) == receipt["sha256"], "Different encoded passage footage")
    for name, digest in receipt["source_sha256"].items():
        require(sha((folder / name).read_bytes()) == digest, "Stale motion source in film "+name)
    indices = {frame["tick"]: index for index, frame in enumerate(frames)}
    shot = []
    for frame_no, stamp in enumerate(receipt["frames"]):
        index = indices[stamp["tick"]]
        t = frames[index]["time_s"]
        require(abs(stamp["time_s"] - t) < 1e-7 and abs(t - frame_no / receipt["fps"]) < 1e-7,
                "Optical frame is not synchronized at its declared playback rate")
        check_optical_stamp(stamp, frames[index], samples[index], replies)
        shot.append(index)
    require(len(shot) == math.floor(frames[-1]["time_s"] * receipt["fps"] + 1e-7) + 1,
            "Incomplete passage movie timeline")
    metadata = dict(fps=receipt["fps"], samples=shot, sha256=receipt["sha256"],
                    width=receipt["width"], height=receipt["height"], receipt_sha256=sha(receipt_path.read_bytes()))
    return metadata, base64.b64encode(raw).decode("ascii")


def record(folder):
    plan = read(folder / "plan.json")
    layout = packing_layout(folder / "layout.json")
    motion = json.loads(gzip.decompress((folder / "poses.json.gz").read_bytes()))
    native = read(folder / "native.json")
    mission = read(folder / "trial.json")
    audit = read(folder / "report.json")
    wire = json.loads(gzip.decompress((folder / "wire.json.gz").read_bytes()))
    with (folder / "trace.csv").open(encoding="utf8", newline="") as stream:
        trace = list(csv.DictReader(stream))
    run = motion["run_id"]
    require(mission["run_id"] == native["run_id"] == run and native["guest_identity"]["system"] == "QNX"
            and native["status"] == "passed" and mission["layout_sha256"] == layout["layout_sha256"]
            and mission["model_sha256"] == motion["model_sha256"],
            "Different guest, pose and trial identities")
    for name, digest in mission["files"].items():
        require(sha((folder / name).read_bytes()) == digest, "Changed trial source " + name)
    require(audit["run_id"] == run and audit["status"] == "PASS"
            and audit["trial_sha256"] == sha((folder/"trial.json").read_bytes())
            and audit["native_sha256"] == mission["files"]["native.json"], "Unverified passage audit")
    frames = motion["frames"]
    require(set(motion["vehicles"]) == set(NAMES) and motion["link_order"][0] == "base"
            and len(trace) == len(frames) > 1, "Incomplete packing pose journal")
    require(mission["vehicles"] == motion["vehicles"]
            and all(motion["vehicles"][name] == {"profile":plan["profile"], "role":"moving" if i == 0 else "parked"}
                    for i, name in enumerate(NAMES))
            and audit["payload_per_vehicle_kg"] == plan["payload_per_carrier_kg"],
            "Unexpected carrier roles or cargo mass in this fixture")
    commands = {}
    for direction, line, _ in wire:
        fields = line.split()
        if fields[:3] == ["LW3", "C", run]:
            seq = int(fields[3])
            require(direction == "rx" and seq not in commands and len(fields) == 19
                    and fields[-2:] == [motion["model_id"], motion["model_sha256"]],
                    "Duplicate or unregistered native approval")
            commands[seq] = line
    require(commands, "Missing native packing approvals")
    samples = []
    for frame, row in zip(frames, trace, strict=True):
        tick = int(row["tick"])
        t = float(row["time_s"])
        require(frame["tick"] == tick and abs(frame["time_s"] - t) < 1e-8 and (not samples or samples[-1][0] < t),
                "Pose and control observations disagree")
        seq = int(row["command_seq"])
        line = commands.get(seq)
        measured = float(row["speed_mps"])
        approved = float(row["approved_mps"])
        if line is not None:
            cmd = line.split()
            require(int(cmd[4]) == int(row["source_seq"]) and cmd[9] == row["reason"]
                    and math.isclose(float(cmd[8]), approved, rel_tol=1e-7, abs_tol=1e-7),
                    "Incorrect QNX approval at tick " + str(tick))
        else:
            require(seq == 0 and approved == 0, "Applied command missing from guest capture")
        points = [location(frame["poses"][name][0]) for name in NAMES]
        torques = [frame["wheel_torque_nm"][name] for name in NAMES]
        require(all(len(efforts) == 4 and all(math.isfinite(n) for n in efforts) for efforts in torques),
                "Missing applied wheel moments")
        samples.append([t, tick, seq, int(row["source_seq"]), approved, measured, row["reason"], points, torques,
                        float(row["nominal_mps"])])
    doorway = layout["entry_xy_m"]

    def sample_at(t):
        return next(i for i, frame in enumerate(frames) if abs(frame["time_s"] - t) < 1e-8)

    events = audit["wheel_first_surface_sample_s"]["fl"]
    photo, encoded = photo_binding(frames, samples, commands, run, folder)
    movie, film = movie_binding(frames, samples, commands, run, folder)
    filenames = (*mission["files"], "layout.json", "trial.json", "report.json")
    data=dict(schema="loadwise-packing-review/1",run_id=run,model_id=motion["model_id"],
              model_sha256=motion["model_sha256"],source=folder.relative_to(ROOT).as_posix(),
              hashes={k:sha((folder/k).read_bytes()) for k in filenames},
              reached_goal=mission["reached_pose_goal"],vehicle_names=NAMES,
              parked_peak_nm=audit["peak_parked_wheel_torque_nm"],duration_s=audit["duration_s"],
              payload_kg=plan["payload_per_carrier_kg"],vehicles=motion["vehicles"],samples=samples,
              commands=commands,entry_xy_m=doorway,aisle=layout["transfer_aisle_bounds_xy_m"],
              floor_features=layout["floor_features"],layout_sha256=layout["layout_sha256"],
              plan_shapes=plan_shapes(folder/"world.sdf"),
              wheel_order=motion["wheel_order"],target_x_m=plan["target_x_m"],
              cross_index=sample_at(audit["crossing_front_s"]), cable_index=sample_at(events["cable-protector"]),
              ramp_index=sample_at(events["receiving-deck"]),photo=photo,movie=movie,
              guest=native["guest_identity"],ticks=len(samples))
    return data,encoded,film


def build(folder=TRIAL, require_media=False):
    data,photo,film=record(folder)
    if require_media:
        require(photo and film, "Release needs both the registered UHD portrait and continuous camera film")
    page=TEMPLATE.read_text(encoding="utf8")
    values={"/* DISPLAY FONT */":display_font(),"__PACKING_DATA__":json.dumps(data,allow_nan=False,separators=(",",":")).replace("<","\\u003c"),
            "__PACKING_PHOTO__":photo,"__PACKING_MOVIE__":film}
    for marker,value in values.items():
        require(page.count(marker)==1,"Lost template marker "+marker)
        page=page.replace(marker,value)
    return page.encode("utf8")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=Path, default=PAGE)
    ap.add_argument("--trial", type=Path, default=TRIAL)
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--require-media", action="store_true", help="Require the real 4K portrait and 25 fps movie")
    args = ap.parse_args()
    require(args.trial.resolve() == TRIAL or args.out.resolve() != PAGE,
            "Development inputs require an explicit preview --out path")
    content = build(args.trial.resolve(), args.require_media)
    if args.check:
        require(args.out.read_bytes() == content, "Offline packing page needs rebuilding")
    else:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(dir=args.out.parent, prefix=args.out.name+".", delete=False) as temp:
            pending = Path(temp.name)
            temp.write(content)
        try:
            pending.replace(args.out)
        finally:
            pending.unlink(missing_ok=True)
    print(args.out.name, len(content), "bytes", sha(content))
