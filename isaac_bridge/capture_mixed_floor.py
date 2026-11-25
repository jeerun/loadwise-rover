"""Registered mixed-floor portraits. The preview can use an explicit commissioning recording."""
import argparse
import json
from pathlib import Path
import platform
import subprocess
import sys
import time
import traceback

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from isaac_bridge.mixed_floor_studio import OPTICS,TRIAL,author_scene,forklift_revision,read,read_trial,sha

# Aisle camera at employee eye height. The inspection camera looks in on the side/toe of the mast.
CAMERAS={"floor":{"eye_m":[16.20,-3.55,2.25],"look_at_m":[15.92,-.90,.060],"focal_mm":28.5},
         "fork":{"eye_m":[14.02,-3.00,1.03],"look_at_m":[15.23,-.62,.37],"focal_mm":43.0}}


def provisional(args):
    if args.provisional is None:return None
    p=read(args.provisional/"poses.json.gz")
    return p["link_order"],p["frames"][-1 if args.sample is None else args.sample]


def stage_only(args):
    from pxr import Usd
    stage=Usd.Stage.CreateInMemory();proof=author_scene(stage,args.cache,args.sample,construction=provisional(args))
    path=args.stage_out.resolve();path.parent.mkdir(parents=True,exist_ok=True)
    stage.Flatten().Export(str(path))
    path.with_suffix(".json").write_text(json.dumps(proof,indent=2)+"\n",encoding="utf8")
    print("Wrote mixed-floor stage",path,"at",proof["time_s"],"s",flush=True)


def photograph(args):
    from isaacsim import SimulationApp
    app=SimulationApp(dict(headless=True,width=640,height=360,disable_viewport_updates=True,
                           multi_gpu=False,renderer="PathTracing",fast_shutdown=False))
    try:
        import carb
        import numpy as np
        import omni.timeline,omni.usd,omni.replicator.core as rep
        from PIL import Image
        from pxr import Gf,Usd,UsdGeom
        args.output.mkdir(parents=True,exist_ok=True)
        ctx=omni.usd.get_context();ctx.new_stage();stage=ctx.get_stage()
        proof=author_scene(stage,args.cache,args.sample,construction=provisional(args))
        clock=omni.timeline.get_timeline_interface();clock.pause();clock.commit()
        rep.orchestrator.set_capture_on_play(False)
        dim=(1440,810) if args.preview else (3840,2160);spp=48 if args.preview else 256
        settings={"rendermode":"PathTracing","post/tonemap/op":4,"post/tonemap/filmIso":215.,
                  "post/tonemap/whitepoint":6200.,"post/aa/op":0,"post/dof/enabled":False,"post/motionblur/enabled":False,
                  "pathtracing/totalSpp":spp,"pathtracing/spp":8,"pathtracing/maxBounces":7,"pathtracing/optixDenoiser/enabled":True}
        cfg=carb.settings.get_settings()
        for key,val in settings.items():cfg.set("/rtx/"+key,val)
        cam=UsdGeom.Camera.Define(stage,"/World/MixedCamera");op=cam.AddTransformOp()
        cam.CreateHorizontalApertureAttr(36.);cam.CreateVerticalApertureAttr(20.25);cam.CreateClippingRangeAttr((.045,125.))
        product=rep.create.render_product(str(cam.GetPath()),dim);rgb=rep.AnnotatorRegistry.get_annotator("rgb");rgb.attach([product])
        shots={}
        for name in ("floor","fork","fork-before"):
            original=name=="fork-before";forklift_revision(stage,proof,original)
            v=CAMERAS["fork" if original else name]
            matrix=Gf.Matrix4d().SetLookAt(Gf.Vec3d(*v["eye_m"]),Gf.Vec3d(*v["look_at_m"]),Gf.Vec3d(0,0,1)).GetInverse()
            op.Set(matrix);cam.CreateFocalLengthAttr(v["focal_mm"])
            frustum=cam.GetCamera(Usd.TimeCode.Default()).frustum;proj=np.array(frustum.ComputeViewMatrix())@np.array(frustum.ComputeProjectionMatrix())
            cache=UsdGeom.BBoxCache(Usd.TimeCode.Default(),["default","render"]);bounds={}
            for label,item in proof["actors"].items():
                links=proof["link_paths"][item["model"]]
                points=[]
                for p in links.values():
                    a=cache.ComputeWorldBound(stage.GetPrimAtPath(p)).ComputeAlignedRange()
                    if not a.IsEmpty():points.extend(list(a.GetCorner(i))+[1] for i in range(8))
                corners=np.array(points)@proj
                uv=.5+corners[:,:2]/corners[:,3,None]*[.5,-.5];bounds[label]=[uv.min(axis=0).tolist(),uv.max(axis=0).tolist()]
                if (name=="floor" or label in {"forklift","pallet"}) and (uv.min()<.008 or uv.max()>.992):
                    print("FRAMING",name,label,bounds[label],flush=True)
                    if not args.preview:raise ValueError("Physical subject cropped in "+name+" "+label)
            for _ in range(8):app.update()
            start=time.perf_counter();rep.orchestrator.step(rt_subframes=spp//8,delta_time=0,wait_for_render=True)
            elapsed=time.perf_counter()-start;px=np.ascontiguousarray(rgb.get_data()[:,:,:3]);m=px[::8,::8].astype(np.int16)
            if px.shape!=(dim[1],dim[0],3) or clock.is_playing() or not 20<m.mean()<220 or m.std()<22:raise ValueError("Invalid optical readback")
            if ((m[:,:,0]>125)&(m[:,:,2]>125)&(m[:,:,0]-m[:,:,1]>45)&(m[:,:,2]-m[:,:,1]>45)).mean()>.0005:raise ValueError("Diagnostic color detected")
            f=args.output/(name+".jpg");Image.fromarray(px).save(f,quality=97,subsampling=0)
            shots[name]=dict(file=f.name,sha256=sha(f),width=dim[0],height=dim[1],camera=dict(**v,matrix_world=np.asarray(matrix).tolist(),aperture_mm=[36,20.25]),
                             actors=proof["actors"],tick=proof["tick"],time_s=proof["time_s"],pose_sha256=proof["pose_sha256"],
                             projected_bounds_uv=bounds,render_wall_s=elapsed,registered_finish="archive" if original else "F02",
                             rgb_mean=m.mean(axis=(0,1)).tolist(),std=float(m.std()))
            print("Captured shutter",f,round(elapsed,2),"s",flush=True)
        rgb.detach([product]);product.destroy();forklift_revision(stage,proof,False)
        receipt=dict(**proof,schema="loadwise-mixed-floor-photography/1",mode="RECORDED REPLAY" if args.provisional is None else "COMMISSIONING PREVIEW",
                     renderer="Isaac Sim 6.2 PathTracing",settings=settings,spp=spp,views=shots,
                     gpu=subprocess.check_output(["nvidia-smi","--id=0","--query-gpu=name,driver_version,memory.total","--format=csv,noheader"],text=True).strip(),
                     host=platform.platform(),source_role="Gazebo produces every pose. Isaac Sim renders the observed state at a paused timeline.")
        (args.output/"camera.json").write_text(json.dumps(receipt,indent=2,allow_nan=False)+"\n",encoding="utf8")
    except BaseException:
        args.output.mkdir(parents=True,exist_ok=True);(args.output/"failure.txt").write_text(traceback.format_exc(),encoding="utf8")
        traceback.print_exc();raise
    finally:app.close()


def verify(folder):
    from isaac_bridge.check_endurance_media import jpeg_dimensions
    r=read(folder/"camera.json");p,mission,audit,files=read_trial()
    if (r["source_sha256"]!=files or r["run_id"]!=mission["run_id"] or set(r["views"])!={"floor","fork","fork-before"}
            or r["max_registration_error"]>1e-7 or any(sha(ROOT/k,True)!=v for k,v in r["code_sha256_lf"].items())
            or any(sha(ROOT/k)!=v for k,v in r["model_source_sha256"].items())):raise ValueError("Mixed registration mismatch")
    physical=next(f for f in p["frames"] if f["tick"]==r["tick"])
    for name,shot in r["views"].items():
        file=folder/shot["file"]
        if (sha(file)!=shot["sha256"] or jpeg_dimensions(file)!=(3840,2160) or shot["time_s"]!=physical["time_s"] or shot["tick"]!=physical["tick"]
                or shot["pose_sha256"]!=r["pose_sha256"] or shot["actors"]!=r["actors"]):raise ValueError("Shutter mismatch: "+name)
        for a in shot["actors"].values():
            raw=physical["poses"][a["model"]][p["link_order"][a["model"]].index(a["base_link"])]
            if raw[:3]!=a["base_xyz_m"]:raise ValueError("Actor lacks actual physical root")
    if r["views"]["fork"]["camera"]!=r["views"]["fork-before"]["camera"]:raise ValueError("Mixed finish comparison camera")
    print("PASS two mixed machine portraits and matched original finish, native resolution and physical registration")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("--output",type=Path,default=OPTICS)
    parser.add_argument("--cache",type=Path,default=ROOT/"build/mixed-floor-studio-assets");parser.add_argument("--stage-out",type=Path)
    parser.add_argument("--sample",type=int);parser.add_argument("--preview",action="store_true");parser.add_argument("--check",action="store_true")
    parser.add_argument("--provisional",type=Path,help="Read an actual commissioning pose stream for build-only preview")
    args=parser.parse_args()
    if args.provisional and not (args.preview or args.stage_out):parser.error("Commissioning frames may only be previewed")
    if args.preview and args.output.resolve()==OPTICS:parser.error("Specify a build folder for previews")
    if args.check:verify(args.output)
    elif args.stage_out:stage_only(args)
    else:photograph(args)
