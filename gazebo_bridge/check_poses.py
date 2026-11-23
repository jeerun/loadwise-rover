"""Verify captured Gazebo link transforms against the world, physical trace and native receipt."""
import argparse
import csv
import gzip
import hashlib
import json
import math
from pathlib import Path
from xml.etree import ElementTree


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check(ok, message):
    if not ok:
        raise ValueError(message)


def audit(folder):
    world = folder / "world.sdf"
    model = ElementTree.parse(world).find(".//model[@name='rover']")
    mission = json.loads((folder / "mission.json").read_bytes())
    native = json.loads((folder / "native.json").read_bytes())
    with gzip.open(folder / "poses.json.gz", "rt", encoding="utf-8") as f:
        data = json.load(f)
    with (folder / "trace.csv").open(encoding="utf-8", newline="") as f:
        trace = list(csv.DictReader(f))
    check(data["schema"] == "loadwise-gazebo-world-poses/1" and data["frame"] == "world"
          and data["units"] == "m" and data["pose_components"] == ["x","y","z","qx","qy","qz","qw"],
          "Unexpected pose format")
    check(native["status"] == "passed" and native["guest_binary_verified_this_trial"]
          and native["run_id"] == data["run_id"] == mission["run_id"], "Native receipt/session mismatch")
    check(native["mission_sha256"] == sha(folder/"mission.json") and native["trace_sha256"] == sha(folder/"trace.csv")
          and native["wire_sha256"] == sha(folder/"packets.csv.gz"), "Native mission artifact digest mismatch")
    capture = mission["pose_capture"]
    check(sha(folder/"poses.json.gz") == capture["sha256"] == native["poses_sha256"], "Pose digest mismatch")
    check(sha(world) == data["world_sha256"] == mission["world_sha256"] == native["world_sha256"], "World mismatch")
    names = data["link_order"]
    check(len(names) == len(set(names)) == capture["link_count"] == 9 and
          set(names) == {link.attrib["name"] for link in model.findall("link")}, "Link inventory mismatch")
    wheel_names = [name for name in names if name.startswith("wheel_")]
    radii = [float(model.findtext(f"link[@name='{name}']/collision/geometry/sphere/radius"))
             for name in wheel_names]
    frames = data["frames"]
    step_s = data["physics_step_s"]
    stride = round(mission["control_period_s"]/step_s)
    check(step_s == mission["step_s"] and len(frames) == capture["frames"] == (len(trace)-1)*stride+1,
          "Missing initial or terminal frames")
    xy_error = roll_error = pitch_error = gap_error = hub_error = unit_error = 0.
    for step, f in enumerate(frames):
        tick, poses = f["tick"], f["poses"]
        check(f["step"] == step and tick == 1+step//stride and
              abs(f["time_s"] - step*step_s) < 1e-10 and len(poses) == len(names), "Pose time/link ordering")
        for pose in poses:
            check(len(pose) == 7 and all(math.isfinite(x) for x in pose), "Non-finite world pose")
            unit_error = max(unit_error, abs(sum(q*q for q in pose[3:])-1))
        wheels = [poses[names.index(name)] for name in wheel_names]
        for name, wheel in zip(wheel_names, wheels):
            knuckle = poses[names.index("knuckle_" + name.removeprefix("wheel_"))]
            hub_error = max(hub_error, math.dist(wheel[:3], knuckle[:3]))
        if step % stride:
            continue
        row = trace[tick-1]
        check(tick == int(row["tick"]) and abs(float(row["time_s"])-f["time_s"]) < 1e-10, "Control join mismatch")
        x,y,_,qx,qy,qz,qw = poses[names.index("base")]
        roll = math.degrees(math.atan2(2*(qw*qx+qy*qz), 1-2*(qx*qx+qy*qy)))
        pitch = math.degrees(math.asin(max(-1.,min(1.,2*(qw*qy-qz*qx)))))
        xy_error = max(xy_error, math.hypot(x-float(row["x_m"]), y-float(row["y_m"])))
        roll_error = max(roll_error, abs(roll-float(row["roll_deg"])))
        pitch_error = max(pitch_error, abs(pitch-float(row["pitch_deg"])))
        gap = max(p[2]-radius for p,radius in zip(wheels,radii))
        gap_error = max(gap_error, abs(gap-float(row["max_wheel_gap_m"])))
    check(unit_error < 1e-8 and hub_error < 1e-7 and xy_error < 1e-7 and gap_error < 1e-7 and
          max(roll_error,pitch_error) < 1e-5, "Measured poses disagree with native mission trace or wheel geometry")
    return dict(run_id=data["run_id"], profile=mission["profile"], policy=mission["policy"], poses_sha256=capture["sha256"],
                physics_steps=len(frames), control_samples=len(trace), links=len(names), duration_s=frames[-1]["time_s"],
                terminal_roll_deg=mission["terminal"]["roll_deg"], docked=mission["completed"],
                rollover=mission["terminal"]["rollover"], max_quaternion_norm_squared_error=unit_error,
                max_wheel_knuckle_center_distance_m=hub_error, max_body_xy_trace_error_m=xy_error,
                max_roll_trace_error_deg=roll_error, max_pitch_trace_error_deg=pitch_error,
                max_wheel_gap_trace_error_m=gap_error,
                native_positive_target_samples_joined=native["packet_audit"]["positive_target_samples_joined"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folders", type=Path, nargs="+")
    args = parser.parse_args()
    print(json.dumps([audit(folder) for folder in args.folders], indent=2, allow_nan=False))
