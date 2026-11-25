"""Photograph a wheeled forklift collecting the selected stock from its actual native trial."""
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

ROOT=Path(__file__).resolve().parents[1]
RAW=ROOT/"results/endurance-v2/shipping-mobile-pick"
OUT=ROOT/"results/endurance-review/shipping-mobile-pick"
FPS=25
SIZE=(1920,1080)
RES=(3840,2160)
FILM_SPP=16
STILL_SPP=192
LENS=dict(eye_offset_m=[-1.38,-1.92,1.23],aim_offset_m=[0,.45,.45],focal_mm=27.,aperture_mm=36.)
def camera_for(slot):
    # Stand outside the approach corridor, away from the manifest bench between the two bays.
    if slot=="F-N1-L1-B4":
        from isaac_bridge.pallet_shipping_scene import PALLET_LENS
        return PALLET_LENS
    return {**LENS,"eye_offset_m":[-.20,-2.70,1.85]} if slot=="F-N1-L1-B5" else LENS
CODE=("capture_mobile_shipping.py","mobile_shipping_scene.py","mixed_floor_studio.py","forklift_casting.py",
      "capture_shipping_stock.py","capture_square_factory.py","capture_mobile_battery.py","shipping_pick_optics.py",
      "product_motion.py","studio_atlas.py","industrial_vehicle.py","finish.py")


def sources(slot):
    names=CODE+("pallet_shipping_scene.py",) if slot=="F-N1-L1-B4" else CODE
    return {name:sha(ROOT/"isaac_bridge"/name,True) for name in names}


def registration(folder):
    t=read(folder/"trial.json")
    poses=read(folder/"poses.json.gz")
    checks={f:sha(folder/f) for f in ("world.sdf","poses.json.gz","trace.csv","wire.json.gz")}
    require(t["run_id"]==poses["run_id"] and t["world_sha256"]==checks["world.sdf"] and
            all(t["files"][f]==v for f,v in checks.items()),"Changed truck recording")
    frames=poses["frames"]
    with (folder/"trace.csv").open(encoding="utf8",newline="") as stream:
        rows=list(csv.DictReader(stream))
    require(len(frames)==len(rows) and all(f["seq"]==int(r["seq"]) and f["time_s"]==float(r["time_s"])
            and r["slot"]==t["slot"] for f,r in zip(frames,rows,strict=True)),"Different truck and carton observations")
    require(poses["link_order"]["rover"][0]=="base" and {"wheel_fl","wheel_fr","wheel_rl","wheel_rr","fork"}<=set(poses["link_order"]["rover"]),
            "The camera requires an actual mobile forklift rig")
    stride=round(1/(t["control_s"]*FPS))
    require(abs(stride*FPS*t["control_s"]-1)<1e-7,"Inexact film clock")
    samples=frames[::stride]
    first=frames[0]["poses"]["selected_carton"][0][1]
    last=frames[-1]["poses"]["selected_carton"][0][1]
    midpoint=(first+last)/2
    hero=min(samples,key=lambda f:abs(f["poses"]["selected_carton"][0][1]-midpoint))
    return t,poses["link_order"],samples,hero,checks


def identity(frame):
    return [frame["seq"],frame["time_s"],hashlib.sha256(json.dumps(frame["poses"],separators=(",",":")).encode()).hexdigest()]


def capture(args):
    from isaacsim import SimulationApp
    import numpy as np
    from isaac_bridge.mobile_shipping_scene import assemble
    from isaac_bridge.product_motion import rigid
    t,order,samples,hero,checks=registration(args.trial)
    optics=camera_for(t["slot"])
    source_checks=sources(t["slot"])
    if not args.preview:
        require(t["mode"]=="QNX" and args.ffmpeg and args.ffmpeg.is_file(),"Final film requires a native recording and FFmpeg")
        require(abs(samples[0]["poses"]["selected_carton"][0][1]-samples[-1]["poses"]["selected_carton"][0][1])>1.4,
                "This lens is for a transported carton")
    stock=read(STOCK_CAMERA/"camera.json")
    require(sha(BASE)==stock["base_scene_sha256"] and sha(STOCK)==stock["stock_export_sha256"],"Wrong registered factory")
    args.out.mkdir(parents=True,exist_ok=False)
    app=SimulationApp(dict(headless=True,width=640,height=360,disable_viewport_updates=True,
                           renderer="PathTracing",multi_gpu=False,fast_shutdown=False))
    try:
        import carb,omni.replicator.core as rep,omni.timeline,omni.usd
        from pxr import Gf,UsdGeom
        from isaacsim.core.version import get_version
        from PIL import Image
        ctx=omni.usd.get_context()
        ctx.new_stage()
        stage=ctx.get_stage()
        # Kit watches texture files throughout a capture. A second bay must never rewrite this lens's atlas.
        cache_key=hashlib.sha256(str(args.out.resolve()).encode()).hexdigest()[:16]
        transforms=assemble(stage,ROOT/"build/shipping-mobile-materials"/cache_key,read(BASE),read(STOCK),t["slot"],
                            args.trial/"world.sdf",order,hero)
        timeline=omni.timeline.get_timeline_interface()
        timeline.pause()
        timeline.commit()
        rep.orchestrator.set_capture_on_play(False)
        cam=UsdGeom.Camera.Define(stage,"/World/WorkcellLens")
        lens=cam.AddTransformOp()
        cam.CreateHorizontalApertureAttr(LENS["aperture_mm"])
        cam.CreateVerticalApertureAttr(20.25)
        cam.CreateFocalLengthAttr(LENS["focal_mm"])
        cam.CreateClippingRangeAttr((.04,120.))
        cfg=carb.settings.get_settings()
        for k,v in {"rendermode":"PathTracing","post/tonemap/op":4,"post/tonemap/filmIso":200.,
                    "post/tonemap/whitepoint":6150.,"post/dof/enabled":False,"post/motionblur/enabled":False,
                    "post/aa/op":0,"pathtracing/maxBounces":7,"pathtracing/optixDenoiser/enabled":True}.items():
            cfg.set("/rtx/"+k,v)

        def pose(f):
            for model,links in order.items():
                for name,values in zip(links,f["poses"][model],strict=True):
                    transforms[model][name].Set(Gf.Matrix4d(*rigid(values).ravel()))
            x,y=f["poses"]["rover"][0][:2]
            def offset(coords):
                return Gf.Vec3d(x+coords[0],y+coords[1],coords[2])
            lens.Set(Gf.Matrix4d().SetLookAt(offset(optics["eye_offset_m"]),offset(optics["aim_offset_m"]),Gf.Vec3d(0,0,1)).GetInverse())

        def setup(dim,spp):
            cfg.set("/rtx/pathtracing/totalSpp",spp)
            cfg.set("/rtx/pathtracing/spp",8)
            rp=rep.create.render_product(str(cam.GetPath()),dim)
            ann=rep.AnnotatorRegistry.get_annotator("rgb")
            ann.attach([rp])
            for _ in range(16):app.update()
            rep.orchestrator.step(rt_subframes=4,delta_time=0,wait_for_render=True)
            return rp,ann

        def rgb(ann,spp):
            rep.orchestrator.step(rt_subframes=max(1,spp//8),delta_time=0,wait_for_render=True)
            return np.ascontiguousarray(ann.get_data()[:,:,:3])

        pose(hero)
        dim=(1280,720) if args.preview else RES
        spp=24 if args.preview else STILL_SPP
        rp,ann=setup(dim,spp)
        still=args.out/"forklift.jpg"
        px=rgb(ann,spp)
        Image.fromarray(px).save(still,quality=95,subsampling=0)
        require(px.shape==(dim[1],dim[0],3) and 20<px.mean()<220 and px.std()>20,"Unusable truck shutter")
        print("SHUTTER",hero["seq"],still,flush=True)
        ann.detach([rp]);rp.destroy()
        if args.preview:return
        pose(samples[0])
        rp,ann=setup(SIZE,FILM_SPP)
        film=args.out/"pickup.mp4"
        command=[str(args.ffmpeg),"-v","error","-f","rawvideo","-pix_fmt","rgb24","-s","1920x1080",
                 "-r",str(FPS),"-i","pipe:0","-an","-c:v","libx264","-preset","medium","-crf","20",
                 "-threads","4","-pix_fmt","yuv420p","-movflags","+faststart",str(film)]
        with subprocess.Popen(command,stdin=subprocess.PIPE) as encoder:
            for i,f in enumerate(samples):
                pose(f)
                encoder.stdin.write(rgb(ann,FILM_SPP).tobytes())
                if i%100==0:print("FRAME",i,"/",len(samples),flush=True)
            encoder.stdin.close()
            require(encoder.wait()==0,"Movie encoder failed")
        ann.detach([rp]);rp.destroy()
        probe=args.ffmpeg.with_name("ffprobe"+args.ffmpeg.suffix)
        st=json.loads(subprocess.check_output([str(probe),"-v","error","-count_frames","-show_streams",
                                              "-select_streams","v:0","-of","json",str(film)]))["streams"][0]
        require(int(st["nb_read_frames"])==len(samples) and st["codec_name"]=="h264" and not timeline.is_playing(),
                "Movie or optical clock changed")
        require(source_checks==sources(t["slot"]),"Camera sources changed during exposure")
        rec=dict(schema="loadwise-mobile-stock-camera/1",slot=t["slot"],run_id=t["run_id"],physics="Gazebo Sim / DART",
                 renderer="PathTracing",isaac_version=list(get_version()),optical_physics_steps=0,
                 gpu=subprocess.check_output(["nvidia-smi","--id=0","--query-gpu=name,driver_version","--format=csv,noheader"],text=True).strip(),
                 lens=optics,source_files=checks,hall_sha256=sha(BASE),stock_sha256=sha(STOCK),
                 source_sha256_lf=source_checks,
                 still=dict(file=still.name,sha256=sha(still),dimensions=RES,spp=STILL_SPP,observation=identity(hero)),
                 film=dict(file=film.name,sha256=sha(film),dimensions=SIZE,spp=FILM_SPP,fps=FPS,
                           seconds=len(samples)/FPS,observations=[identity(f) for f in samples]))
        (args.out/"camera.json").write_bytes((json.dumps(rec,indent=2,allow_nan=False)+"\n").encode())
    except BaseException:
        traceback.print_exc()
        raise
    finally:
        app.close()


def verify(out,trial):
    t,order,samples,hero,checks=registration(trial)
    r=read(out/"camera.json")
    s,v=r["still"],r["film"]
    stock=read(STOCK_CAMERA/"camera.json")
    require(t["mode"]=="QNX" and r["run_id"]==t["run_id"] and r["slot"]==t["slot"] and r["source_files"]==checks
            and r["optical_physics_steps"]==0 and r["lens"]==camera_for(t["slot"]) and r["renderer"]=="PathTracing"
            and r["hall_sha256"]==stock["base_scene_sha256"] and r["stock_sha256"]==stock["stock_export_sha256"]
            and r["source_sha256_lf"]==sources(t["slot"]),"Changed truck or camera")
    require(s["file"]=="forklift.jpg" and s["sha256"]==sha(out/s["file"]) and s["spp"]==STILL_SPP and
            list(jpeg_dimensions(out/s["file"]))==s["dimensions"]==list(RES) and s["observation"]==identity(hero),
            "Wrong truck still or shutter observation")
    require(v["file"]=="pickup.mp4" and v["sha256"]==sha(out/v["file"]) and v["spp"]==FILM_SPP and
            v["dimensions"]==list(SIZE) and v["fps"]==FPS and v["seconds"]==len(samples)/FPS
            and v["observations"]==[identity(f) for f in samples],"Truck film differs from measured poses")
    print("PASS",t["slot"],t["run_id"],len(samples),"registered truck frames")
    return r


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--trial",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--ffmpeg",type=Path)
    p.add_argument("--preview",action="store_true")
    p.add_argument("--check",action="store_true")
    a=p.parse_args()
    if a.check:verify(a.out,a.trial)
    else:capture(a)
