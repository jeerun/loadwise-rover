"""Replay one registered Gazebo shipping-pick recording in the original Shipping F hall."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import subprocess
import traceback

from isaac_bridge.capture_shipping_stock import BASE, STOCK, OUT as STOCK_CAMERA
from isaac_bridge.capture_square_factory import read, require, sha
from isaac_bridge.check_endurance_media import jpeg_dimensions

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "results/endurance-v2/shipping-pick"
OUT = ROOT / "results/endurance-review/shipping-pick"
SIZE = (1920,1080)
FPS = 20
FILM_SPP = 32
EYE = (43.18,3.63,1.48)
AIM = (44.43,6.45,.48)
FOCAL = 34.
SOURCES = ("capture_shipping_pick.py","shipping_pick_optics.py","capture_shipping_stock.py",
           "capture_square_factory.py","capture_mobile_battery.py","finish.py","industrial_vehicle.py","product_motion.py")


def inputs(folder):
    trial = read(folder/"trial.json")
    poses = read(folder/"poses.json.gz")
    require(trial["run_id"] == poses["run_id"] and trial["slot"] == "F-N1-L1-B1" and trial["case"] == "adapter",
            "Unexpected physical run")
    checks = {f:sha(folder/f) for f in ("world.sdf","trace.csv","poses.json.gz","wire.json.gz")}
    require(all(trial["files"][f] == value for f,value in checks.items()), "Physical inputs changed")
    traces = list(csv.DictReader((folder/"trace.csv").read_text().splitlines()))
    frames = poses["frames"]
    require(len(frames) == len(traces) and all(f["seq"] == int(r["seq"]) and f["time_s"] == float(r["time_s"])
            for f,r in zip(frames,traces,strict=True)), "Command and pose clocks differ")
    stride = round(1/(FPS*trial["control_s"]))
    require(abs(stride*FPS*trial["control_s"]-1)<1e-10, "Unrepresentable video clock")
    samples = frames[::stride]
    # Mid-withdrawal, while the free carton is still above both receiver and donor.
    start = frames[0]["poses"]["selected_carton"][0]
    target_y = (start[1] + read(RAW/"plan.json")["receiver_xy_m"][1])/2
    hero = min(samples, key=lambda f: abs(f["poses"]["selected_carton"][0][1]-target_y))
    return trial,poses["link_order"],samples,hero,checks


def frame_sha(frame):
    return hashlib.sha256(json.dumps(frame["poses"],separators=(",",":")).encode()).hexdigest()


def render(a):
    from isaacsim import SimulationApp
    import numpy as np
    from isaac_bridge.shipping_pick_optics import build
    from isaac_bridge.product_motion import rigid
    trial,order,samples,hero,checks = inputs(a.trial)
    stock_camera=read(STOCK_CAMERA/"camera.json")
    require(sha(a.hall)==stock_camera["base_scene_sha256"] and sha(a.stock)==stock_camera["stock_export_sha256"],
            "Camera needs the registered Shipping F hall and print atlas")
    if not a.preview:
        require(trial["mode"] == "QNX" and a.ffmpeg and a.ffmpeg.is_file(), "Final capture needs the native trial and encoder")
    a.out.mkdir(parents=True,exist_ok=False)
    app=SimulationApp(dict(headless=True,width=640,height=360,disable_viewport_updates=True,renderer="PathTracing",multi_gpu=False,fast_shutdown=False))
    try:
        import carb,omni.replicator.core as rep,omni.timeline,omni.usd
        from pxr import Gf,UsdGeom
        from PIL import Image
        from isaacsim.core.version import get_version
        ctx=omni.usd.get_context()
        ctx.new_stage()
        stage=ctx.get_stage()
        transforms=build(stage,ROOT/"build/shipping-pick-materials",read(a.hall),read(a.stock),read(RAW/"plan.json"),
                         a.trial/"world.sdf",order,hero)
        clock=omni.timeline.get_timeline_interface()
        clock.pause();clock.commit()
        rep.orchestrator.set_capture_on_play(False)
        camera=UsdGeom.Camera.Define(stage,"/World/ShippingPickCamera")
        eye=Gf.Vec3d(*EYE)
        camera.AddTransformOp().Set(Gf.Matrix4d().SetLookAt(eye,Gf.Vec3d(*AIM),Gf.Vec3d(0,0,1)).GetInverse())
        camera.CreateHorizontalApertureAttr(36.);camera.CreateVerticalApertureAttr(20.25)
        camera.CreateFocalLengthAttr(FOCAL);camera.CreateClippingRangeAttr((.04,120.))
        settings=carb.settings.get_settings()
        for k,v in {"rendermode":"PathTracing","post/tonemap/op":4,"post/tonemap/filmIso":200.,
                    "post/tonemap/whitepoint":6150.,"post/dof/enabled":False,"post/motionblur/enabled":False,
                    "post/aa/op":0,"pathtracing/maxBounces":7,"pathtracing/optixDenoiser/enabled":True}.items():
            settings.set("/rtx/"+k,v)

        def shutter(dim,spp):
            settings.set("/rtx/pathtracing/totalSpp",spp)
            settings.set("/rtx/pathtracing/spp",min(8,spp))
            product=rep.create.render_product(str(camera.GetPath()),dim)
            rgb=rep.AnnotatorRegistry.get_annotator("rgb");rgb.attach([product])
            for _ in range(12):app.update()
            rep.orchestrator.step(rt_subframes=4,delta_time=0,wait_for_render=True)
            return product,rgb

        def expose(rgb,spp):
            rep.orchestrator.step(rt_subframes=max(1,spp//8),delta_time=0,wait_for_render=True)
            return np.ascontiguousarray(rgb.get_data()[:,:,:3])

        dim = (1280,720) if a.preview else (3840,2160)
        spp = 24 if a.preview else 256
        product,rgb=shutter(dim,spp)
        px=expose(rgb,spp)
        sample=px[::8,::8]
        print("Shutter",px.shape,"mean",sample.mean(),"std",sample.std(),flush=True)
        usable=px.shape==(dim[1],dim[0],3) and 20<sample.mean()<220 and sample.std()>18
        if a.preview and not usable and sample.size:
            Image.fromarray(px).save(a.out/"diagnostic.jpg")
        require(usable,"Unusable optical frame")
        still=a.out/"withdrawal.jpg"
        Image.fromarray(px).save(still,quality=95,subsampling=0)
        rgb.detach([product]);product.destroy()
        print("Photographed",hero["seq"],still,flush=True)
        if a.preview:return

        product,rgb=shutter(SIZE,FILM_SPP)
        film=a.out/"transfer.mp4"
        encoder=subprocess.Popen([str(a.ffmpeg),"-v","error","-f","rawvideo","-pix_fmt","rgb24","-s",
                                  f"{SIZE[0]}x{SIZE[1]}","-r",str(FPS),"-i","pipe:0","-an","-c:v","libx264",
                                  "-preset","medium","-crf","19","-threads","4","-pix_fmt","yuv420p","-movflags","+faststart",str(film)],
                                 stdin=subprocess.PIPE)
        shots=[]
        try:
            for i,frame in enumerate(samples):
                for model,links in order.items():
                    for link,pose in zip(links,frame["poses"][model],strict=True):
                        transforms[f"{model}/{link}"].Set(Gf.Matrix4d(*rigid(pose).ravel()))
                encoder.stdin.write(expose(rgb,FILM_SPP).tobytes())
                shots.append([frame["seq"],frame["time_s"],frame_sha(frame)])
                if i%100==0:print("Recorded",i,"of",len(samples),flush=True)
        finally:
            encoder.stdin.close()
            code=encoder.wait()
        require(code==0 and not clock.is_playing(),"Movie encoder failed or optical physics advanced")
        rgb.detach([product]);product.destroy()
        probe=a.ffmpeg.with_name("ffprobe"+a.ffmpeg.suffix)
        stream=json.loads(subprocess.check_output([str(probe),"-v","error","-count_frames","-show_streams",
                                                  "-select_streams","v:0","-of","json",str(film)]))["streams"][0]
        require(int(stream["nb_read_frames"])==len(shots) and stream["codec_name"]=="h264","Decoded film length differs")
        report=dict(schema="loadwise-shipping-pick-camera/1",slot=trial["slot"],run_id=trial["run_id"],case=trial["case"],
                    source_files=checks,plan_sha256=sha(RAW/"plan.json"),world_sha256=trial["world_sha256"],
                    optical_physics_steps=0,renderer="PathTracing",isaac_version=list(get_version()),
                    gpu=subprocess.check_output(["nvidia-smi","--id=0","--query-gpu=name,driver_version","--format=csv,noheader"],text=True).strip(),
                    lens=dict(eye_m=EYE,aim_m=AIM,focal_mm=FOCAL,horizontal_aperture_mm=36),
                    source_sha256_lf={s:sha(ROOT/"isaac_bridge"/s,True) for s in SOURCES},
                    hall_sha256=sha(a.hall),stock_sha256=sha(a.stock),
                    still=dict(file=still.name,sha256=sha(still),dimensions=dim,spp=spp,seq=hero["seq"],
                               time_s=hero["time_s"],pose_sha256=frame_sha(hero)),
                    film=dict(file=film.name,sha256=sha(film),dimensions=SIZE,spp=FILM_SPP,fps=FPS,frames=len(shots),
                              seconds=len(shots)/FPS,source_samples=shots))
        (a.out/"camera.json").write_bytes((json.dumps(report,indent=2,allow_nan=False)+"\n").encode())
    except BaseException:
        traceback.print_exc()
        raise
    finally:
        app.close()


def verify(folder,trial_folder):
    report=read(folder/"camera.json")
    trial,_,samples,hero,checks=inputs(trial_folder)
    p,v=report["still"],report["film"]
    stock=read(STOCK_CAMERA/"camera.json")
    require(report["hall_sha256"]==stock["base_scene_sha256"] and report["stock_sha256"]==stock["stock_export_sha256"]
            and report["schema"]=="loadwise-shipping-pick-camera/1" and report["case"]=="adapter"
            and p["file"]=="withdrawal.jpg" and v["file"]=="transfer.mp4" and v["spp"]==FILM_SPP and p["spp"]==256,
            "Different optical edition or shutter quality")
    require(trial["mode"]=="QNX" and report["source_files"]==checks and report["run_id"]==trial["run_id"]
            and report["slot"]==trial["slot"] and report["plan_sha256"]==sha(RAW/"plan.json") and
            report["source_sha256_lf"]=={s:sha(ROOT/"isaac_bridge"/s,True) for s in SOURCES},"Changed optical sources")
    require(report["optical_physics_steps"]==0 and report["world_sha256"]==trial["world_sha256"] and report["renderer"]=="PathTracing"
            and [p["seq"],p["time_s"],p["pose_sha256"]]==[hero["seq"],hero["time_s"],frame_sha(hero)]
            and p["sha256"]==sha(folder/p["file"]) and list(jpeg_dimensions(folder/p["file"]))==p["dimensions"]==[3840,2160],
            "Wrong photographed carton or instant")
    require(v["sha256"]==sha(folder/v["file"]) and v["fps"]==FPS and v["dimensions"]==list(SIZE) and
            v["source_samples"]==[[f["seq"],f["time_s"],frame_sha(f)] for f in samples]
            and v["frames"]==len(samples) and v["seconds"]==len(samples)/FPS,"Movie and physical samples differ")
    print("PASS",trial["run_id"],len(samples),"registered camera frames and native UHD shutter")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hall",type=Path,default=BASE)
    parser.add_argument("--stock",type=Path,default=STOCK)
    parser.add_argument("--out",type=Path,default=OUT)
    parser.add_argument("--trial",type=Path,default=RAW/"native")
    parser.add_argument("--ffmpeg",type=Path)
    parser.add_argument("--preview",action="store_true")
    parser.add_argument("--check",action="store_true")
    args=parser.parse_args()
    if args.check:verify(args.out,args.trial)
    else:render(args)
