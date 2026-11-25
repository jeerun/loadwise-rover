"""Photograph the source-matched, raised-offset four-wheel carrier during the native QNX turn."""
import argparse
import csv
import gzip
import hashlib
import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from isaac_bridge.capture_endurance import LINKS,recording,sha
from isaac_bridge.capture_working_hall import ASSETS,HDR,PRODUCERS,UHD,install_lights,place
from isaac_bridge.check_endurance_media import jpeg_dimensions

SOURCE=ROOT/"results/endurance-v2/native/raised_offset-adaptive"
ORIGINAL=ROOT/"results/endurance-review/media.json"
TIME=2.54
CAMERA={"eye_local_m":[2.41,-1.77,.70],"target_local_m":[.035,-.045,.374],"focal_mm":46.,"aperture_mm":36.}
CODE=(*PRODUCERS,"isaac_bridge/capture_carrier_nose.py","isaac_bridge/carrier_bodywork.py")


def physical():
    native,mission,sample,trace,info=recording(SOURCE)
    pose,phase=sample(TIME);seq=phase["command_seq"]
    assert (seq,pose["step"],phase["reason"])==(183,2540,"TURN")
    with gzip.open(SOURCE/"packets.csv.gz","rt",encoding="utf8",newline="") as fp:
        matches=[r["datagram_ascii"] for r in csv.DictReader(fp) if r["direction"]=="rx" and
                 r["datagram_ascii"].split()[:4]==["LW3","C",native["run_id"],str(seq)]]
    assert len(set(matches))==1 and float(matches[0].split()[8])==phase["approved_mps"]
    old=json.loads(ORIGINAL.read_bytes())["hero"]
    assert old["run_id"]==native["run_id"] and old["physical_step"]==pose["step"] and old["command_seq"]==seq
    obs=next(row for row in trace if float(row["time_s"])==TIME)
    proof=dict(run_id=native["run_id"],seq=seq,time_s=TIME,physical_step=pose["step"],profile=native["profile"],policy=native["policy"],
               approved_mps=phase["approved_mps"],measured_mps=float(obs["speed_mps"]),reason=phase["reason"],native_reply=matches[0],
               model_id=native["model_id"],model_sha256=native["model_sha256"],guest=native["guest_identity"],
               pose_sha256=hashlib.sha256(json.dumps(pose["poses"],separators=(",",":")).encode()).hexdigest(),
               source=SOURCE.relative_to(ROOT).as_posix(),source_files_sha256=info["files_sha256"],
               native_receipt_sha256=sha(SOURCE/"native.json"),historical_photo=old,historical_media_sha256=sha(ORIGINAL))
    return pose,proof


def code():
    return {k:hashlib.sha256((ROOT/k).read_bytes().replace(b"\r\n",b"\n")).hexdigest() for k in CODE}


def capture(out,preview):
    pose,proof=physical()
    sources=code()
    from isaacsim import SimulationApp
    out.mkdir(parents=True,exist_ok=False)
    app=SimulationApp(dict(headless=True,width=640,height=360,disable_viewport_updates=True,multi_gpu=False,fast_shutdown=False,renderer="PathTracing"))
    try:
        import carb,numpy as np,omni.replicator.core as rep,omni.timeline,omni.usd
        from PIL import Image
        from pxr import Gf,Sdf,Usd,UsdGeom,UsdLux
        from isaac_bridge.endurance_vehicle import stage_for_profile
        from isaac_bridge.working_hall import build
        from isaac_bridge.working_hall_vehicles import finish_carrier
        from isaac_bridge.carrier_bodywork import fit_front_module
        ctx=omni.usd.get_context();ctx.new_stage();stage=ctx.get_stage()
        with tempfile.TemporaryDirectory(dir=ROOT/"build",prefix="carrier-front-",ignore_cleanup_errors=True) as tmp:
            source=stage_for_profile(proof["profile"]);asset=Path(tmp)/"carrier.usdc";source.GetRootLayer().Export(str(asset))
            stage.SetDefaultPrim(UsdGeom.Xform.Define(stage,"/World").GetPrim())
            UsdGeom.SetStageMetersPerUnit(stage,1.);UsdGeom.SetStageUpAxis(stage,UsdGeom.Tokens.z)
            hall=build(stage);lighting=install_lights(stage)
            root="/World/Cell/Carrier_a";UsdGeom.Xform.Define(stage,root).GetPrim().GetReferences().AddReference(str(asset),"/World")
            dress=finish_carrier(stage,root,proof["profile"],"a",ASSETS);nose=fit_front_module(stage,root)
            ops=[UsdGeom.Xformable(stage.GetPrimAtPath(root+"/Rover/"+k)).GetOrderedXformOps() for k in LINKS]
            err=place(stage,{"a":ops},{"poses_a":pose["poses"]})
            body=UsdGeom.Xformable(stage.GetPrimAtPath(root+"/Rover/base")).ComputeLocalToWorldTransform(Usd.TimeCode.Default())
            def world(p):return body.Transform(Gf.Vec3d(*p))
            eye=world(CAMERA["eye_local_m"]);target=world(CAMERA["target_local_m"])
            # A reflected inspection strip defines the stamped nose surface and
            # the near wheel's curvature in the daylight of the recorded route.
            for name,pos,dim,intensity,col in [("ServiceWindow",(.91,-1.73,1.41),(1.06,.48),5800.,(.87,.94,1.)),
                                              ("CastingRim",(.66,1.13,1.26),(.32,1.08),8500.,(1.,.83,.65))]:
                light=UsdLux.RectLight.Define(stage,"/World/ProductLights/"+name)
                light.CreateWidthAttr(dim[0]);light.CreateHeightAttr(dim[1]);light.CreateIntensityAttr(intensity);light.CreateColorAttr(col)
                light.GetPrim().CreateAttribute("visibleInPrimaryRay",Sdf.ValueTypeNames.Bool).Set(False)
                light.AddTransformOp().Set(Gf.Matrix4d().SetLookAt(world(pos),world((.14,0,.27)),Gf.Vec3d(0,0,1)).GetInverse())
            cam=UsdGeom.Camera.Define(stage,"/World/ProductCamera")
            mat=Gf.Matrix4d().SetLookAt(eye,target,Gf.Vec3d(0,0,1)).GetInverse();cam.AddTransformOp().Set(mat)
            cam.CreateHorizontalApertureAttr(36.);cam.CreateVerticalApertureAttr(20.25);cam.CreateFocalLengthAttr(CAMERA["focal_mm"])
            cam.CreateClippingRangeAttr((.025,80))
            frustum=cam.GetCamera(Usd.TimeCode.Default()).frustum
            rng=UsdGeom.BBoxCache(Usd.TimeCode.Default(),["default","render"]).ComputeWorldBound(stage.GetPrimAtPath(root+"/Rover")).ComputeAlignedRange()
            points=np.array([list(rng.GetCorner(i))+[1.] for i in range(8)])
            points=points@np.array(frustum.ComputeViewMatrix())@np.array(frustum.ComputeProjectionMatrix())
            uv=points[:,:2]/points[:,3,None]*[.5,-.5]+.5;bounds=[uv.min(axis=0).tolist(),uv.max(axis=0).tolist()]
            assert min(bounds[0])>.015 and max(bounds[1])<.985,bounds
            clock=omni.timeline.get_timeline_interface();clock.pause();clock.commit();rep.orchestrator.set_capture_on_play(False)
            dim=(1600,900) if preview else UHD;spp=72 if preview else 560
            settings={"rendermode":"PathTracing","pathtracing/spp":8,"pathtracing/totalSpp":spp,"pathtracing/maxBounces":9,
                      "pathtracing/optixDenoiser/enabled":True,"post/tonemap/op":4,"post/tonemap/filmIso":205.,
                      "post/tonemap/whitepoint":6150.,"post/dof/enabled":False,"post/motionblur/enabled":False,"post/aa/op":0}
            for k,v in settings.items():carb.settings.get_settings().set("/rtx/"+k,v)
            prod=rep.create.render_product(str(cam.GetPath()),dim);rgb=rep.AnnotatorRegistry.get_annotator("rgb");rgb.attach([prod])
            for _ in range(10):app.update()
            start=time.perf_counter();rep.orchestrator.step(rt_subframes=spp//8,delta_time=0,wait_for_render=True)
            elapsed=time.perf_counter()-start;arr=np.ascontiguousarray(rgb.get_data()[:,:,:3]);sub=arr[::8,::8]
            assert arr.shape==(dim[1],dim[0],3) and sub.std()>23 and 25<sub.mean()<214 and not clock.is_playing()
            path=out/"hero.jpg";Image.fromarray(arr).save(path,quality=97,subsampling=0)
            rgb.detach([prod]);prod.destroy()
            if not preview:
                # The independently downloadable inspection uses exact native pixels
                # from the delivered photograph, with no enlargement or sharpening.
                center=np.array([*world((.476,0,.155)),1.])@np.array(frustum.ComputeViewMatrix())@np.array(frustum.ComputeProjectionMatrix())
                u,v=center[:2]/center[3]*[.5,-.5]+.5
                cw,ch=1280,720;x=int(round(u*dim[0]-cw/2));y=int(round(v*dim[1]-ch/2))
                assert x>=0 and y>=0 and x+cw<=dim[0] and y+ch<=dim[1]
                crop=out/"nose-detail.png"
                with Image.open(path) as encoded:encoded.convert('RGB').crop((x,y,x+cw,y+ch)).save(crop)
                assert sources==code()
                info=dict(**proof,schema="loadwise-carrier-product-portrait/1",mode="RECORDED REPLAY",file=path.name,
                          sha256=sha(path),width=dim[0],height=dim[1],renderer="Isaac Sim 6.2 PathTracing",render_wall_s=elapsed,
                          gpu=subprocess.check_output(["nvidia-smi","--id=0","--query-gpu=name,driver_version,memory.total","--format=csv,noheader"],text=True).strip(),
                          camera=dict(**CAMERA,eye_world_m=list(eye),target_world_m=list(target),world_matrix=np.array(mat).tolist(),vehicle_bounds=bounds),
                          settings=settings,lights=lighting,source_materials_sha256={p:sha(ROOT/p) for p in sorted(set(hall["surface_assets"])|{HDR})},
                          original_wheel_assembly=dress,front_assembly=nose,hall=hall,registered_links=list(LINKS),worst_transform_error=err,
                          front_crop_px=[x,y,cw,ch],detail=dict(file=crop.name,sha256=sha(crop),width=cw,height=ch,origin_px=[x,y],
                                      source_sha256=sha(path),format="Native 1:1 crop from decoded hero JPEG"),code_sha256_lf=sources)
                (out/"camera.json").write_text(json.dumps(info,indent=2,allow_nan=False)+"\n",encoding="utf8",newline="\n")
        ctx.close_stage()
    except BaseException:
        import traceback
        traceback.print_exc();sys.stderr.flush()
        if "ctx" in locals():ctx.close_stage()
        raise
    finally:app.close()


def check(folder):
    if not __debug__:raise RuntimeError("Run the checker with assertions enabled")
    _,proof=physical();d=json.loads((folder/"camera.json").read_bytes())
    assert all(d[k]==v for k,v in proof.items()) and d["mode"]=="RECORDED REPLAY" and d["schema"]=="loadwise-carrier-product-portrait/1"
    assert (d["width"],d["height"])==jpeg_dimensions(folder/d["file"])==UHD and sha(folder/d["file"])==d["sha256"]
    assert d["registered_links"]==list(LINKS) and d["worst_transform_error"]<1e-7 and d["code_sha256_lf"]==code()
    assert d["original_wheel_assembly"]["profile"]==proof["profile"] and d["front_assembly"]
    assert all(sha(ROOT/n)==v for n,v in d["source_materials_sha256"].items())
    assert all(d["camera"][k]==v for k,v in CAMERA.items())
    detail=d["detail"];x,y=detail["origin_px"]
    assert detail["source_sha256"]==d["sha256"] and sha(folder/detail["file"])==detail["sha256"]
    assert (detail["width"],detail["height"])==(1280,720) and 0<=x<=UHD[0]-1280 and 0<=y<=UHD[1]-720
    assert d["front_crop_px"]==[x,y,1280,720]
    with (folder/detail["file"]).open('rb') as f:
        header=f.read(24)
    assert header[:8]==b'\x89PNG\r\n\x1a\n' and int.from_bytes(header[16:20],'big')==1280 and int.from_bytes(header[20:24],'big')==720
    print(json.dumps({k:d[k] for k in ("run_id","seq","physical_step","time_s","approved_mps","width","height","sha256")}))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);g=p.add_mutually_exclusive_group(required=True)
    g.add_argument("--output",type=Path);g.add_argument("--verify",type=Path);p.add_argument("--preview",action="store_true");a=p.parse_args()
    if a.verify:check(a.verify)
    else:capture(a.output,a.preview)
