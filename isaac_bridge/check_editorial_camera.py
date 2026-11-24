"""Check camera placement, wheel/payload framing and native decision for the editorial stills."""
import argparse
import itertools
import json
import math
from pathlib import Path

from isaac_bridge import editorial_camera as shoot
from isaac_bridge.check_industrial import check, check_vector, cross, digest, jpeg_size, transform, trial
from isaac_bridge.industrial_gallery import hashes, native


def normalized(vector):
    length = math.hypot(*vector)
    return [v / length for v in vector]


def project(point, camera):
    eye, aim = camera["eye_m"], camera["target_m"]
    forward = normalized([b-a for a,b in zip(eye, aim)])
    right = normalized(cross(forward, (0,0,1)))
    up = cross(right, forward)
    delta = [p-e for p,e in zip(point, eye)]
    def dot(axis):
        return sum(a*b for a,b in zip(delta, axis))
    depth = dot(forward)
    check(depth > 0, "Scene feature lies behind the inspection camera")
    scale = camera["focal_mm"] / depth
    return (.5 + scale * dot(right) / camera["horizontal_aperture_mm"],
            .5 - scale * dot(up) / camera["vertical_aperture_mm"])


def verify(directory):
    report = json.loads((directory / "receipt.json").read_bytes())
    stage, mission, poses, *_ = trial(shoot.PROFILE)
    cmd = native(shoot.PROFILE,shoot.TIME_S)
    check(report["command"] == cmd and cmd["run_id"] == report["run_id"] == shoot.RUN
          and cmd["sequence"] == 235 and cmd["reason"] == "TURN" and report["mode"] == "RECORDED REPLAY"
          and report["profile"] == mission["profile"] and report["time_sim_s"] == shoot.TIME_S
          and report["policy"] == mission["policy"], "Wrong recorded decision or mode")
    check(all(report[key] == stage[key] for key in ("source_files","stage_sha256","native_receipt_sha256")),
          "Stills and native pose stage use different evidence")
    source = Path(shoot.__file__).read_bytes().replace(b"\r\n",b"\n")
    check(report["camera_source_sha256_lf"] == digest(source) and report["geometry_sources_lf"] == hashes(),
          "Camera or scene source differs from the captured revision")
    frame, = [f for f in poses["frames"] if f["time_s"] == shoot.TIME_S]
    links = dict(zip(poses["link_order"], frame["poses"]))
    vehicle = json.loads((shoot.ROOT/"sim/profiles.json").read_bytes())
    radius = vehicle["wheel_radius_m"]
    points = []
    for tag in ("fl","fr","rl","rr"):
        x,y,z = links["wheel_"+tag][:3]
        check(abs(report["wheel_gap_m"][tag] - (z-radius)) < 1e-6, "Incorrect recorded wheel contact height")
        # Conservative XYZ envelope around the wheel centre, independent of wheel roll.
        points.extend((x+i*radius, y+j*radius, z+k*radius) for i,j,k in itertools.product((-1,1),repeat=3))
    center = vehicle["profiles"][shoot.PROFILE]
    size = vehicle["payload"]["dimensions_m"]
    for signs in itertools.product((-.5,.5),repeat=3):
        points.append(transform(links["base"],[c+s*d for c,s,d in zip(center,signs,size)]))
    check(len(report["shots"]) == len(shoot.CAMERAS) and
          {s["key"] for s in report["shots"]} == set(shoot.CAMERAS), "Missing or duplicate camera")
    for shot in report["shots"]:
        key, camera = shot["key"], shot["camera"]
        eye, aim, focal = shoot.CAMERAS[key]
        check_vector(camera["eye_m"], transform(links["base"],eye), "eye")
        check_vector(camera["target_m"], transform(links["base"],aim), "aim")
        check(camera["focal_mm"] == focal and camera["f_stop"] == 0 and camera["horizontal_aperture_mm"] == 36 and
              camera["vertical_aperture_mm"] == 20.25 and shot["render_mode"] == "PathTracing", "Unexpected lens or render mode")
        check(shot["file"] == key + ".jpg", "Shot key and file differ")
        rgb = (directory/shot["file"]).read_bytes()
        check(shot["sha256"] == digest(rgb) and tuple(shot["resolution"]) == jpeg_size(rgb) == (1920,1080),
              "JPEG digest or resolution differs")
        px = [project(p, camera) for p in points]
        xmin, xmax = min(p[0] for p in px), max(p[0] for p in px)
        ymin, ymax = min(p[1] for p in px), max(p[1] for p in px)
        check(.02 < min(xmin,ymin) and max(xmax,ymax) < .98, "Wheel/payload envelope clips the frame")
        print(f"PASS {key} | {shoot.RUN} | command {cmd['sequence']} | "
              f"projected wheel/case envelope x {xmin:.3f}..{xmax:.3f}, y {ymin:.3f}..{ymax:.3f}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", nargs="?", type=Path, default=shoot.ROOT/"results/editorial-cameras")
    verify(parser.parse_args().directory)
