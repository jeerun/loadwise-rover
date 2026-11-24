"""Photograph the raised-offset TURN decision from its original four-wheel pose stage."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from isaac_bridge import industrial_gallery as hall
from isaac_bridge.render_replay import finish_surfaces, freeze, properties, sha

RUN = "curve-679b334662d8ded6"
TIME_S = 3.80
PROFILE = "raised_offset"
# Camera placements in the rover base frame, in metres. Eye, aim, focal length in mm.
CAMERAS = {
    "turn": ((2.08, -1.52, .98), (-.10, .13, .49), 34.),
    "low": ((1.95, 1.51, .78), (.08, -.03, .49), 34.),
}


def compose(stage, key):
    from pxr import Gf, Usd, UsdGeom
    base = stage.GetPrimAtPath("/World/Rover/base")
    body = UsdGeom.XformCache(Usd.TimeCode.Default()).GetLocalToWorldTransform(base)
    eye_local, aim_local, focal = CAMERAS[key]
    eye = body.Transform(Gf.Vec3d(*eye_local))
    aim = body.Transform(Gf.Vec3d(*aim_local))
    camera = UsdGeom.Camera.Define(stage, "/World/EditorialCamera" + key)
    camera.AddTransformOp().Set(Gf.Matrix4d().SetLookAt(eye, aim, Gf.Vec3d(0,0,1)).GetInverse())
    # The metre stage uses tenths of a metre for lens and aperture.
    camera.CreateFocalLengthAttr(focal / 100)
    camera.CreateHorizontalApertureAttr(.36)
    camera.CreateVerticalApertureAttr(.2025)
    camera.CreateClippingRangeAttr((.018,120))
    camera.CreateFStopAttr(0)
    camera.CreateFocusDistanceAttr((eye - aim).GetLength())
    return camera, dict(eye_m=list(eye), target_m=list(aim), focal_mm=focal,
                        horizontal_aperture_mm=36., vertical_aperture_mm=20.25, f_stop=0.)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--stage", type=Path, default=ROOT/"build/isaac-scenes/dock-film.usdc")
    p.add_argument("--stage-receipt", type=Path, default=ROOT/"results/replay-cameras/dock.json")
    p.add_argument("--cache", type=Path, default=ROOT/"build/editorial-textures")
    p.add_argument("--views", nargs="+", choices=CAMERAS, default=["turn"])
    args = p.parse_args()
    if args.out.exists() and any(args.out.iterdir()):
        p.error("Choose an empty capture directory")
    args.out.mkdir(parents=True, exist_ok=True)
    source_receipt = json.loads(args.stage_receipt.read_bytes())
    artifacts = ROOT / "results/robot_motion/raised_offset_adaptive"
    command = hall.native(PROFILE, TIME_S)
    if not (source_receipt["run_id"] == command["run_id"] == RUN and
            source_receipt["stage_sha256"] == sha(args.stage) and
            source_receipt["native_receipt_sha256"] == sha(artifacts/"native.json") and
            all(sha(artifacts/name) == digest for name, digest in source_receipt["source_files"].items()) and
            command["sequence"] == 235 and command["source_seq"] == 189 and command["reason"] == "TURN"):
        raise ValueError("Stage, source artifacts, or native decision differ from the recorded TURN")

    from isaacsim import SimulationApp
    app = SimulationApp({"headless":True,"width":1920,"height":1080,"multi_gpu":False,
                         "renderer":"RayTracedLighting","fast_shutdown":False})
    try:
        import carb, numpy as np, omni.usd, omni.timeline
        import omni.replicator.core as rep
        from PIL import Image
        from pxr import Usd, UsdGeom
        from isaac_bridge.finish import apply_finish
        from isaac_bridge.industrial_vehicle import apply_vehicle
        from isaac_bridge.industrial_racks import apply_environment
        context = omni.usd.get_context()
        if not context.open_stage(str(args.stage.resolve())):
            raise RuntimeError("Failed to open the recorded stage")
        for _ in range(12):
            app.update()
        source = Usd.Stage.Open(str(args.stage.resolve()))
        stage = context.get_stage()
        stage.SetEditTarget(stage.GetSessionLayer())
        if stage.GetPrimAtPath("/World").GetAttribute("loadwise:runId").Get() != RUN:
            raise ValueError("Wrong world run ID")
        timeline = omni.timeline.get_timeline_interface()
        timeline.pause()
        timeline.commit()
        freeze(source,stage,"/World/Cameras/Inspection",TIME_S)
        rep.orchestrator.set_capture_on_play(False)
        texture = hall.textures(args.cache)
        finish_surfaces(stage)
        apply_finish(stage)
        apply_vehicle(stage,PROFILE)
        apply_environment(stage)
        hall.floor_and_marks(stage,texture,PROFILE)
        hall.lighting(stage)
        cfg = carb.settings.get_settings()
        for key, value in {
            "/rtx/post/tonemap/op":4, "/rtx/post/tonemap/filmIso":200.,
            "/rtx/post/tonemap/whitepoint":6400., "/rtx/post/motionblur/enabled":False,
            "/rtx/post/dof/enabled":False, "/rtx/pathtracing/totalSpp":128,
            "/rtx/pathtracing/spp":8, "/rtx/pathtracing/maxBounces":5,
            "/rtx/pathtracing/optixDenoiser/enabled":True,
        }.items():
            cfg.set(key, value)
        report = dict(schema="loadwise-editorial-cameras/1",mode="RECORDED REPLAY",run_id=RUN,profile=PROFILE,
                      policy="adaptive",time_sim_s=TIME_S,command=command,renderer="Isaac Sim 6.2.0",
                      gpu=properties(),stage_sha256=sha(args.stage),native_receipt_sha256=sha(artifacts/"native.json"),
                      source_files=source_receipt["source_files"],geometry_sources_lf=hall.hashes(),
                      camera_source_sha256_lf=hashlib.sha256(Path(__file__).read_bytes().replace(b"\r\n", b"\n")).hexdigest(),
                      textures_sha256={f.name:sha(f) for f in sorted(texture.glob("*.png"))},shots=[])
        cache = UsdGeom.XformCache(Usd.TimeCode.Default())
        from sim.parameters import SPEC
        report["wheel_gap_m"] = {tag:cache.GetLocalToWorldTransform(stage.GetPrimAtPath("/World/Rover/wheel_"+tag))
                                 .ExtractTranslation()[2]-SPEC["wheel_radius_m"] for tag in ("fl","fr","rl","rr")}
        for key in dict.fromkeys(args.views):
            cfg.set("/rtx/rendermode","RayTracedLighting")
            camera, lens = compose(stage, key)
            product = rep.create.render_product(str(camera.GetPath()), (1920,1080))
            color = rep.AnnotatorRegistry.get_annotator("rgb")
            color.attach([product])
            try:
                for _ in range(120):
                    app.update()
                cfg.set("/rtx/rendermode","PathTracing")
                app.update()
                for _ in range(4):
                    rep.orchestrator.step(rt_subframes=32,delta_time=0.,wait_for_render=True)
                rgb = np.ascontiguousarray(np.asarray(color.get_data())[:,:,:3])
                if rgb.shape != (1080,1920,3) or not 16 < float(rgb.mean()) < 225 or timeline.is_playing():
                    raise RuntimeError("Capture dimensions, exposure or frozen timeline failed")
                image = args.out / (key + ".jpg")
                Image.fromarray(rgb).save(image, quality=95, subsampling=0)
                report["shots"].append(dict(key=key,file=image.name,sha256=sha(image),camera=lens,resolution=[1920,1080],
                                            render_mode=cfg.get("/rtx/rendermode"),requested_samples=128,
                                            mean_rgb=float(rgb.mean()),p05_p95_rgb=np.percentile(rgb,[5,95]).tolist()))
                print("Captured", key, RUN, command["sequence"], flush=True)
            finally:
                color.detach([product])
                product.destroy()
        (args.out/"receipt.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n",encoding="utf8")
    finally:
        app.close()


if __name__ == "__main__":
    main()
