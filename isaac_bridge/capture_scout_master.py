"""Render the measured loaded Scout fall, lever deployment, wheel catch and recovery in UHD."""
import argparse
import gzip
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from isaac_bridge.capture_review_master import BUDGET, FREE_RESERVE, MAX_PNG, ensure_room
from isaac_bridge.product_motion import prepare, rigid
from isaac_bridge.product_portraits import setup, sha
from isaac_bridge.studio_atlas import verify

SIZE = (3840, 2160)
FPS = 25
FIRST, LAST = 422, 514


def load_cut(source_path):
    source, _ = verify(source_path)
    result_dir = ROOT / "results" / source["directory"]
    native_path = result_dir.parent / "native.json"
    native = json.loads(native_path.read_bytes())
    released = json.loads((ROOT / "results/product-studio/motion/motion.json").read_bytes())
    if (not (source["caseIndex"] == 23 and source["run"] == native["session_id"] == released["run"]
             and native["status"] == "completed" and native["direction"] == "front"
             and native["guest_identity"]["system"] == "QNX" and sha(native_path) == released["native_receipt_sha256"])
            or source["inputs"] != released["inputs"] or sha(source_path) != released["source_frame_sha256"]):
        raise ValueError("The evaluated Scout and native session must match the archived 17.44 s assembly")
    for file, digest in source["inputs"].items():
        if digest != native["artifact_sha256"]["motion/" + file]:
            raise ValueError(f"Native session does not index the verified physical source {file}")
    with gzip.open(result_dir / "frames.ndjson.gz", "rt", encoding="utf8") as stream:
        raw = [json.loads(line) for line in stream]
    cut = [p for p in raw if FIRST - 1e-6 <= p["time_s"] * FPS <= LAST + 1e-6]
    if (len(cut) != LAST - FIRST + 1 or
            any(abs(row["time_s"] * FPS - FIRST - i) > 1e-6 or row["session_id"] != source["run"]
                or row["seq"] != cut[0]["seq"] + i for i, row in enumerate(cut)) or
            list(dict.fromkeys(row["phase"] for row in cut)) != ["transfer", "fall", "deploy", "wheel_catch", "recovered"]
            or abs(next(row["time_s"] for row in cut if row["phase"] == "recovered") - native["events"]["recovered_s"]) > 1e-6):
        raise ValueError("Recovery cut does not contain consecutive native observations and the confirmed upright transition")
    return source, result_dir, native, raw, cut


def frame_camera(stage, data, inverses, frames):
    import numpy as np
    from pxr import Gf, UsdGeom

    # Compute a single fixed view across the whole action from every moving link envelope.
    vertices = {}
    for part in data["instances"]:
        link = part["link"]
        positions = np.asarray(data["geometry"][part["geometry"]]["position"]).reshape(-1, 3)
        transform = np.asarray(part["matrix"]).reshape(4, 4) @ inverses[link]
        vertices.setdefault(link, []).append(positions @ transform[:3, :3] + transform[3, :3])
    boxes = {}
    for link, parts in vertices.items():
        points = np.concatenate(parts)
        low, high = points.min(axis=0), points.max(axis=0)
        boxes[link] = np.array([[x, y, z] for x in (low[0], high[0]) for y in (low[1], high[1])
                                for z in (low[2], high[2])])
    points = []
    for frame in frames:
        for link, box in boxes.items():
            pose = rigid(frame["poses"][frame["links"].index(link)])
            points.append(box @ pose[:3, :3] + pose[3, :3])
    points = np.concatenate(points)
    aim = (points.min(axis=0) + points.max(axis=0)) / 2
    view = np.array([.70, -1.2, .44])
    view /= np.linalg.norm(view)
    right = np.cross([0., 0., 1.], view)
    right /= np.linalg.norm(right)
    up = np.cross(view, right)
    local = points - aim
    half_y = math.tan(math.radians(13.))
    half_x = half_y * 16 / 9
    fit = np.max(local @ view + np.maximum(np.abs(local @ up) / half_y, np.abs(local @ right) / half_x))
    eye = aim + 1.085 * fit * view
    camera = UsdGeom.Camera(stage.GetPrimAtPath("/World/ProductCamera"))
    camera.GetOrderedXformOps()[0].Set(Gf.Matrix4d().SetLookAt(Gf.Vec3d(*eye), Gf.Vec3d(*aim),
                                                              Gf.Vec3d(0, 0, 1)).GetInverse())
    return {"eye_m": eye.tolist(), "aim_m": aim.tolist(), "field_of_view_vertical_deg": 26.,
            "links": sorted(boxes), "fit_samples": len(frames)}


def encode(out, ffmpeg, count):
    video = out / "Scout-Recovery-4K.mp4"
    subprocess.run([str(ffmpeg), "-v", "error", "-nostdin", "-n", "-framerate", str(FPS),
                    "-i", str(out / "frames/%04d.png"), "-frames:v", str(count), "-an", "-c:v", "libx264",
                    "-preset", "fast", "-crf", "16", "-maxrate", "80M", "-bufsize", "80M", "-fs", "120000000",
                    "-threads", "6", "-g", str(FPS), "-pix_fmt", "yuv420p",
                    "-movflags", "+faststart", str(video)], check=True)
    probe = ffmpeg.with_name("ffprobe" + ffmpeg.suffix)
    meta = json.loads(subprocess.check_output([str(probe), "-v", "error", "-count_frames", "-select_streams", "v:0",
                      "-show_entries", "stream=codec_name,width,height,nb_read_frames,r_frame_rate,duration,pix_fmt",
                      "-of", "json", str(video)]))["streams"][0]
    if ((meta["width"], meta["height"]) != SIZE or int(meta["nb_read_frames"]) != count
            or meta["r_frame_rate"] != f"{FPS}/1" or abs(float(meta["duration"]) - count / FPS) > .001):
        raise ValueError("Encoded movie does not decode to the captured physical sequence")
    return {"file": video.name, "bytes": video.stat().st_size, "sha256": sha(video), "ffprobe": meta}


def render(out, source, raw, cut, spp):
    from isaacsim import SimulationApp
    app = SimulationApp({"headless": True, "width": 640, "height": 360,
                         "multi_gpu": False, "renderer": "PathTracing", "disable_viewport_updates": True,
                         "fast_shutdown": False})
    try:
        import carb
        import numpy as np
        import omni.timeline
        import omni.usd
        import omni.replicator.core as rep
        from PIL import Image
        from pxr import Gf, UsdGeom
        from isaac_bridge.industrial_gallery import textures
        from isaac_bridge.render_replay import properties
        data, _, inv, _, _ = prepare(source, raw)
        context = omni.usd.get_context()
        context.new_stage()
        stage = context.get_stage()
        timeline = omni.timeline.get_timeline_interface()
        timeline.pause()
        timeline.commit()
        rep.orchestrator.set_capture_on_play(False)
        setup(stage, data, textures(out / "textures"), "scout-recovery")
        nodes = {}
        for prim in stage.GetPrimAtPath("/World/Frame").GetChildren():
            link = prim.GetName().split("__")[0]
            nodes.setdefault(link, []).append(UsdGeom.Xformable(prim).AddTransformOp())
        if set(nodes) != set(inv):
            raise ValueError("Unbound Scout assembly link")
        camera = frame_camera(stage, data, inv, cut)
        cfg = carb.settings.get_settings()
        for name, value in {"post/tonemap/op": 4, "post/tonemap/filmIso": 150., "post/tonemap/whitepoint": 6200.,
                            "post/motionblur/enabled": False, "post/dof/enabled": False, "post/aa/op": 0,
                            "pathtracing/totalSpp": spp, "pathtracing/spp": 8, "pathtracing/maxBounces": 6,
                            "pathtracing/optixDenoiser/enabled": True}.items():
            cfg.set("/rtx/" + name, value)
        product = rep.create.render_product("/World/ProductCamera", SIZE)
        annotator = rep.AnnotatorRegistry.get_annotator("rgb")
        annotator.attach([product])
        records = []
        (out / "frames").mkdir()
        try:
            for _ in range(24):
                app.update()
            cfg.set("/rtx/rendermode", "PathTracing")
            for i, row in enumerate(cut):
                ensure_room(out.parent, MAX_PNG)
                for link, ops in nodes.items():
                    transform = inv[link] @ rigid(row["poses"][row["links"].index(link)])
                    for op in ops:
                        op.Set(Gf.Matrix4d(transform.tolist()))
                app.update()
                started = time.monotonic()
                rep.orchestrator.step(rt_subframes=math.ceil(spp / 8), delta_time=0., wait_for_render=True)
                rgb = np.ascontiguousarray(np.asarray(annotator.get_data())[:, :, :3])
                elapsed = time.monotonic() - started
                if (rgb.shape != (SIZE[1], SIZE[0], 3) or rgb.dtype != np.uint8 or timeline.is_playing()
                        or cfg.get("/rtx/rendermode") != "PathTracing" or not 15 < rgb[::8, ::8].mean() < 235
                        or rgb[::8, ::8].std() < 12):
                    raise ValueError(f"Invalid native UHD frame {i}")
                path = out / "frames" / f"{i:04d}.png"
                Image.fromarray(rgb).save(path, compress_level=2)
                if path.stat().st_size > MAX_PNG:
                    raise ValueError("Frame exceeded disk reservation")
                pose_hash = hashlib.sha256(json.dumps(row["poses"], separators=(",", ":")).encode()).hexdigest()
                records.append({"frame": i, "source_seq": row["seq"], "time_sim_s": row["time_s"],
                                "phase": row["phase"], "poses_sha256": pose_hash, "sha256": sha(path),
                                "file": path.relative_to(out).as_posix(), "render_wall_s": round(elapsed, 4)})
                if i % 10 == 0 or i == len(cut) - 1:
                    print(f"Frame {i+1}/{len(cut)}: {row['time_s']:.2f} s {row['phase']} ({elapsed:.2f}s render)", flush=True)
        finally:
            annotator.detach([product])
            product.destroy()
        return records, camera, properties()
    finally:
        app.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=ROOT / "results/product-studio/scout-skin-23.json.gz",
                        help="The released .json.gz geometry or the original evaluated 23.json.")
    parser.add_argument("--out", type=Path, default=ROOT / "build/master-4k/scout-action")
    parser.add_argument("--ffmpeg", type=Path, default=shutil.which("ffmpeg"))
    parser.add_argument("--samples", type=int, default=48, choices=(32, 48, 64, 96))
    parser.add_argument("--plan", action="store_true", help="Verify source and cut on the CPU, without starting Isaac Sim.")
    args = parser.parse_args()
    if not args.plan and (not args.ffmpeg or not args.ffmpeg.is_file()):
        parser.error("--ffmpeg must identify an installed ffmpeg binary")
    if args.source.suffix != ".gz":
        return run(args, args.source)
    with tempfile.TemporaryDirectory(prefix="loadwise-scout-geometry-") as temporary:
        with gzip.open(args.source, "rb") as compressed:
            raw_geometry = compressed.read(16_000_001)
        if len(raw_geometry) > 16_000_000:
            raise ValueError("Released Scout geometry exceeds the evaluated frame budget")
        geometry = Path(temporary) / "23.json"
        geometry.write_bytes(raw_geometry)
        return run(args, geometry)


def run(args, source_file):
    source, folder, native, raw, cut = load_cut(source_file)
    print(f"{len(cut)} measured frames {cut[0]['time_s']:.2f} to {cut[-1]['time_s']:.2f} s from {source['run']}", flush=True)
    if args.plan:
        return
    scripts = ("capture_scout_master.py", "capture_review_master.py", "product_motion.py", "product_portraits.py",
               "studio_atlas.py", "industrial_gallery.py", "finish.py", "resources.py", "render_replay.py")
    script_hashes = {name: hashlib.sha256((ROOT / "isaac_bridge" / name).read_bytes().replace(
                    b"\r\n", b"\n")).hexdigest() for name in scripts}
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    source_changes = subprocess.check_output(["git", "status", "--porcelain", "--",
                            *["isaac_bridge/" + name for name in scripts]], cwd=ROOT, text=True).splitlines()
    out = args.out.resolve()
    workspace = out.parent
    workspace.mkdir(parents=True, exist_ok=True)
    needed = (len(cut) + 3) * MAX_PNG + 150_000_000 + source_file.stat().st_size
    lock = workspace / ".capture.lock"
    with lock.open("x", encoding="utf8") as handle:
        handle.write(f"pid={os.getpid()} package={out.name}\n")
    try:
        used_before = ensure_room(workspace, needed)
        out.mkdir()
        geometry = out / "source" / "23.json"
        geometry.parent.mkdir()
        shutil.copyfile(source_file, geometry)
        if sha(geometry) != sha(source_file):
            raise ValueError("The evaluated geometry copy differs from the verified original")
        started = time.monotonic()
        from isaac_bridge.resources import ResourceSamples
        meter = ResourceSamples()
        try:
            sequence, camera, device = render(out, source, raw, cut, args.samples)
        finally:
            usage = meter.finish()
        ensure_room(workspace, 150_000_000)
        movie = encode(out, args.ffmpeg, len(cut))
        result = {"schema": "loadwise-scout-uhd-action/1", "mode": "RECORDED REPLAY", "renderer": "Isaac Sim 6.2.0",
                  "render_mode": "PathTracing", "dimensions": list(SIZE), "fps": FPS, "samples_requested": args.samples,
                  "camera": camera, "gpu": device, "run_id": source["run"], "source_dir": folder.relative_to(ROOT).as_posix(),
                  "source_files": source["inputs"], "source_frame_sha256": sha(geometry),
                  "evaluated_geometry_file": geometry.relative_to(out).as_posix(), "native_events": native["events"],
                  "native_receipt_sha256": sha(folder.parent / "native.json"), "guest_identity": native["guest_identity"],
                  "first_sim_time_s": cut[0]["time_s"], "last_sim_time_s": cut[-1]["time_s"],
                  "duration_s": len(cut) / FPS, "movie": movie, "frames": sequence, "total_wall_s": round(time.monotonic() - started, 3),
                  "resources": usage,
                  "workspace_bytes_before": used_before, "workspace_budget_bytes": BUDGET,
                  "minimum_free_reserve_bytes": FREE_RESERVE,
                  "render_sources_sha256_lf": script_hashes, "source_revision": revision,
                  "source_changes_at_capture": source_changes}
        (out / "receipt.json").write_text(json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf8", newline="\n")
        print(f"Ready {out / movie['file']}", flush=True)
    finally:
        lock.unlink()


if __name__ == "__main__":
    main()
