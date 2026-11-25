"""Photograph both independently loaded trucks at native QNX sample 525."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from isaac_bridge.mixed_floor_studio import FORK,forklift,read,set_poses,sha
from isaac_bridge.check_endurance_media import jpeg_dimensions

RAW=ROOT/"results/endurance-v2/twin-forklift"
OUT=ROOT/"results/endurance-review/factory-square/twin-optics"
LENS={"eye_m":[4.84,-2.10,1.57],"aim_m":[.88,-.06,.395],"focal_mm":32.0,"aperture_mm":[36.,20.25]}
SIZE=(3840,2160)
SPP=160


def inputs():
    source=RAW/"native"
    trial=read(source/"trial.json");journal=read(source/"poses.json.gz");audit=read(RAW/"report.json")
    if (trial["mode"]!="QNX" or journal["run_id"]!=trial["run_id"] or audit["cases"]["native"]["run_id"]!=trial["run_id"]
        or audit["cases"]["native"]["longest_simultaneous_loaded_ascent_s"]<1.5):
        raise ValueError("Unexpected physical trial")
    frame=journal["frames"][524]
    if frame["seq"]!=525 or frame["time_s"]!=5.25:raise ValueError("Wrong physical time")
    with (source/"trace.csv").open(encoding="utf8",newline="") as f:row=list(csv.DictReader(f))[524]
    checkfiles={k:sha(source/k) for k in ("world.sdf","poses.json.gz","trace.csv","native.json","wire.json.gz")}
    if any(trial["files"][k]!=v for k,v in checkfiles.items()):raise ValueError("Trial signatures differ")
    checkfiles["../report.json"]=sha(RAW/"report.json")
    digest=hashlib.sha256(json.dumps(frame["poses"],separators=(",",":")).encode()).hexdigest()
    return trial["run_id"],journal["link_order"],frame,row,checkfiles,digest


def authorship():
    names=("isaac_bridge/capture_twin_forklift.py","isaac_bridge/forklift_casting.py","isaac_bridge/mixed_floor_studio.py",
        "isaac_bridge/industrial_gallery.py","isaac_bridge/industrial_racks.py","isaac_bridge/finish.py",
        "isaac_bridge/studio_atlas.py","isaac_bridge/product_motion.py","isaac_bridge/carrier_bodywork.py",
        "isaac_bridge/endurance_vehicle.py","isaac_bridge/industrial_vehicle.py")
    skin=read(ROOT/FORK)
    assets=(FORK,"results/vehicle-atlas/atlas.json",f"results/{skin['directory']}/poses.json.gz",
          "operator_ui/static/studio-assets.json.gz","assets/factory-optics/concrete_floor_02_diff_1k.jpg",
          "assets/factory-optics/concrete_floor_02_nor_gl_1k.jpg")
    return {k:sha(ROOT/k,True) for k in names},{k:sha(ROOT/k) for k in assets}


def warehouse(stage,cache):
    from pxr import Gf,UsdGeom,UsdLux
    from isaac_bridge.industrial_racks import apply_environment
    from isaac_bridge.industrial_gallery import lighting,textured,quad
    from isaac_bridge.finish import material,block
    from isaac_bridge.endurance_vehicle import stencil
    apply_environment(stage)
    UsdLux.DomeLight.Define(stage,"/World/Fill")
    UsdLux.DistantLight.Define(stage,"/World/Key")
    lighting(stage)
    floor=textured(stage,"TwinBayConcrete",dict(
        diffuseColor=ROOT/"assets/factory-optics/concrete_floor_02_diff_1k.jpg",
        normal=ROOT/"assets/factory-optics/concrete_floor_02_nor_gl_1k.jpg"),.71)
    quad(stage,"/World/Bays/Floor",[(-26,-8,0),(14,-8,0),(14,12,0),(-26,12,0)],floor,
         ((0,0),(20,0),(20,10),(0,10)))
    seam=material(stage,"TwinConcreteJoint",(.087,.088,.078),.88)
    cream=material(stage,"BayMarking",(.65,.60,.45),.71)
    amber=material(stage,"BaySafetyEdge",(.75,.39,.045),.61)
    for j,x in enumerate((-7.,-3.,.032,4.03,8.03)):
        block(stage,f"/World/Bays/JointX{j}",(x,0,.0004),(.006,20.,.0003),seam)
    for j,y in enumerate((-5.,-3.,0.,3.)):
        block(stage,f"/World/Bays/JointY{j}",(0,y,.0004),(40.,.006,.0003),seam)
    for label,y in (("A",-1.5),("B",1.5)):
        root="/World/Bays/"+label
        for i,s in enumerate((-1.,1.)):
            block(stage,root+f"/Edge{i}",(.75,y+s*.61,.0007),(2.20,.025,.0003),cream)
            for j,x in enumerate((-.34,1.84)):
                block(stage,root+f"/End{i}{j}",(x,y+s*.49,.00075),(.027,.25,.0003),amber)
        stencil(stage,root+"/Code",label,.20,lambda u,v:(2.00+v,y+.10-u,.001),cream)


def capture(output,cache):
    from isaacsim import SimulationApp
    app=SimulationApp(dict(headless=True,width=640,height=360,disable_viewport_updates=True,
                           multi_gpu=False,renderer="PathTracing",fast_shutdown=False))
    try:
        import carb,numpy as np
        import omni.timeline,omni.usd,omni.replicator.core as rep
        from pxr import Gf,Usd,UsdGeom
        from PIL import Image
        output.mkdir(exist_ok=True,parents=True);cache.mkdir(exist_ok=True,parents=True)
        if (output/"camera.json").exists():raise ValueError("Choose a new output folder")
        run,order,frame,row,checkfiles,digest=inputs()
        ctx=omni.usd.get_context();ctx.new_stage();stage=ctx.get_stage()
        stage.SetDefaultPrim(UsdGeom.Xform.Define(stage,"/World").GetPrim())
        UsdGeom.SetStageMetersPerUnit(stage,1.);UsdGeom.SetStageUpAxis(stage,UsdGeom.Tokens.z)
        warehouse(stage,cache)
        actors={};error=0.;paths_by_actor={}
        for bay in ("a","b"):
            donor={"rover":"forklift_"+bay,"pallet":"pallet_"+bay}
            paths={kind:{l:f"/World/Actors/{name}/{l}" for l in order[name]} for kind,name in donor.items()}
            forklift(stage,cache,paths)
            raw={kind:frame["poses"][name] for kind,name in donor.items()}
            registered,e=set_poses(stage,paths,{"poses":raw});error=max(error,e)
            for k,v in registered.items():
                name=donor[v["model"]]
                actors[name]=dict(link_count=v["link_count"],base_link=v["base_link"],base_xyz_m=v["base_xyz_m"],
                                  bay=bay,role="independent load" if v["model"]=="pallet" else "forklift")
                paths_by_actor[name]=paths[v["model"]]
        clock=omni.timeline.get_timeline_interface();clock.pause();clock.commit()
        rep.orchestrator.set_capture_on_play(False)
        cfg=carb.settings.get_settings()
        settings={"rendermode":"PathTracing","post/tonemap/op":4,"post/tonemap/filmIso":200.,
                  "post/tonemap/whitepoint":6300.,"post/aa/op":0,"post/dof/enabled":False,
                  "post/motionblur/enabled":False,"pathtracing/totalSpp":SPP,"pathtracing/spp":8,
                  "pathtracing/maxBounces":7,"pathtracing/optixDenoiser/enabled":True}
        for k,v in settings.items():cfg.set("/rtx/"+k,v)
        cam=UsdGeom.Camera.Define(stage,"/World/TwinCamera")
        matrix=Gf.Matrix4d().SetLookAt(Gf.Vec3d(*LENS["eye_m"]),Gf.Vec3d(*LENS["aim_m"]),Gf.Vec3d(0,0,1)).GetInverse()
        cam.AddTransformOp().Set(matrix);cam.CreateHorizontalApertureAttr(36.);cam.CreateVerticalApertureAttr(20.25)
        cam.CreateFocalLengthAttr(LENS["focal_mm"]);cam.CreateClippingRangeAttr((.04,120.))
        fr=cam.GetCamera(Usd.TimeCode.Default()).frustum
        proj=np.asarray(fr.ComputeViewMatrix())@np.asarray(fr.ComputeProjectionMatrix())
        bbox=UsdGeom.BBoxCache(Usd.TimeCode.Default(),["default","render"])
        for name,paths in paths_by_actor.items():
            points=[]
            for path in paths.values():
                bounds=bbox.ComputeWorldBound(stage.GetPrimAtPath(path)).ComputeAlignedRange()
                if not bounds.IsEmpty():points.extend([*bounds.GetCorner(j),1.] for j in range(8))
            ndc=np.asarray(points)@proj
            uv=.5+ndc[:,:2]/ndc[:,3,None]*[.5,-.5]
            if uv.min()<.015 or uv.max()>.985:raise ValueError(f"Actor clipping: {name}: {uv.min(axis=0)}, {uv.max(axis=0)}")
            actors[name]["image_bounds_uv"]=[uv.min(axis=0).tolist(),uv.max(axis=0).tolist()]
        product=rep.create.render_product(str(cam.GetPath()),SIZE)
        ann=rep.AnnotatorRegistry.get_annotator("rgb");ann.attach([product])
        for _ in range(15):app.update()
        rep.orchestrator.step(rt_subframes=SPP,delta_time=0,pause_timeline=True)
        image=np.ascontiguousarray(ann.get_data()[:,:,:3]);sample=image[::8,::8].astype(float)
        if image.shape!=(SIZE[1],SIZE[0],3) or clock.is_playing() or not 20<sample.mean()<215 or sample.std()<24:
            raise ValueError("Unusable shutter")
        file=output/"lift.jpg";Image.fromarray(image).save(file,quality=94,subsampling=0)
        web=output/"review.jpg"
        with Image.open(file) as master_image:
            master_image.resize((1440,810),Image.Resampling.LANCZOS).save(web,quality=87,optimize=True,progressive=True,smooth=10)
        ann.detach([product]);product.destroy()
        code,assets=authorship()
        doc=dict(schema="loadwise-twin-forklift-studio/1",run_id=run,seq=525,time_s=5.25,source_files=checkfiles,
            pose_sha256=digest,actors=actors,maximum_transform_error=error,code_sha256_lf=code,asset_sha256=assets,
            renderer="Isaac Sim 6.2 RTX PathTracing",settings=settings,spp=SPP,scope="The two forklifts and two free pallets follow recorded link poses. Warehouse, floor paint and lights are optical scenery.",
            gpu=subprocess.check_output(["nvidia-smi","--id=0","--query-gpu=name,driver_version","--format=csv,noheader"],text=True).strip(),
            web_view=dict(file=web.name,sha256=sha(web),width=1440,height=810,source_sha256=sha(file),
                          resampling="Lanczos",jpeg_quality=87,progressive=True,jpeg_smooth=10),
            view=dict(file=file.name,sha256=sha(file),width=SIZE[0],height=SIZE[1],**LENS,
                rgb_mean=sample.mean(axis=(0,1)).tolist(),rgb_std=float(sample.std()),
                pallet_clearances_m={k:float(row[k+"_bottom_m"]) for k in ("a","b")}))
        (output/"camera.json").write_bytes((json.dumps(doc,indent=2,allow_nan=False)+"\n").encode())
        print("SHUTTER",run,sha(file),flush=True)
    finally:app.close()


def verify(folder):
    run,order,frame,row,files,digest=inputs();r=read(folder/"camera.json");view=r["view"]
    if not (r["schema"]=="loadwise-twin-forklift-studio/1" and r["run_id"]==run and r["seq"]==525 and r["time_s"]==5.25
            and r["source_files"]==files and r["pose_sha256"]==digest and r["maximum_transform_error"]<1e-7
            and (r["code_sha256_lf"],r["asset_sha256"])==authorship() and set(r["actors"])==set(order)
            and (view["width"],view["height"])==jpeg_dimensions(folder/"lift.jpg")==SIZE and view["sha256"]==sha(folder/"lift.jpg")
            and all(view[k]==v for k,v in LENS.items()) and r["spp"]==SPP and "RTX 5080" in r["gpu"]):
        raise ValueError("Twin-bay photographic provenance")
    web=r["web_view"]
    if (web["file"]!="review.jpg" or web["sha256"]!=sha(folder/"review.jpg") or web["source_sha256"]!=view["sha256"]
        or (web["width"],web["height"])!=jpeg_dimensions(folder/"review.jpg") or (web["width"],web["height"])!=(1440,810)
        or web["resampling"]!="Lanczos" or web["jpeg_quality"]!=87 or not web["progressive"] or web["jpeg_smooth"]!=10):
        raise ValueError("Web rendition does not match the registered 4K photograph")
    for name,obj in r["actors"].items():
        if obj["link_count"]!=len(order[name]) or obj["base_xyz_m"]!=frame["poses"][name][order[name].index(obj["base_link"])][:3]:
            raise ValueError("Physical actor")
    print("PASS native sample 525 / 5.25s, 4K, two machine rigs and two free pallets")


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out",type=Path,default=OUT);cli.add_argument("--cache",type=Path,default=ROOT/"build/twin-forklift-materials")
    cli.add_argument("--check",action="store_true")
    args=cli.parse_args()
    if args.check:verify(args.out)
    else:capture(args.out,args.cache.resolve())
