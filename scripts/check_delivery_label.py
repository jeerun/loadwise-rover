"""Measure carton print detail from real pixels, fixed geometry and the source texture.

Regeneration uses NumPy and Pillow. Verification of the recorded measurements
needs only Python and the checked-in delivery, capture and exposure records.
"""
import argparse
import base64
from hashlib import sha256
from io import BytesIO
import json
import math
from pathlib import Path

from isaac_bridge import capture_reach_print as capture
from isaac_bridge.delivery_cameras import plans
from isaac_bridge.reach_delivery import ROOT, require, sha, studio

FOLDER = ROOT/"results/web-sweep/reach-balance/delivery"
REPORT = FOLDER/"print.json"
# Outward face in view. Skip the edge-on part and the opposite side.
SIGNED = tuple(range(1508, 1543))+tuple(range(1636, 2013))
FIELDS = ["frame", "original_jpg", "original_correlation", "original_sd", "selected_correlation", "selected_sd"]
SCOPE = ("Projected grayscale samples inside the F-N2-L3-B5 address panel on the carrier route. "
         "An image check only. No barcode or printed-character recognition.")


def reference(scene):
    """Read the active panel from the atlas, checking the actual UV allocation."""
    import numpy as np
    from PIL import Image

    (item,) = (v for v in scene["instances"] if v[0] == "reach/package" and v[2] == 233)
    raw = base64.b64decode(scene["materials"][item[2]]["map"], validate=True)
    atlas = np.asarray(Image.open(BytesIO(raw)).convert("L"))
    studio.decode(scene, np)
    mesh = scene["geometry"][item[1]]
    ix = np.asarray(mesh["i"]).ravel()
    t = np.asarray(item[3]).reshape(4, 4)
    xyz = mesh["p"].reshape(-1, 3)[ix] @ t[:3, :3]+t[3, :3]
    uv = np.asarray(mesh["uv"]).reshape(-1, 2)[ix]
    ends = xyz[:, [0, 2]]
    require(atlas.shape == (2048, 2048) and len(ix) == 6
            and np.abs(xyz[:, 1]+.397).max() < 1e-6
            and np.abs(np.abs(ends)-[.34, .245]).max() < 1e-6
            and np.abs(uv*2048-np.where(ends > 0, [1023, 255], [513, 1])).max() < .001,
            "Check the selected label geometry and UVs")
    x, z = np.meshgrid(np.linspace(-.008, .274, 225), np.linspace(.105, -.074, 121))
    u = 513+(.34+x)/.68*510
    v = 2047-(.245+z)/.49*254
    return x, z, atlas[v.astype(int), u.astype(int)]


def measure(file, pose, lens, reference_patch):
    """Project the shipping label using each frame's cargo yaw and camera basis."""
    import numpy as np
    from PIL import Image

    x, z, ref = reference_patch
    c, s = math.cos(pose["cargo_yaw_rad"]), math.sin(pose["cargo_yaw_rad"])
    m = np.array(lens["camera"])
    origin = np.array(pose["cargo_center_xyz_m"])+[s*.397, -c*.397, 0]
    rel = np.stack([c*x, s*x, z], axis=-1)+(origin-m[3, :3])
    camera = rel @ m[:3, :3].T
    with Image.open(file) as img:
        w, h = img.size
        require((w, h) == (3840, 2160) and camera[:, :, 2].max() < -.025
                and (m[3, :3]-origin) @ [s, -c, 0] > 0, f"Label behind camera or turned away at {file.name}")
        pix = camera[:, :, :2]/-camera[:, :, 2, None]*(w*lens["mm"]/36)*[1, -1]+[w/2, h/2]
        require(pix.min() >= 0 and (pix < [w, h]).all(), "Panel outside image")
        u, v = np.moveaxis(pix.astype(int), -1, 0)
        x0, y0 = u.min(), v.min()
        luma = np.asarray(img.crop((x0, y0, u.max()+1, v.max()+1)).convert("L"))
        patch = luma[v-y0, u-x0]
    sd = float(patch.std())
    coeff = float(np.corrcoef(patch.ravel(), ref.ravel())[0, 1]) if sd else 0.
    return round(coeff, 5), round(sd, 3)


def capture_rows(scene, first, stage, track, film):
    require(sha(scene) == track["scene"], "Wrong atlas source")
    patch = reference(studio.read(scene))
    replacement = plans(track, "film", "film_", capture.KEYS)
    require(studio.read(stage/"plan.json") == replacement
            and sha(stage/"manifest.json") == sha(first/"manifest.json") == film["manifest"],
            "Wrong replacement pass")
    rows = []
    for plan in replacement:
        key = plan["id"]
        for shot in plan["shots"]:
            n = shot["frame"]
            if n not in SIGNED:
                continue
            sample = [n]
            for path in (first, stage):
                pic = path/key/f"{n:04d}.jpg"
                info = studio.read(pic.with_suffix(".json"))
                require(info["frame"] == n and sha(pic) == info["sha256"], "Unregistered parcel image")
                if path == first:
                    sample.append(info["sha256"])
                    reference_lens = info
                else:
                    require(film["frames"][n][2] == info["sha256"] and all(
                        info[k] == reference_lens[k] for k in ("camera", "mm", "clock", "owner", "phase", "settings")),
                        f"Camera or phase changed at frame {n}")
                sample += list(measure(pic, track["frames"][n]["cart"], info, patch))
            rows.append(sample)
    return dict(schema="loadwise-pt1-print/1", source=studio.read(stage/"print-source.json"), scope=SCOPE,
                frames=film["ordered_sha256"], columns=FIELDS, samples=rows)

def quality(samples):
    require(tuple(row[0] for row in samples) == SIGNED and all(len(r) == len(FIELDS) for r in samples),
            "Missing, reordered or repeated label readings")
    for n, digest, r0, sd0, r1, sd1 in samples:
        require(len(digest) == 64 and all(c in "0123456789abcdef" for c in digest), "Missing original digest")
        require(-1 <= r0 <= 1 and 0 <= sd0 <= 128 and .60 <= r1 <= 1 and 15 <= sd1 <= 128,
                f"Inspect the printed address at frame {n} ({r1}, {sd1})")
    return dict(inspected=len(samples), original_below=sum(r[2] < .60 or r[3] < 15 for r in samples),
                selected_min_correlation=min(r[4] for r in samples), selected_min_sd=min(r[5] for r in samples))


def verify(report, track, film):
    selected = plans(track, "film", "film_", capture.KEYS)
    plan_sha = sha256((json.dumps(selected, indent=2, allow_nan=False)+"\n").encode("utf-8")).hexdigest()
    inherited = [p["id"] for p in plans(track, "film", "film_") if p not in selected]
    expected = dict(schema="loadwise-pt1-label/1", capture=sha(Path(capture.__file__)),
                    manifest=film["manifest"], plan=plan_sha, setting=capture.STREAMING, before=False, after=False,
                    reshoot=[p["id"] for p in selected], inherited=inherited, probe=False,
                    frames=sum(len(p["shots"]) for p in selected))
    require(report["schema"] == "loadwise-pt1-print/1" and report["columns"] == FIELDS and report["scope"] == SCOPE
            and report["frames"] == film["ordered_sha256"] and report["source"] == expected
            and film["track"] == sha(FOLDER/"delivery.json.gz") and film["mode"] == "film",
            "Wrong label plate, lens or streaming configuration")
    return quality(report["samples"])


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--measure", nargs=3, type=Path, metavar=("SCENE", "ORIGINAL", "SELECTED"))
    cli.add_argument("--film", type=Path, help="Receipt for an independently verified new render")
    cli.add_argument("--write", type=Path)
    args = cli.parse_args()
    if bool(args.write) != bool(args.measure):
        cli.error("Use --measure and --write together")
    if args.film and not args.measure:
        cli.error("Use --film only with a new measurement")
    track, film = studio.read(FOLDER/"delivery.json.gz"), studio.read(args.film or FOLDER/"film.json")
    report = capture_rows(*args.measure, track, film) if args.measure else studio.read(REPORT)
    stats = verify(report, track, film)
    if args.write:
        with args.write.open("x", encoding="utf8", newline="\n") as output:
            output.write(json.dumps(report, allow_nan=False, separators=(",", ":"))+"\n")
    print("PASS PT1 label", stats)


if __name__ == "__main__":
    main()
