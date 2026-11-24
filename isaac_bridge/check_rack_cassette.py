"""Audit the visual rack assembly against the archived physical trial, without USD or an RTX GPU."""
import argparse
from copy import deepcopy
import itertools
import math
from pathlib import Path

from isaac_bridge.check_editorial_camera import project
from isaac_bridge.check_industrial import (
    ROOT, check, command_at, digest, jpeg_size, near, read_json, transform, trial,
)
from sim.parameters import SPEC, parameters

PROFILE, TIME_S = "raised_offset", 3.8
BASE = "/World/Rover/base"
SCOPE = BASE + "/RackCassette"
WHEELS = tuple("wheel_" + corner for corner in ("fl", "fr", "rl", "rr"))


def close_vector(a, b, tolerance=1e-5):
    return len(a) == len(b) and all(near(x, y, tolerance) for x, y in zip(a, b))


def same_pose(a, b):
    # Quaternions q and -q describe the same orientation.
    return (len(a) == 7 and close_vector(a[:3], b[:3]) and
            (close_vector(a[3:], b[3:]) or close_vector(a[3:], [-v for v in b[3:]])))


def overlap(a, b):
    return [min(at, bt) - max(ab, bb) for ab, at, bb, bt in zip(a[0], a[1], b[0], b[1])]


def box(center, size):
    return [[v + sign * d / 2 for v, d in zip(center, size)] for sign in (-1, 1)]


def check_interfaces(rack):
    bounds = rack["part_bounds_m"]
    check(rack["scope"] == SCOPE and bounds and all(p.startswith(SCOPE + "/") for p in bounds),
          "New visual parts escape the rack scope")
    for low, high in bounds.values():
        check(len(low) == len(high) == 3 and all(math.isfinite(v) for v in [*low, *high])
              and all(lo <= hi for lo, hi in zip(low, high)), "Invalid local part bounds")
    # Body-local inspection of a visual fixture. Face contact in these boxes is a fit test only.
    deck = box(SPEC["base"]["center_m"], SPEC["base"]["dimensions_m"])
    cargo = box(SPEC["profiles"][PROFILE], SPEC["payload"]["dimensions_m"])
    pan = SCOPE + "/TopPan"
    feet = [SCOPE + "/FootL", SCOPE + "/FootR"]
    check(all(name in bounds for name in [pan, *feet]), "Missing foot or tray interface")
    check(near(bounds[pan][1][2], cargo[0][2], .001) and min(overlap(bounds[pan], cargo)[:2]) > .03,
          "Tray does not meet the underside of the recorded cargo")
    for side, foot in zip(("L", "R"), feet):
        check(near(bounds[foot][0][2], deck[1][2], .001) and min(overlap(bounds[foot], deck)[:2]) > .02,
              "Rack foot does not meet the chassis deck")
        shoe = SCOPE + "/Shoe" + side
        cheek = SCOPE + "/Cheek" + side
        for end in ("A", "B"):
            crown = SCOPE + "/CrownBeam" + end
            members = (foot, shoe, cheek, crown, pan)
            for a, b in zip(members, members[1:]):
                contact = sorted(overlap(bounds[a], bounds[b]))
                check(contact[0] >= -.001 and contact[1] > .001,
                      f"Separated cassette member bounds: {a} and {b}")
    return deck[1][2], cargo[0][2]


def verify(directory, report):
    stage, mission, poses, trace, states, commands, _ = trial(PROFILE)
    frame, = [f for f in poses["frames"] if f["time_s"] == TIME_S]
    row, = [r for r in trace if float(r["time_s"]) == TIME_S]
    actual_command = command_at(mission, row, states, commands)
    check(report["schema"] == "loadwise-rack-cassette/1" and report["mode"] == "RECORDED REPLAY"
          and report["run_id"] == stage["run_id"] and report["profile"] == PROFILE
          and report["policy"] == mission["policy"] and report["time_sim_s"] == TIME_S
          and report["command"] == actual_command and actual_command["authority"] == "QNX"
          and (actual_command["source_seq"], actual_command["sequence"]) == (189, 235),
          "Recorded QNX turn command or session differs")
    check(all(report[key] == stage[key] for key in ("source_files", "stage_sha256", "native_receipt_sha256"))
          and mission["profile_parameters"] == parameters(PROFILE), "Physical source or load properties differ")

    historical = read_json(ROOT / "results/editorial-cameras/receipt.json")
    gallery = read_json(ROOT / "results/replay-cameras/industrial/gallery.json")
    check(report["geometry_sources_lf"] == historical["geometry_sources_lf"]
          and report["textures_sha256"] == historical["textures_sha256"], "Recorded scene sources differ")
    for name, expected in report["geometry_sources_lf"].items():
        check(digest((ROOT / "isaac_bridge" / name).read_bytes().replace(b"\r\n", b"\n")) == expected,
              "Underlying scene source changed: " + name)
    names = {"rack_cassette.py", "capture_rack_cassette.py", "editorial_camera.py"}
    check(set(report["rack_sources_lf"]) == names, "Missing rack or camera source")
    for name in names:
        check(digest((ROOT / "isaac_bridge" / name).read_bytes().replace(b"\r\n", b"\n")) ==
              report["rack_sources_lf"][name], "Captured rack source differs: " + name)

    rack = report["rack"]
    expected_hidden = {"Upright" + side + end for side in ("L","R") for end in ("Front","Rear")}
    expected_hidden.update(("RackDiagonal0", "RackDiagonal2"))
    hidden = {BASE + "/" + n for n in expected_hidden}
    check(set(rack["hidden_prims"]) == hidden and rack["hidden_status"] == dict.fromkeys(hidden, "invisible"),
          "Unexpected physical or visual prim suppressed")
    check(all("phys" not in schema.lower() for schema in rack["applied_schemas"]),
          "New rack includes physics APIs")
    check(close_vector(rack["payload_center_m"], SPEC["profiles"][PROFILE]), "Payload mounting offset changed")
    recorded = dict(zip(poses["link_order"], frame["poses"]))
    source_poses = {name: recorded[name] for name in ("base", *WHEELS)}
    source_poses["cargo"] = transform(recorded["base"], SPEC["profiles"][PROFILE]) + recorded["base"][3:]
    for key in ("poses_before", "poses_after"):
        captured = rack[key]
        check(set(source_poses).issubset(captured) and all(same_pose(captured[n], p) for n,p in source_poses.items()),
              "Visual assembly changed the recorded body, wheels or cargo transform")
    check(rack["poses_before"] == rack["poses_after"], "Before and after USD readbacks differ")
    deck, cargo_floor = check_interfaces(rack)

    previous = {s["key"]: s for s in historical["shots"]}
    previous["overview"] = next(s for s in gallery["shots"] if s["key"] == "overview")
    shots = report["shots"]
    check(len(shots) == len(previous) and {s["key"] for s in shots} == set(previous), "Incomplete rack camera set")
    radius = SPEC["wheel_radius_m"]
    points = []
    for name in WHEELS:
        wheel = recorded[name][:3]
        check(near(report["wheel_gap_m"][name.removeprefix("wheel_")], wheel[2] - radius, 1e-6),
              "Physical wheel clearance differs from the recorded frame")
        points.extend([v + d*radius for v,d in zip(wheel, signs)] for signs in itertools.product((-1,1), repeat=3))
    corners = zip(*box(SPEC["profiles"][PROFILE], SPEC["payload"]["dimensions_m"]))
    points.extend(transform(recorded["base"], corner) for corner in itertools.product(*corners))
    for s in shots:
        name = s["key"]
        check(s["file"] == name + ".jpg" and s["render_mode"] == "PathTracing"
              and s["overlay"] == ("recorded world-space base trajectory" if name == "overview" else "none"),
              "Incorrect rack capture file, overlay or mode")
        data = (directory / s["file"]).read_bytes()
        check(s["sha256"] == digest(data) and s["sha256"] != previous[name]["sha256"]
              and tuple(s["resolution"]) == jpeg_size(data) == (1920, 1080),
              "Capture pixels differ from the rack photograph")
        lens, reference = s["camera"], previous[name]["camera"]
        check(all(close_vector(lens[k],reference[k]) for k in ("eye_m","target_m"))
              and all(near(lens[k],reference[k]) for k in ("focal_mm","f_stop","horizontal_aperture_mm","vertical_aperture_mm")),
              "Lens differs from the original framing: " + name)
        check(all(.005 < value < .995 for point in points for value in project(point, lens)), "Cargo or wheels cropped")
    return f"{len(shots)} cameras, {len(source_poses)} physical poses, deck {deck:.3f} m to tray {cargo_floor:.3f} m"


def negative_cases(directory, report):
    # Perturb one field at a time and require rejection by the intended check.
    def displace_foot(changed):
        lower, upper = changed["rack"]["part_bounds_m"][SCOPE + "/FootL"]
        lower[2] += .01
        upper[2] += .01

    def rotate_cargo(changed):
        changed["rack"]["poses_after"]["cargo"][3:] = [0, 0, 0, 1]

    edits = (
        (lambda r: r["command"].update(sequence=236), "QNX turn"),
        (lambda r: r["shots"][0].update(sha256=report["shots"][1]["sha256"]), "Capture pixels"),
        (displace_foot, "foot does not meet"),
        (rotate_cargo, "cargo transform"),
        (lambda r: r["rack"]["applied_schemas"].append("PhysicsCollisionAPI"), "physics APIs"),
    )
    for edit, expected in edits:
        changed = deepcopy(report)
        edit(changed)
        try:
            verify(directory, changed)
        except ValueError as exc:
            check(expected.lower() in str(exc).lower(), f"Unexpected rejection ({expected}): {exc}")
        else:
            raise ValueError("Accepted invalid rack evidence: " + expected)
    return len(edits)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", nargs="?", type=Path, default=ROOT / "results/rack-cassette")
    parser.add_argument("--negative", action="store_true")
    args = parser.parse_args()
    report = read_json(args.directory / "receipt.json")
    print("PASS recorded rack / state 189 / QNX command 235 /", verify(args.directory, report))
    if args.negative:
        print("PASS", negative_cases(args.directory, report), "altered records rejected")
