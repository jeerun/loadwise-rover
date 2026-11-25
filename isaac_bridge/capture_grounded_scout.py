"""Capture the shared production materials on a verified dual-wheel-contact, post-landing pose."""
import argparse
import base64
import gzip
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from gazebo_bridge.crossing_contacts import decode
from isaac_bridge.capture_hop_production import CODE,HOP,MESH,PACKAGE,UHD,read,witness
from isaac_bridge.capture_scout_grip import ASSETS,assemble,digest,jpeg_dimensions

FINISH=ROOT/"assets/factory-optics/rover-finish-v1/materials.json"
BASE=PACKAGE/"production/production-camera.json"
SOURCES=(*CODE,"isaac_bridge/scout_material_studio.py","isaac_bridge/capture_grounded_scout.py","gazebo_bridge/crossing_contacts.py")
CAMERAS={
    "hero":dict(eye_m=[1.72,-1.94,.420],target_m=[.020,0,.368],focal_length_mm=51.),
    "detail":dict(eye_m=[-.89,-.95,.165],target_m=[.012,-.32,.165],focal_length_mm=53.)}


def physical():
    receipt,_,_,model,frames=read()
    row=frames[-1]
    assert row["time_s"]>=5.5 and receipt["outcome"]["terminal_balance"] and row["telemetry"]["min_foot_z_m"]>.09
    assert (row["session_id"],row["seq"],row["time_s"])==(receipt["run_id"],150,6.)
    events={}
    for payload in json.loads(gzip.decompress((HOP/"contact-packets.json.gz").read_bytes())):
        for e in decode(base64.b64decode(payload,validate=True)):
            if abs(e["sim_s"]-row["time_s"])>1e-7 or e["points"]<1:continue
            a=e["collision1"]["name"];b=e["collision2"]["name"]
            for side in ("left","right"):
                if any(n.endswith("::"+side+"::tire") for n in (a,b)) and any("floor::" in n for n in (a,b)):
                    event=dict(time_s=e["sim_s"],left_collision=a,right_collision=b,contact_points=e["points"])
                    if side not in events or events[side]["contact_points"]<e["points"]:events[side]=event
    assert set(events)=={"left","right"}
    spec=json.loads(FINISH.read_bytes())
    for finish in spec["finishes"].values():
        for key in ("roughness","normal"):
            r=finish[key];assert digest(FINISH.parent/r["file"])==r["sha256"]
    assert digest(MESH)==json.loads(BASE.read_bytes())["mechanism_sha256"]
    return receipt,row,model,spec,events


def source_sha():
    return {n:hashlib.sha256((ROOT/n).read_bytes().replace(b"\r\n",b"\n")).hexdigest() for n in SOURCES}


def capture(folder,preview):
    receipt,row,model,spec,contacts=physical()
    hashes=source_sha();model_hash=digest(MESH);finish_hash=digest(FINISH)
    from isaacsim import SimulationApp
    out=folder;out.mkdir(parents=True,exist_ok=False)
    app=SimulationApp(dict(headless=True,width=640,height=360,disable_viewport_updates=True,fast_shutdown=False,multi_gpu=False,renderer="PathTracing"))
    try:
        import carb,numpy as np,omni.timeline,omni.usd,omni.replicator.core as rep
        from PIL import Image
        from pxr import Gf,Usd,UsdGeom
        from isaac_bridge.product_motion import rigid
        from isaac_bridge.scout_factory_station import station
        from isaac_bridge.scout_material_studio import bind_finish,production_light
        ctx=omni.usd.get_context();ctx.new_stage();stage=ctx.get_stage();clock=omni.timeline.get_timeline_interface()
        clock.pause();clock.commit();rep.orchestrator.set_capture_on_play(False)
        cfg=carb.settings.get_settings()
        settings={"rendermode":"PathTracing","pathtracing/spp":8,"pathtracing/maxBounces":9,"pathtracing/optixDenoiser/enabled":True,
                  "post/tonemap/op":4,"post/tonemap/filmIso":225.,"post/tonemap/whitepoint":5900.,"post/dof/enabled":False,
                  "post/motionblur/enabled":False,"post/aa/op":0}
        for k,v in settings.items():cfg.set("/rtx/"+k,v)
        with tempfile.TemporaryDirectory(dir=ROOT/"build",ignore_cleanup_errors=True) as tmp:
            ops,_,scene=assemble(stage,model,Path(tmp),set(row["links"])-{"floor"},CAMERAS["hero"])
            scene["station"]=station(stage,Path(tmp));lighting=production_light(stage)
            materials=bind_finish(stage,model,spec,FINISH.parent,ROOT)
            maxerr=0.;cloud=[]
            for key,pose in zip(row["links"],row["poses"],strict=True):
                if key not in ops:continue
                expected=rigid(pose);op=ops[key];op.Set(Gf.Matrix4d(expected.tolist()))
                link=op.GetAttr().GetPrim()
                actual=np.array(UsdGeom.Xformable(link).ComputeLocalToWorldTransform(Usd.TimeCode.Default()))
                maxerr=max(maxerr,float(np.max(np.abs(actual-expected))))
                for prim in link.GetChildren():
                    if prim.IsA(UsdGeom.Mesh):
                        xyz=np.array(UsdGeom.Mesh(prim).GetPointsAttr().Get());cloud.append(np.c_[xyz,np.ones(len(xyz))]@actual)
            assert maxerr<1e-8
            cloud=np.concatenate(cloud)
            dim=(1600,900) if preview else UHD
            prod=rep.create.render_product("/World/PickupCamera",dim)
            color=rep.AnnotatorRegistry.get_annotator("rgb");color.attach([prod])
            photos={}
            for name,view in CAMERAS.items():
                camera=UsdGeom.Camera.Get(stage,"/World/PickupCamera")
                mat=Gf.Matrix4d().SetLookAt(Gf.Vec3d(*view["eye_m"]),Gf.Vec3d(*view["target_m"]),Gf.Vec3d(0,0,1)).GetInverse()
                UsdGeom.Xformable(camera).GetOrderedXformOps()[0].Set(mat);camera.CreateFocalLengthAttr(view["focal_length_mm"])
                frustum=camera.GetCamera(Usd.TimeCode.Default()).frustum
                v=cloud@np.array(frustum.ComputeViewMatrix())@np.array(frustum.ComputeProjectionMatrix())
                screen=v[:,:2]/v[:,3,None]*[.5,-.5]+.5;lo=screen.min(axis=0);hi=screen.max(axis=0)
                # A full portrait must include the complete real machine, its
                # two grounded tyres and the tips of the open pickup arms.
                if name=="hero" and (np.min(lo)<.008 or np.max(hi)>.992):
                    raise ValueError("Full portrait clips the registered vehicle: "+str((lo,hi)))
                for _ in range(8):app.update()
                spp=72 if preview else (512 if name=="hero" else 576)
                cfg.set("/rtx/pathtracing/totalSpp",spp);app.update();t=time.perf_counter()
                rep.orchestrator.step(rt_subframes=spp//8,delta_time=0.,wait_for_render=True)
                elapsed=time.perf_counter()-t;px=np.ascontiguousarray(np.asarray(color.get_data())[:,:,:3])
                assert px.shape==(dim[1],dim[0],3) and px.dtype==np.uint8 and px[::8,::8].std()>18 and not clock.is_playing()
                dest=out/("hero.jpg" if name=="hero" else "drive-detail.jpg");Image.fromarray(px).save(dest,quality=97,subsampling=0)
                photos[name]=dict(**witness(row),file=dest.name,sha256=digest(dest),width=dim[0],height=dim[1],
                                  samples_setting=spp,render_wall_s=elapsed,full_vehicle_screen_bounds=[lo.tolist(),hi.tolist()],
                                  camera=dict(**view,world_matrix=np.array(mat).tolist(),horizontal_aperture_mm=36.,vertical_aperture_mm=20.25))
                print("Grounded photographic exposure",name,row["seq"],round(elapsed,2),flush=True)
            color.detach([prod]);prod.destroy()
            if preview:return
            assert model_hash==digest(MESH) and finish_hash==digest(FINISH)
            info=dict(**photos,schema="loadwise-grounded-product-studio/1",mode=receipt["mode"],run_id=receipt["run_id"],
                      source=HOP.relative_to(ROOT).as_posix(),physical_model=receipt["model"],source_files_sha256=receipt["recorded_sha256"],
                      mechanism_sha256=model_hash,comparison_receipt_sha256=digest(BASE),material_receipt_sha256=finish_hash,
                      material_receipt=FINISH.relative_to(ROOT).as_posix(),bound_mesh_batches=materials,tire_contacts=contacts,
                      code_sha256_lf=hashes,static_assets_sha256={n:digest(ROOT/n) for n in (*ASSETS,"assets/factory-optics/concrete_floor_02_nor_gl_1k.jpg")},
                      renderer="Isaac Sim 6.2 PathTracing",settings=settings,lights=lighting,scene=scene,worst_transform_error=maxerr,
                      gpu=subprocess.check_output(["nvidia-smi","--id=0","--query-gpu=name,driver_version,memory.total","--format=csv,noheader"],text=True).strip())
            (out/"studio-camera.json").write_text(json.dumps(info,indent=2,allow_nan=False)+"\n",encoding="utf8",newline="\n")
            ctx.close_stage()
    finally:app.close()


def verify(folder):
    if not __debug__:raise RuntimeError("Verification requires Python assertions")
    receipt,row,model,spec,contacts=physical();d=json.loads((folder/"studio-camera.json").read_bytes())
    assert d["source_files_sha256"]==receipt["recorded_sha256"] and d["run_id"]==receipt["run_id"] and d["code_sha256_lf"]==source_sha()
    assert d["tire_contacts"]==contacts and d["mechanism_sha256"]==digest(MESH) and d["material_receipt_sha256"]==digest(FINISH)
    assert d["comparison_receipt_sha256"]==digest(BASE) and set(d["bound_mesh_batches"])==set(spec["bindings"]) and d["worst_transform_error"]<1e-8
    assert all(digest(ROOT/n)==v for n,v in d["static_assets_sha256"].items()) and d["mode"]==receipt["mode"]
    for name in CAMERAS:
        shot=d[name];assert jpeg_dimensions(folder/shot["file"])==UHD and digest(folder/shot["file"])==shot["sha256"]
        assert all(shot[k]==v for k,v in witness(row).items()) and all(shot["camera"][k]==v for k,v in CAMERAS[name].items())
    lo,hi=d["hero"]["full_vehicle_screen_bounds"];assert min(lo)>=.008 and max(hi)<=.992
    print(json.dumps(dict(run=receipt["run_id"],time_s=row["time_s"],physical_tire_contacts=contacts,material_count=len(spec["bindings"]),hero_bounds=[lo,hi])))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);g=p.add_mutually_exclusive_group(required=True)
    g.add_argument("--output",type=Path);g.add_argument("--verify",type=Path);p.add_argument("--preview",action="store_true");args=p.parse_args()
    if args.verify:verify(args.verify)
    else:capture(args.output,args.preview)
