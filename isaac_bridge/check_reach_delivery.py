"""Audit surveyed sight lines and the two licensed optical passes independently."""
import argparse

from hashlib import sha256
import math
from pathlib import Path

from isaac_bridge.capture_reach_delivery import BASE, GEOMETRY, SCOPE, SCRIPTS, save, sha, studio
from isaac_bridge.check_reach_handoff import camera, check as verify_transfer, require
from isaac_bridge.delivery_cameras import plans
from isaac_bridge.reach_delivery import NEW, OVERLAP, SHOTS, resolve


def targets(n, f):
    """Two points per frame, plus the top box when the whole mast is in view."""
    cart, feed = f["cart"], f["feeder"]
    if n >= OVERLAP.stop:
        a = feed["yaw_rad"]
        return [cart["cargo_center_xyz_m"], [feed["x_m"]-.6*math.cos(a), feed["y_m"]-.6*math.sin(a), .56]]
    x, y = cart["vehicle_xy_m"]
    forks = [x, y+.28, cart["mast_m"]]
    body = [x, y, .32]
    if n < 246:
        return [forks, body]
    return [forks, cart["cargo_center_xyz_m"]]+([body] if n < 355 else [])


def sightlines(scene, track):
    """Finite segment to triangle intersections with the exported static hall.

    Deliberately excludes the vehicles, the carton, moving pallets and optical
    ceiling. These points do not certify the whole silhouette or driving path.
    """
    import numpy as np
    studio.decode(scene, np)
    objects, minima, maxima = [], [], []
    for name, idx, _, pose in scene["instances"]:
        if name != "hall":
            continue
        geo = scene["geometry"][idx]
        m = np.asarray(pose).reshape(4, 4)
        vertices = geo["p"].reshape(-1, 3) @ m[:3, :3]+m[3, :3]
        objects.append((vertices, geo["i"].reshape(-1, 3)))
        minima.append(vertices.min(axis=0))
        maxima.append(vertices.max(axis=0))
    lo, hi = np.asarray(minima), np.asarray(maxima)

    def test(eye, target, frame):
        ray = target-eye
        first, last = (lo-eye)/(ray+1e-12), (hi-eye)/(ray+1e-12)
        enter = np.maximum(np.minimum(first, last).max(axis=1), 0)
        exit_ = np.minimum(np.maximum(first, last).min(axis=1), 1.)
        for i in np.flatnonzero(exit_ >= enter):
            points, indices = objects[i]
            tri = points[indices]
            a, b = tri[:, 1]-tri[:, 0], tri[:, 2]-tri[:, 0]
            cross = np.cross(ray, b)
            determinant = np.einsum("ij,ij->i", a, cross)
            faces = np.abs(determinant) > 1e-12
            rel = eye-tri[:, 0]
            inv = 1/np.where(faces, determinant, 1)
            u = inv*np.einsum("ij,ij->i", rel, cross)
            perp = np.cross(rel, a)
            v = inv*(perp @ ray)
            t = inv*np.einsum("ij,ij->i", b, perp)
            hit = faces & (u >= -1e-8) & (v >= -1e-8) & (u+v <= 1.00000001) & (t > 0) & (t < 1)
            require(not hit.any(), f"Hall instance {i} hides aim point at frame {frame}")

    count, peak = 0, 0.
    lenses = plans(track, "film")
    for lens in lenses:
        for ray in lens["shots"]:
            n = ray["frame"]
            eye = np.asarray(ray["eye"])
            front = np.asarray(ray["target"])-eye
            front /= np.linalg.norm(front)
            right = np.cross(front, [0., 0., 1.])
            right /= np.linalg.norm(right)
            up = np.cross(right, front)
            for point in targets(n, track["frames"][n]):
                aim = np.asarray(point)
                rel = aim-eye
                depth = rel @ front
                require(.025 < depth < 370, f"Aim outside clip range at {n}")
                fraction = ray["mm"]*max(abs(rel @ right)/18, abs(rel @ up)/10.125)/depth
                require(fraction < .8, f"Aim near frame edge at {n}")
                peak = max(peak, float(fraction))
                test(eye, aim, n)
                count += 1
    return dict(static_instances=len(objects), segments=count, blocked=0, setups=len(lenses),
                peak_fraction=round(peak, 8), scope="Static hall to selected subject points only")


def audit(stage, source, model, track, timing, names, mode, prefix, transfer):
    root = studio.read(stage/"manifest.json")
    require(root["schema"] == "loadwise-pt1-optical/1" and root["scope"] == SCOPE
            and root["scene"] == track["scene"] and root["track"] == sha(source)
            and root["timing"] == timing and root["links"] == names and root["geometry"] == sha(GEOMETRY)
            and root["sources"] == {s: sha(BASE/s) for s in SCRIPTS}, "Incorrect delivery capture")
    checks = dict(schema="loadwise-delivery-check/1", manifest=sha(stage/"manifest.json"),
                  camera_sha256=sha(BASE/"isaac_bridge/delivery_cameras.py"), track=sha(source),
                  mode=mode, scope=root["scope"], continuity=timing, cameras={}, frames=[])
    photos = {}
    setup = plans(track, mode, prefix)
    for plan in setup:
        path = stage/plan["id"]
        require(studio.read(path/"plan.json") == plan, f"Different lens in {path}")
        checks["cameras"][plan["id"]] = sha(path/"plan.json")
        require(sorted(p.stem for p in path.glob("*.jpg")) == [f"{s['frame']:04d}" for s in plan["shots"]],
                f"Missing or rejected exposure in {path}")
        for shot in plan["shots"]:
            n = shot["frame"]
            f = track["frames"][n]
            pic = path/f"{n:04d}.jpg"
            data = studio.read(pic.with_suffix(".json"))
            params = data["settings"]
            require(n in NEW and n not in photos and data["frame"] == n and data["timeline"] == 0
                    and 0 <= data["pose_error"] < 1e-9 and data["sha256"] == sha(pic)
                    and all(data[k] == f[k] for k in ("clock", "phase", "owner")), f"Different frame {n}")
            camera(shot, data["camera"])
            require(abs(data["mm"]-shot["mm"]) < 1e-5 and params["rendermode"] == "PathTracing"
                    and params["pathtracing/totalSpp"] == plan["samples"]
                    and params["post/tonemap/filmIso"] == plan["iso"] and params["pathtracing/spp"] == 8
                    and params["post/aa/op"] == 0 and params["post/dof/enabled"] is False
                    and params["post/tonemap/op"] == 4 and params["post/tonemap/whitepoint"] == 6200.
                    and params["pathtracing/maxBounces"] == 7 and params["pathtracing/optixDenoiser/enabled"] is True
                    and params["post/motionblur/enabled"] is False and 30 < data["mean"] < 200
                    and data["stdev"] > 14 and data["maximum"] > 200, f"Exposure mismatch at {n}")
            photos[n] = data["sha256"]
    if mode == "film":
        require(transfer and len(transfer["images"]) == len(OVERLAP) and sorted(photos) == NEW,
                "Missing an end or the middle")
        for j, clock, digest in transfer["images"]:
            n = j+OVERLAP.start
            require(n in OVERLAP and abs(clock-track["frames"][n]["clock"]) < 1e-8, "Wrong handoff boundary")
            photos[n] = digest
        require(sorted(photos) == list(range(SHOTS)), "Missing active time")
        checks.update(middle=transfer["ordered_sha256"], sight=sightlines(model, track))
    require(len(set(photos.values())) == len(photos), "Repeated plate")
    checks["frames"] = [[n, track["frames"][n]["clock"], photos[n]] for n in sorted(photos)]
    checks["ordered_sha256"] = sha256(b"".join(bytes.fromhex(d) for n, t, d in checks["frames"])).hexdigest()
    return checks


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    for name in ("bundle", "take", "journey"):
        cli.add_argument(name, type=lambda s: Path(s).resolve())
    cli.add_argument("mode", choices=("sight", "proof", "gallery", "film"))
    cli.add_argument("--stage", type=Path)
    cli.add_argument("--middle", type=Path)
    cli.add_argument("--label", default="")
    cli.add_argument("--report", type=Path)
    args = cli.parse_args()
    model, track, timing, links = resolve(args.bundle, args.take, args.journey)
    if args.mode == "sight":
        result = dict(sight=sightlines(model, track), timing=timing)
        print("PASS", result)
    else:
        if args.stage is None or args.mode == "film" and args.middle is None:
            cli.error("Render audits require --stage. Add --middle for a film.")
        transfer = verify_transfer(args.bundle, args.take, args.middle, "film", "film_") if args.mode == "film" else None
        result = audit(args.stage, args.journey, model, track, timing, links, args.mode, args.label, transfer)
        print("PASS", args.mode, len(result["frames"]), result["ordered_sha256"])
    if args.report:
        save(args.report, result)


if __name__ == "__main__":
    main()
