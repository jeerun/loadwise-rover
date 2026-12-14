"""Check the wheel close-up independently of the renderer and measured lift threshold."""
import argparse
import gzip
from hashlib import sha256
import json
import math
from pathlib import Path
import re
import struct

from isaac_bridge import reach_tire as lens
from scripts.check_reach_projection import get, need, world_point


def read(p):
    return json.loads(p.read_bytes())


def file_sha(p):
    return sha256(p.read_bytes()).hexdigest()


def digest(text):
    return isinstance(text, str) and bool(re.fullmatch("[0-9a-f]{64}", text))


def equipment(tape, claim):
    from isaac_bridge.capture_reach_tire import SOURCES
    need(claim["schema"] == "lw-wheel-exposure/1"
         and claim["motion"] == file_sha(lens.FOLDER/"motion.json.gz") and claim["original"] == tape["scene"]
         and claim["inputs"] == {k: file_sha(lens.ROOT/"isaac_bridge"/k) for k in SOURCES}
         and claim["meshes"] == 88 and claim["triangles"] > 0 and claim["timeline"] == 0
         and claim["isolated"]["meshes"] == 12 and claim["isolated"]["link"] == lens.HUB
         and 0 < claim["isolated"]["triangles"] < claim["triangles"]
         and bool(claim["kit"]) and bool(claim["gpu"]), "Capture inputs differ")
    textures = claim["textures"]
    library = (lens.ROOT/"assets/factory-optics").resolve()
    need("assets/factory-optics/machine_shop_01_1k.hdr" in textures and
         all((lens.ROOT/k).resolve().is_relative_to(library) and file_sha(lens.ROOT/k) == v
             for k, v in textures.items()), "Different optical materials")


def close(a, b, tol=1e-8):
    return math.isfinite(a) and math.isfinite(b) and abs(a-b) < tol


def verify_item(frame, expected, tread):
    need(frame.keys() == expected.keys(), "Changed motion schema")
    need(all(frame[k] == expected[k] for k in frame if k not in ("eye", "mesh_mm")), "Changed records or clock")
    p = frame["links"]["wheel_rl"]
    floor_clearance = (p[2]-.080)*1000
    need(close(floor_clearance, frame["gap_mm"]), "Gap does not use wheel center")
    # Use the cross-product rotation here, independently of the matrix column used by the emitter.
    visible = 1000*min(world_point(p, point)[2] for point in tread)
    need(close(visible, frame["mesh_mm"]), "Changed visible tread")
    aim, eye = frame["aim"], frame["eye"]
    need(len(eye) == 3 and math.dist(eye, expected["eye"]) < 1e-9 and close(aim[2], .032)
         and close(eye[2], aim[2]) and close(math.dist(eye, aim), .4)
         and math.dist(aim[:2], p[:2]) < 1e-9, "Camera moved with wheel height")


def review_motion(scene=None):
    claim = read(lens.OPTICAL)
    path = lens.FOLDER/"motion.json.gz"
    recorded = json.loads(gzip.decompress(get(path)))
    raw = gzip.decompress(get(lens.FOLDER/"vertices.bin.gz"))
    need(sha256(raw).hexdigest() == "dd72f4876f78803d32237dc1df558bb47727ec9cad27f81b58d9a66486187b90",
         "Optical tread input changed")
    v = list(struct.iter_unpack("<ddd", raw))
    if scene is not None:
        _, vertices = lens.isolate(scene)
        need(len(vertices) == len(v) and all(math.dist(a, b) < 1e-12 for a, b in zip(vertices, v)),
             "Different source wheel")
    actual = lens.movement(claim["scene"], v)
    need(recorded.keys() == actual.keys() and all(recorded[k] == actual[k] for k in actual if k != "jobs")
         and set(recorded["jobs"]) == set(lens.KEYS), "Wrong trial or camera registration")
    for key in lens.KEYS:
        tr, baseline = (d["jobs"][key] for d in (recorded, actual))
        need(tr.keys() == baseline.keys() and tr["sources"] == baseline["sources"] and tr["run"] == baseline["run"],
             "Incorrect comparison source")
        for f, ref in zip(tr["frames"], baseline["frames"], strict=True):
            verify_item(f, ref, v)
    return recorded


def calibrated(starts, ends):
    # A pair of marks may each appear one pixel from the nominal coordinate
    # but drift in opposite directions. Check the pitch independently too.
    return (len(starts) == len(ends) == 8 and starts[-1] >= 0
            and all(abs(starts[j]-(840-120*j)) <= 1 and abs(ends[j]-(864-120*j)) <= 1 for j in range(8))
            and all(abs((a-b)-120) <= 1 for edge in (starts, ends) for a, b in zip(edge, edge[1:])))


def gauge(image):
    """Read eight known 2 mm bands in the calibrated orthographic exposure."""
    import numpy as np
    need(image.shape == (960, 1536, 3), "Uncalibrated tire crop")
    scale = image[:, 1444:1460, :].mean(axis=(1, 2))
    mask = scale > 148
    starts, ends = [], []
    # Restrict the search to the calibrated gauge, excluding light outside it.
    for j in range(8):
        bottom = 864-120*j
        # The 70–72 mm stripe starts at pixel 0. A negative slice index
        # would address pixels at the bottom of the frame.
        first = max(0, bottom-29)
        pixels = np.flatnonzero(mask[first:bottom+4])+first
        need(len(pixels) > 0, "Missing calibration mark")
        start, end = int(pixels[0]), int(pixels[-1])+1
        need(abs(start-(bottom-24)) <= 1 and abs(end-bottom) <= 1 and end-start == len(pixels),
             "Stripe scale or elevation changed")
        starts.append(start)
        ends.append(end)
    need(calibrated(starts, ends), "Stripe pitch changed")
    return starts, ends


def light_band(image):
    """Count continuous backlit rows across the central 19.67 mm above the pad.

    This reads the image without looking at the axle or the recorded pose. Do
    not interpret a single antialiased row as evidence of physical clearance.
    """
    import numpy as np
    need(image.shape == (960, 1536, 3), "Uncalibrated tire crop")
    center = image[800:872, 650:886].mean(axis=2)
    through = (center > 148).mean(axis=1) >= .97
    need(not through[0] and not through[67:].any(), "Outside the pad search region")
    rows = np.flatnonzero(through[:64])
    need(not len(rows) or rows[0] == 64-len(rows), "Discontinuous backlight at the pad")
    return len(rows)


def check_band(rows, sample):
    # The mesh may deviate from the collision sphere. Each rendered silhouette
    # edge has a one-pixel budget, including sampling and antialiasing.
    predicted = max(0., sample["mesh_mm"]) * (lens.SIZE[1] / lens.HEIGHT)
    need(type(rows) is int and 0 <= rows < 64 and abs(rows-predicted) <= 2,
         "Visible gap does not match the rendered tread")


def verify_matrix(mat, eye, target):
    need(len(mat) == 4 and all(len(r) == 4 for r in mat), "Invalid camera matrix")
    def unit(r):
        return [t / math.hypot(*r) for t in r]

    back = unit([x-y for x, y in zip(eye, target)])
    right = unit([-back[1], back[0], 0.])
    up = [-back[2]*right[1], back[2]*right[0], back[0]*right[1]-back[1]*right[0]]
    basis = [right+[0], up+[0], back+[0], eye+[1]]
    need(all(math.dist(v, u) < 1e-8 for v, u in zip(mat, basis)), "Changed viewing angle")


def photo(row, plan, sample):
    tight = plan["view"] == "tire"
    size = lens.SIZE if tight else (1152, 1536)
    need((row["key"], row["seq"], row["view"], row["run"]) ==
         (plan["key"], sample["seq"], plan["view"], sample["run"]), "Wrong pose in frame")
    need((row["clock"], row["center_mm"], row["surface_mm"]) ==
         (sample["time"], sample["gap_mm"], sample["mesh_mm"]), "Different measured source")
    need(row["timeline"] == 0 and 0 <= row["camera_error"] < 1e-9 and 0 <= row["pose_error"] < 1e-9,
         "The optical stage must be stationary")
    need(row["projection"] == ("orthographic" if tight else "perspective") and tuple(row["size"]) == size
         and close(row["aperture"], plan["aperture"], 1e-5)
         and close(row["v_aperture"], plan["aperture"]*size[1]/size[0], 1e-5)
         and close(row["lens"], plan["focal"], 1e-5), "Unregistered lens")
    cfg = row["settings"]
    need(cfg["rendermode"] == "PathTracing" and cfg["pathtracing/totalSpp"] == plan["samples"] >= 96
         and not cfg["post/motionblur/enabled"] and not cfg["post/dof/enabled"], "Wrong optical sampling")
    pose = sample if tight else plan
    verify_matrix(row["camera"], pose["eye"], pose["aim"])


def exposure(tape, capture, prefix):
    from PIL import Image
    import numpy as np
    claim = read(capture/"manifest.json")
    equipment(tape, claim)
    sets = []
    for plan in lens.program(prefix):
        folder = capture/plan["id"]
        need(read(folder/"plan.json") == plan, "Different camera plan")
        photos = []
        for sample in tape["jobs"][plan["key"]]["frames"]:
            n = sample["seq"]
            path = folder/f"{n:03d}.png"
            row = read(path.with_suffix(".json"))
            photo(row, plan, sample)
            need(file_sha(path) == row["sha256"], "Changed image")
            with Image.open(path) as im:
                need(im.format == "PNG" and im.mode == "RGB" and tuple(row["size"]) == im.size, "Changed size")
                pixels = np.asarray(im)
            mu, sd = float(pixels.mean()), float(pixels.std())
            need(15 < mu < 232 and sd > 15 and close(mu, row["mean"], .0001)
                 and close(sd, row["sd"], .0001), "Bad image")
            stripes = list(gauge(pixels)) if plan["view"] == "tire" else None
            band = light_band(pixels) if stripes else None
            photos.append(dict(seq=n, image=row["sha256"], record=file_sha(path.with_suffix(".json")),
                               mean=row["mean"], gauge=stripes, backlit_rows=band))
        sets.append(dict(plan=plan, photos=photos))
    return dict(schema="lw-tire-exposures/1", equipment=claim, groups=sets)


def ledger(tape, roll):
    need(roll["schema"] == "lw-tire-exposures/1" and len(roll["groups"]) == 4, "Missing exposure group")
    equipment(tape, roll["equipment"])
    images, records = set(), set()
    ticks = 0
    for item, plan in zip(roll["groups"], lens.program("film"), strict=True):
        need(item["plan"] == plan, "Camera sequence")
        for p, frame in zip(item["photos"], tape["jobs"][plan["key"]]["frames"], strict=True):
            need(p["seq"] == frame["seq"] and digest(p["image"]) and digest(p["record"])
                 and 15 < p["mean"] < 232, "Missing time or image")
            images.add(p["image"])
            records.add(p["record"])
            if plan["view"] == "tire":
                check_band(p["backlit_rows"], frame)
                starts, ends = p["gauge"]
                need(calibrated(starts, ends), "Calibration target")
                ticks += len(starts)
            else:
                need(p["gauge"] is None and p["backlit_rows"] is None, "Gauge should be hidden on the full rig")
    need(ticks == 736, "Stripe count")
    need(len(images) == len(records) == 184, "Repeated exposure or pose receipt")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--scene", type=Path)
    cli.add_argument("--captures", type=Path)
    cli.add_argument("--write", type=Path)
    cli.add_argument("--motion-only", action="store_true")
    args = cli.parse_args()
    need(not args.write or (args.captures and not args.motion_only), "Captures required")
    tape = review_motion(args.scene)
    print("PASS 92 poses with independent pallet, carton, hub position and tread")
    if not args.motion_only:
        file = lens.FOLDER/"exposures.json"
        record = exposure(tape, args.captures, "film") if args.captures else read(file)
        ledger(tape, record)
        if args.write:
            with args.write.open("x", encoding="utf-8", newline="\n") as f:
                json.dump(record, f, indent=2, allow_nan=False)
                f.write("\n")
        else:
            need(record == read(file), "Wrong receipt")
        print("PASS 184 optical frames, 736 ruler marks, 92 tread-to-pad silhouette checks")


if __name__ == "__main__":
    main()
