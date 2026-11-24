"""Render the raised-offset rack cassette on the recorded QNX turn, using the original lenses."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from isaac_bridge import editorial_camera as archive
from isaac_bridge import industrial_gallery as hall
from isaac_bridge.render_replay import finish_surfaces, freeze, properties, sha


def source_hashes():
    paths=("rack_cassette.py","capture_rack_cassette.py","editorial_camera.py")
    return {name:hashlib.sha256(Path(__file__).with_name(name).read_bytes().replace(b"\r\n",b"\n")).hexdigest()
            for name in paths}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--stage",type=Path,default=ROOT/"build/isaac-scenes/dock-film.usdc")
    p.add_argument("--cache",type=Path,default=ROOT/"build/editorial-textures")
    args=p.parse_args()
    if args.out.exists() and any(args.out.iterdir()):
        p.error("Choose an empty output directory")
    args.out.mkdir(parents=True,exist_ok=True)
    source_receipt=json.loads((ROOT/"results/replay-cameras/dock.json").read_bytes())
    folder=ROOT/"results/robot_motion/raised_offset_adaptive"
    command=hall.native(archive.PROFILE,archive.TIME_S)
    if (command["run_id"]!=source_receipt["run_id"] or command["run_id"]!=archive.RUN
            or command["sequence"]!=235 or command["source_seq"]!=189 or command["reason"]!="TURN"
            or sha(args.stage)!=source_receipt["stage_sha256"]
            or sha(folder/"native.json")!=source_receipt["native_receipt_sha256"]
            or any(sha(folder/name)!=digest for name,digest in source_receipt["source_files"].items())):
        raise ValueError("Stage and recorded source do not describe the reference QNX turn")
    from isaacsim import SimulationApp
    app=SimulationApp({"headless":True,"width":1920,"height":1080,"multi_gpu":False,
                       "renderer":"RayTracedLighting","fast_shutdown":False})
    try:
        import carb
        import numpy as np
        import omni.replicator.core as rep
        import omni.timeline
        import omni.usd
        from PIL import Image
        from pxr import Usd, UsdGeom
        from isaac_bridge.finish import BASE, apply_finish
        from isaac_bridge.industrial_racks import apply_environment
        from isaac_bridge.industrial_vehicle import apply_vehicle
        from isaac_bridge.rack_cassette import install
        from sim.parameters import SPEC
        ctx=omni.usd.get_context()
        if not ctx.open_stage(str(args.stage.resolve())):
            raise RuntimeError("Could not open the recorded USDC")
        for _ in range(12):
            app.update()
        stage=ctx.get_stage()
        stage.SetEditTarget(stage.GetSessionLayer())
        timeline=omni.timeline.get_timeline_interface()
        timeline.pause()
        timeline.commit()
        source=Usd.Stage.Open(str(args.stage.resolve()))
        freeze(source,stage,"/World/Cameras/Inspection",archive.TIME_S)
        rep.orchestrator.set_capture_on_play(False)
        finish_surfaces(stage)
        apply_finish(stage)
        apply_vehicle(stage,archive.PROFILE)
        apply_environment(stage)
        images=hall.textures(args.cache)
        hall.floor_and_marks(stage,images,archive.PROFILE)
        hall.lighting(stage)
        rack=install(stage)
        cfg=carb.settings.get_settings()
        for setting,value in {"/rtx/post/tonemap/op":4,"/rtx/post/tonemap/filmIso":200.,
                "/rtx/post/tonemap/whitepoint":6400.,"/rtx/post/motionblur/enabled":False,"/rtx/post/dof/enabled":False,
                "/rtx/pathtracing/totalSpp":128,"/rtx/pathtracing/spp":8,"/rtx/pathtracing/maxBounces":5,
                "/rtx/pathtracing/optixDenoiser/enabled":True}.items():
            cfg.set(setting,value)
        xf=UsdGeom.XformCache()
        wheel_gap={tag:xf.GetLocalToWorldTransform(stage.GetPrimAtPath("/World/Rover/wheel_"+tag))
                   .ExtractTranslation()[2]-SPEC["wheel_radius_m"] for tag in ("fl","fr","rl","rr")}
        report=dict(schema="loadwise-rack-cassette/1",mode="RECORDED REPLAY",run_id=archive.RUN,profile=archive.PROFILE,
                    time_sim_s=archive.TIME_S,policy="adaptive",command=command,renderer="Isaac Sim 6.2.0",
                    gpu=properties(),stage_sha256=source_receipt["stage_sha256"],source_files=source_receipt["source_files"],
                    native_receipt_sha256=source_receipt["native_receipt_sha256"],geometry_sources_lf=hall.hashes(),
                    rack_sources_lf=source_hashes(),textures_sha256={f.name:sha(f) for f in sorted(images.glob("*.png"))},
                    wheel_gap_m=wheel_gap,rack=rack,shots=[])
        for key in ("turn","low","overview"):
            cfg.set("/rtx/rendermode","RayTracedLighting")
            if key=="overview":
                for name in ("Roof","Envelope"):
                    UsdGeom.Imageable(stage.GetPrimAtPath("/World/IndustrialHall/"+name)).MakeInvisible()
                hall.route_line(stage,archive.PROFILE)
                lens=hall.camera(stage,key,stage.GetPrimAtPath(BASE),archive.TIME_S)
                path="/World/IndustrialCamera"
            else:
                camera,lens=archive.compose(stage,key)
                path=str(camera.GetPath())
            product=rep.create.render_product(path,(1920,1080))
            color=rep.AnnotatorRegistry.get_annotator("rgb")
            color.attach([product])
            try:
                for _ in range(120):
                    app.update()
                cfg.set("/rtx/rendermode","PathTracing")
                app.update()
                for _ in range(4):
                    rep.orchestrator.step(rt_subframes=32,delta_time=0.,wait_for_render=True)
                rgb=np.ascontiguousarray(np.asarray(color.get_data())[:,:,:3])
                if rgb.shape!=(1080,1920,3) or timeline.is_playing() or not 16 < float(rgb.mean()) < 225:
                    raise RuntimeError("Render resolution, exposure or frozen timeline failed")
                path=args.out/(key+".jpg")
                Image.fromarray(rgb).save(path,quality=95,subsampling=0)
                report["shots"].append(dict(key=key,file=path.name,sha256=sha(path),resolution=[1920,1080],camera=lens,
                    overlay="recorded world-space base trajectory" if key=="overview" else "none",
                    render_mode=cfg.get("/rtx/rendermode"),requested_samples=128,mean_rgb=float(rgb.mean()),
                    p05_p95_rgb=np.percentile(rgb,[5,95]).tolist()))
                print("Captured",key,archive.RUN,command["sequence"],flush=True)
            finally:
                color.detach([product])
                product.destroy()
        (args.out/"receipt.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n",encoding="utf-8",newline="\n")
    finally:
        app.close()


if __name__=="__main__":
    main()
