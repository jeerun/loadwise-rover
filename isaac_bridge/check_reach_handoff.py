"""Compare a private optical pass to exported motion and the browser receipt."""
import argparse
from hashlib import sha256
from itertools import groupby
import json
import math
from pathlib import Path

from isaac_bridge.capture_reach_handoff import ROOT, SOURCES, load, save, sha
from isaac_bridge.reach_cameras import plans

RECEIPT = ROOT / "results/web-sweep/reach-balance/local/delivery.json"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def camera(shot, matrix):
    """USD camera in world coordinates, looking along its negative Z axis."""
    eye, target = shot["eye"], shot["target"]
    backward = [(a-b)/math.dist(eye, target) for a, b in zip(eye, target, strict=True)]
    x, y, z = backward
    radius = math.hypot(x, y)
    right = [-y/radius, x/radius, 0.]
    up = [-z*x/radius, -z*y/radius, radius]
    rows = [right+[0.], up+[0.], backward+[0.], eye+[1.]]
    require(all(math.dist(a, b) < 1e-9 for a, b in zip(rows, matrix, strict=True)),
            f"Wrong camera at {shot['frame']}")


def custody(track):
    ticket = json.loads(RECEIPT.read_bytes())
    frames = track["frames"]
    item = ticket["unit_id"]
    require(track["item"] == item and ticket["owner"] == "West receiving", "Wrong delivery")
    events = [e["time_s"] for e in ticket["events"]]
    chains = [(key, len(list(rows))) for key, rows in groupby(frames, lambda f: f["owner"])]
    require(chains == [(item, 34), ("F-RT", 620), ("PT1", 126)], "Unexpected custody intervals")
    for f in frames:
        t, cart = f["clock"], f["cart"]
        pick, seat = events[1] <= t, events[3] <= t
        require(f["owner"] == ("PT1" if seat else "F-RT" if pick else item)
                and (pick and not seat) == cart["on_forks"] and f["clear"] == (t >= events[4]),
                f"Support or release differs at {t}")
        require(abs(cart["mast_m"]-f["poses"]["fork"][2]) < 1e-8, f"Fork level differs at {t}")
        pivot = cart["vehicle_heading_rad"]
        for key, angle in [("base", pivot), ("package", cart["cargo_yaw_rad"])]:
            q = f["poses"][key][3:]
            dot = q[2]*math.sin(angle/2)+q[3]*math.cos(angle/2)
            require(abs(abs(dot)-1) < 1e-8, f"Wrong {key} orientation at {t}")
        if f["phase"] in ("cross", "turn", "approach"):
            require(t >= events[2] and cart["mast_m"] == ticket["travel_mast_m"],
                    "Travel or turn before lowering")
        if seat:
            require(cart["cargo_center_xyz_m"] == frames[-1]["cart"]["cargo_center_xyz_m"]
                    and f["feeder"]["carrying_id"] == item, "Stack moved before release")
    return dict(chains=chains, clock_span_s=[frames[0]["clock"], frames[-1]["clock"]],
                pickup_s=events[1], low_s=events[2], on_carrier_s=events[3], clear_s=events[4])


def check(bundle, source, out, mode, label):
    model, track = load(bundle, source)
    manifest = json.loads((out / "manifest.json").read_bytes())
    require(manifest["scene"] == track["scene"] and manifest["track"] == sha(source / "track.json.gz")
            and manifest["exporter"] == model["exporter"] and manifest["inputs"] == model["inputs"]
            and manifest["equipment"] == model["links"] and manifest["timeline"] == 0
            and manifest["scripts"] == {s: sha(ROOT/s) for s in SOURCES}, "Wrong optical pass")
    result = dict(schema="loadwise-reach-capture/1", scope=manifest["scope"], mode=mode,
                  manifest=sha(out/"manifest.json"), track=manifest["track"], scene=manifest["scene"],
                  camera_script=sha(Path(__file__).with_name("reach_cameras.py")), ticket=sha(RECEIPT),
                  motion=custody(track), shots={}, images=[])
    digests = set()
    for setup in plans(mode, label=label):
        folder = out / setup["id"]
        require(json.loads((folder/"plan.json").read_bytes()) == setup, "Incorrect exposure list")
        require(sorted(p.name for p in folder.glob("*.jpg")) ==
                [f"{shot['frame']:04d}.jpg" for shot in setup["shots"]], f"Incomplete {folder.name}")
        result["shots"][folder.name] = sha(folder/"plan.json")
        for shot in setup["shots"]:
            n = shot["frame"]
            data = track["frames"][n]
            pic = folder / f"{n:04d}.jpg"
            reading = json.loads(pic.with_suffix(".json").read_bytes())
            require(reading["frame"] == n and all(reading[x] == data[x] for x in ("clock", "owner", "phase"))
                    and reading["timeline"] == 0 and reading["pose_error"] < 1e-9, f"Clock or pose at {n}")
            camera(shot, reading["camera"])
            params = reading["settings"]
            require(reading["actual_renderer"] == params["rendermode"] == setup["renderer"]
                    and params["pathtracing/totalSpp"] == setup["samples"]
                    and params["post/tonemap/filmIso"] == setup["iso"], f"Renderer at {n}")
            digest = sha(pic)
            require(digest == reading["sha256"] and digest not in digests, f"Changed or repeated frame {n}")
            digests.add(digest)
            result["images"].append([n, data["clock"], digest])
    if mode == "film":
        require([entry[0] for entry in result["images"]] == list(range(780)), "Shutter discontinuity")
    result["ordered_sha256"] = sha256(b"".join(bytes.fromhex(row[2]) for row in result["images"])).hexdigest()
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("bundle", "source", "out"):
        parser.add_argument(arg, type=lambda s: Path(s).resolve())
    parser.add_argument("mode", choices=["gallery", "proof", "film"])
    parser.add_argument("--label", default="")
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    result = check(args.bundle, args.source, args.out, args.mode, args.label)
    if args.report:
        save(args.report, result)
    print("PASS", args.mode, len(result["images"]), result["ordered_sha256"], result["motion"])
