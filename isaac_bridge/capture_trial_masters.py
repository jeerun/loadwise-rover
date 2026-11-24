"""Photograph all released studio trial poses in UHD using the original optics and lighting."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from isaac_bridge.capture_review_master import ensure_room
from isaac_bridge.check_atlas import contact_sheet
from isaac_bridge.resources import ResourceSamples
from isaac_bridge.studio_atlas import presentation_hash, sha, stage_frame, verify

ARCHIVE = ROOT / "results/vehicle-atlas"
SIZE = (3840, 2160)
MAX_RGB_MAE = 16.


def checked_frame(path, hd):
    data, physics = verify(path)
    actual = sha(path)
    if actual != hd["evaluated_frame_sha256"] and presentation_hash(data) != hd["presentation_sha256"]:
        raise ValueError(f"Evaluated scene or optics have changed for {path.name}")
    if (data["run"] != hd["run"] or physics != hd["physical"] or data["inputs"] != hd["inputs"]
            or sha(ARCHIVE / hd["file"]) != hd["sha256"]):
        raise ValueError(f"Archived source, pose, session or photograph changed for {path.name}")
    return data, physics, actual


def draw(app, data, tex, jpg, hd):
    import carb
    import numpy as np
    import omni.replicator.core as rep
    import omni.timeline
    import omni.usd
    from PIL import Image
    from isaac_bridge.stockroom_finish import apply_stockroom_finish

    context = omni.usd.get_context()
    context.new_stage()
    timeline = omni.timeline.get_timeline_interface()
    timeline.pause()
    timeline.commit()
    triangles = stage_frame(context.get_stage(), data, tex)
    if triangles != hd["triangles"]:
        raise ValueError(f"Changed triangle count in case {hd['index']}")
    surface_witness = apply_stockroom_finish(context.get_stage(), tex / "stockroom")
    cfg = carb.settings.get_settings()
    for key, value in {"post/tonemap/op": 4, "post/tonemap/filmIso": 200., "post/tonemap/whitepoint": 6400.,
                       "post/motionblur/enabled": False, "post/dof/enabled": False, "post/aa/op": 0,
                       "pathtracing/totalSpp": 64, "pathtracing/spp": 8, "pathtracing/maxBounces": 5,
                       "pathtracing/optixDenoiser/enabled": True}.items():
        cfg.set("/rtx/" + key, value)
    product = rep.create.render_product("/World/Capture", SIZE)
    rgb = rep.AnnotatorRegistry.get_annotator("rgb")
    rgb.attach([product])
    try:
        for _ in range(16):
            app.update()
        cfg.set("/rtx/rendermode", "PathTracing")
        app.update()
        with Image.open(ARCHIVE / hd["file"]) as original:
            reference = np.array(original.resize((160, 90), Image.Resampling.BOX), dtype=float)
        # An initial render can precede a large scene's material compilation. Reacquire once if needed.
        for _ in range(2):
            rep.orchestrator.step(rt_subframes=8, delta_time=0., wait_for_render=True)
            pixels = np.ascontiguousarray(np.asarray(rgb.get_data())[:, :, :3])
            if (pixels.shape != (2160, 3840, 3) or pixels.dtype != np.uint8 or timeline.is_playing()
                    or cfg.get("/rtx/rendermode") != "PathTracing"):
                raise ValueError(f"Unexpected renderer, raster or clock in case {hd['index']}")
            photo = Image.fromarray(pixels)
            observed = np.array(photo.resize((160, 90), Image.Resampling.BOX), dtype=float)
            mae = float(abs(reference - observed).mean())
            if mae <= MAX_RGB_MAE and 12 < observed.mean() < 233 and observed.std() > 14:
                photo.save(jpg, quality=96, subsampling=0)
                return mae, surface_witness
        failure = jpg.parent / "failures"
        failure.mkdir(exist_ok=True)
        rejected = failure / jpg.name
        photo.save(rejected, quality=96, subsampling=0)
        evidence = {"index": hd["index"], "run": hd["run"], "time_sim_s": hd["time_sim_s"], "file": rejected.name,
                    "sha256": sha(rejected), "hd_image_sha256": hd["sha256"], "observed_rgb_mae": float(mae),
                    "max_rgb_mae": MAX_RGB_MAE, "mean_rgb": float(observed.mean()), "std_rgb": float(observed.std())}
        rejected.with_suffix(".json").write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf8", newline="\n")
        raise ValueError(f"UHD image differs from the reference for case {hd['index']} (RGB MAE {mae:.2f})")
    finally:
        rgb.detach([product])
        product.destroy()


def checkpoint(folder, result):
    temp = folder / "atlas-progress.tmp"
    temp.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf8", newline="\n")
    temp.replace(folder / "atlas-progress.json")


def observed_assembly(stage):
    """Hash the original measured display geometry and camera, independently of the added facility finish."""
    import numpy as np
    from pxr import UsdGeom
    fingerprint = hashlib.sha256()
    cache = UsdGeom.XformCache()
    count = 0
    for prim in stage.GetPrimAtPath("/World/Frame").GetChildren():
        mesh = UsdGeom.Mesh(prim)
        if not mesh:
            raise ValueError(f"Unexpected archived vehicle/environment link type at {prim.GetPath()}")
        fingerprint.update(str(prim.GetPath()).encode())
        for array, dtype in ((mesh.GetPointsAttr().Get(), "<f4"), (mesh.GetNormalsAttr().Get(), "<f4"),
                             (mesh.GetFaceVertexCountsAttr().Get(), "<i4"), (mesh.GetFaceVertexIndicesAttr().Get(), "<i4"),
                             (cache.GetLocalToWorldTransform(prim), "<f8")):
            values = np.ascontiguousarray(array, dtype=dtype)
            fingerprint.update(np.asarray(values.shape, dtype="<i8").tobytes())
            fingerprint.update(values.tobytes())
        count += 1
    camera = UsdGeom.Camera(stage.GetPrimAtPath("/World/Capture"))
    optics = [camera.GetFocalLengthAttr().Get(), camera.GetHorizontalApertureAttr().Get(),
              camera.GetVerticalApertureAttr().Get(), *camera.GetClippingRangeAttr().Get()]
    fingerprint.update(np.asarray(optics, dtype="<f8").tobytes())
    fingerprint.update(np.asarray(cache.GetLocalToWorldTransform(camera.GetPrim()), dtype="<f8").tobytes())
    if not count:
        raise ValueError("Missing archived frame geometry")
    return fingerprint.hexdigest(), count


def check_finish(frames, shots, dest):
    import tempfile
    import numpy as np
    from pxr import Usd, UsdGeom
    from isaac_bridge.industrial_gallery import textures
    from isaac_bridge.stockroom_finish import apply_stockroom_finish
    cases = []
    def rack_placements(stage):
        digest = hashlib.sha256()
        for row in ("NorthRow", "SouthRow"):
            path = "/World/IndustrialHall/" + row + "/Components"
            rig = UsdGeom.PointInstancer.Get(stage, path)
            for attr in (rig.GetPositionsAttr(), rig.GetScalesAttr(), rig.GetOrientationsAttr()):
                digest.update(np.ascontiguousarray(attr.Get()).tobytes())
        return digest.hexdigest()

    with tempfile.TemporaryDirectory(prefix="loadwise-stockroom-") as temporary:
        tex = textures(Path(temporary))
        for hd in shots:
            stage = Usd.Stage.CreateInMemory()
            data, _, _ = checked_frame(frames / f"{hd['index']:02}.json", hd)
            if stage_frame(stage, data, tex) != hd["triangles"]:
                raise ValueError(f"Unexpected geometry before applying the finish: case {hd['index']}")
            before, meshes = observed_assembly(stage)
            placements = rack_placements(stage)
            witness = apply_stockroom_finish(stage, tex / "stockroom")
            after, _ = observed_assembly(stage)
            if before != after or placements != rack_placements(stage):
                raise ValueError(f"Warehouse finish moved source geometry, rack placements or the camera in case {hd['index']}")
            cases.append({"index": hd["index"], "run": hd["run"], "frame_camera_sha256": before,
                          "rack_placements_sha256": placements, "frozen_meshes": meshes, "stockroom_finish": witness})
    report = {"schema": "loadwise-stockroom-scene-check/1", "status": "PASS", "usd_version": list(Usd.GetVersion()),
              "shots": cases, "hd_atlas_sha256": sha(ARCHIVE / "atlas.json")}
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf8", newline="\n")
    print(f"Matched original display geometry and camera before/after the stockroom finish in {len(cases)} scenes.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--frames", type=Path, default=ROOT / "build/final-studio-frames")
    parser.add_argument("--out", type=Path, default=ROOT / "build/master-4k/trials-uhd")
    parser.add_argument("--plan", action="store_true", help="Verify original geometry and physical pose for all 30 trials.")
    parser.add_argument("--check-finish", type=Path, metavar="REPORT", help="Build and validate the optical finish on CPU USD.")
    parser.add_argument("--resume", action="store_true", help="Reuse matching completed shots from an interrupted capture.")
    args = parser.parse_args()
    hd_manifest = ARCHIVE / "atlas.json"
    shots = json.loads(hd_manifest.read_bytes())["shots"]
    if [s["index"] for s in shots] != list(range(30)):
        raise ValueError("The released trial set has changed")
    missing = [s['file'].replace('.jpg', '.json') for s in shots if not (args.frames / f"{s['index']:02}.json").is_file()]
    if missing:
        parser.error(f"Missing {len(missing)} evaluated trial inputs in {args.frames} (first: {missing[0]}). "
                     "Rebuild the geometry page and run operator_ui/capture_studio_sources.mjs as documented in "
                     "results/vehicle-atlas/README.md, or select that frame directory with --frames.")
    for shot in shots:
        checked_frame(args.frames / f"{shot['index']:02}.json", shot)
    if args.check_finish:
        check_finish(args.frames, shots, args.check_finish)
        return
    if args.plan:
        print(f"Matched {len(shots)} HD scenes and poses across {len({s['family'] for s in shots})} trial families.")
        return
    out = args.out.resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    lock = out.parent / ".capture.lock"
    with lock.open("x", encoding="utf8") as handle:
        handle.write(f"pid={os.getpid()} package={out.name}\n")
    try:
        ensure_room(out.parent, 650_000_000)
        out.mkdir(exist_ok=args.resume)
        if (out / "atlas.json").exists():
            raise FileExistsError(f"Completed atlas already exists in {out}")
        from isaacsim import SimulationApp
        app = SimulationApp({"headless": True, "width": 640, "height": 360, "disable_viewport_updates": True,
                             "multi_gpu": False, "renderer": "PathTracing", "fast_shutdown": False})
        meter = ResourceSamples()
        try:
            import omni.replicator.core as rep
            from isaac_bridge.industrial_gallery import textures
            from isaac_bridge.render_replay import properties
            rep.orchestrator.set_capture_on_play(False)
            tex = textures(out / "textures")
            scripts = ("capture_trial_masters.py", "capture_review_master.py", "studio_atlas.py", "stockroom_finish.py", "industrial_gallery.py",
                       "industrial_racks.py", "finish.py", "resources.py", "check_atlas.py", "render_replay.py")
            source_dir = out / "source"
            source_dir.mkdir(exist_ok=args.resume)
            hashes = {}
            for name in scripts:
                payload = (ROOT / "isaac_bridge" / name).read_bytes().replace(b"\r\n", b"\n")
                saved = source_dir / name
                if saved.exists() and saved.read_bytes() != payload:
                    raise ValueError(f"Capture source has changed since the interrupted attempt: {name}")
                if not saved.exists():
                    saved.write_bytes(payload)
                hashes[name] = hashlib.sha256(payload).hexdigest()
            result = {"schema": "loadwise-uhd-atlas/1", "mode": "RECORDED REPLAY", "renderer": "Isaac Sim 6.2.0",
                      "render_mode": "PathTracing", "dimensions": list(SIZE), "samples_requested": 64,
                      "hd_atlas_sha256": sha(hd_manifest), "device": properties(), "max_rgb_mae": MAX_RGB_MAE,
                      "source_revision": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
                      "render_sources_sha256_lf": hashes, "shots": []}
            if args.resume:
                prior = json.loads((out / "atlas-progress.json").read_bytes())
                for key in ("dimensions", "render_mode", "samples_requested", "hd_atlas_sha256", "render_sources_sha256_lf"):
                    if prior[key] != result[key]:
                        raise ValueError(f"Capture settings changed since the interrupted attempt: {key}")
                for i, shot in enumerate(prior["shots"]):
                    if (shot["index"] != i or shot["file"] != shots[i]["file"]
                            or sha(out / shot["file"]) != shot["sha256"] or shots[i]["sha256"] != shot["hd_image_sha256"]):
                        raise ValueError(f"Prior capture cannot be matched for case {i}")
                result["shots"] = prior["shots"]
            else:
                checkpoint(out, result)
            started = time.monotonic()
            for hd in shots[len(result["shots"]):]:
                then = time.monotonic()
                path = args.frames / f"{hd['index']:02}.json"
                data, physical, evaluated = checked_frame(path, hd)
                ensure_room(out.parent, 18_000_000)
                jpg = out / hd["file"]
                mae, surface_witness = draw(app, data, tex, jpg, hd)
                shot = {k: hd[k] for k in ("index", "file", "run", "title", "family", "time_sim_s", "directory", "inputs",
                                           "frame", "camera", "eye_m", "target_m", "vertical_fov_deg", "presentation_sha256", "triangles")}
                shot.update(sha256=sha(jpg), bytes=jpg.stat().st_size, physical=physical, evaluated_frame_sha256=evaluated,
                            hd_evaluated_frame_sha256=hd["evaluated_frame_sha256"], hd_image_sha256=hd["sha256"],
                            stockroom_finish=surface_witness,
                            source_page_sha256=data["source_page_sha256"], rgb_mae_vs_hd=round(mae, 5),
                            elapsed_wall_s=round(time.monotonic() - then, 3))
                result["shots"].append(shot)
                checkpoint(out, result)
                print(f"{hd['index']+1}/30 {hd['title']}   {mae:.2f} RGB levels   {shot['elapsed_wall_s']:.2f} s", flush=True)
            sheet = out / "contact-sheet.jpg"
            contact_sheet(out, result, sheet)
            result["contact_sheet"] = {"file": sheet.name, "bytes": sheet.stat().st_size, "sha256": sha(sheet)}
            result["total_wall_s"] = round(time.monotonic() - started, 3)
        finally:
            resources = meter.finish()
            app.close()
        result["resources"] = resources
        (out / "atlas.json").write_text(json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf8", newline="\n")
        (out / "atlas-progress.json").unlink()
    finally:
        lock.unlink()


if __name__ == "__main__":
    main()
