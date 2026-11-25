"""Compare the factory shell with the frozen optical rig at identical measured poses."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from isaac_bridge.capture_recovery_contact import ASSETS, HOP, SCRIPTS, source
from isaac_bridge.capture_scout_grip import assemble,digest,encode_info,jpeg_dimensions

PACKAGE=HOP.parent
MESH=PACKAGE/"production-mechanism.json.gz"
BASE=PACKAGE/"apex-camera.json"
CODE=(*SCRIPTS,"isaac_bridge/industrial_shoulder_lighting.py","isaac_bridge/capture_hop_production.py")
UHD=(3840,2160)
FILM=(1920,1080)
TILES=(1280,720)
# Documented before rendering. Sample distant wall, inventory and floor
# outside the subject's silhouette. The pin/key light audit is separate.
PATCHES={"left_wall":(.025,.33,.095,.47),"back_shelves":(.844,.175,.955,.280),"left_floor":(.020,.877,.130,.957)}


def files():
    return {n:hashlib.sha256((ROOT/n).read_bytes().replace(b"\r\n",b"\n")).hexdigest() for n in CODE}


def read():
    receipt,apex,_=source(True)
    before=json.loads(BASE.read_bytes())
    assert (before["run_id"],before["seq"],before["time_s"])==(apex["session_id"],apex["seq"],apex["time_s"])
    assert before["sha256"]==digest(PACKAGE/before["file"]) and before["source_files_sha256"]==receipt["recorded_sha256"]
    assert jpeg_dimensions(PACKAGE/before["file"])==UHD
    model=json.loads(gzip.decompress(MESH.read_bytes()))
    for field,name in (("source_geometry_sha256","geometry.json"),("source_world_sha256","world.sdf"),("source_poses_sha256","frames.ndjson.gz")):
        assert model[field]==digest(HOP/name),field
    assert model["run_id"]==receipt["run_id"] and {i["link"] for i in model["instances"]}==set(apex["links"])-{"floor"}
    rows=[json.loads(line) for line in gzip.decompress((HOP/"frames.ndjson.gz").read_bytes()).splitlines()]
    return receipt,apex,before,model,rows


def witness(row):
    return dict(seq=row["seq"],time_s=row["time_s"],telemetry=row["telemetry"],
                pose_sha256=hashlib.sha256(json.dumps(row["poses"],separators=(",",":")).encode()).hexdigest())


def reference_staff(stage):
    from isaac_bridge.finish import material,shell
    # Same floor registration as the archived take, including its gradations.
    base=material(stage,"ImpactGuide",(.25,.31,.32),.36,.68)
    paint=material(stage,"StaffCoating",(.37,.39,.38),.61,.28)
    black=material(stage,"StaffInk",(.035,.045,.040),.65)
    x,y=-.16,1.03
    shell(stage,"/World/FloorStaffFoot",(x,y,.006),(.085,.074,.012),.002,base)
    shell(stage,"/World/FloorStaff",(x,y,.149),(.007,.055,.274),.001,paint)
    for i in range(2,29):
        width=.034 if i%5==0 else .015
        shell(stage,f"/World/StaffGrad{i}",(x+.0037,y+.027-width/2,i*.010),
              (.0006,width,.0012 if i%5==0 else .0007),.0001,black)


def compare(raw,before):
    import numpy as np
    from PIL import Image
    original=np.asarray(Image.open(PACKAGE/before["file"]).convert("RGB"))
    metrics={}
    for name,box in PATCHES.items():
        x0,y0,x1,y1=[round(p*s) for p,s in zip(box,(*UHD,*UHD))]
        delta=np.abs(raw[y0:y1,x0:x1].astype(np.int16)-original[y0:y1,x0:x1])
        median,p95=np.percentile(delta,[50,95])
        if median>5 or p95>18:raise ValueError(f"Fixed distant {name} differs from the original exposure: median {median}, p95 {p95}")
        metrics[name]=dict(pixel_box=[x0,y0,x1,y1],median_absolute_rgb=float(median),p95_absolute_rgb=float(p95))
    return metrics


def capture(out,encoder,preview):
    optical_digest=digest(MESH)
    receipt,apex,before,model,rows=read()
    if optical_digest!=digest(MESH):raise ValueError("Optical source changed during scene preparation")
    hashes=files()
    out.mkdir(parents=True,exist_ok=False)
    from isaacsim import SimulationApp
    app=SimulationApp(dict(headless=True,width=640,height=360,disable_viewport_updates=True,multi_gpu=False,fast_shutdown=False,renderer="PathTracing"))
    try:
        import carb,numpy as np,omni.usd,omni.timeline,omni.replicator.core as rep
        from PIL import Image
        from pxr import Gf,Sdf,Usd,UsdGeom,UsdLux
        from isaac_bridge.industrial_shoulder_lighting import assembly_backdrop
        from isaac_bridge.product_motion import rigid
        from isaac_bridge.scout_factory_station import station
        ctx=omni.usd.get_context();ctx.new_stage();stage=ctx.get_stage()
        timeline=omni.timeline.get_timeline_interface();timeline.pause();timeline.commit();rep.orchestrator.set_capture_on_play(False)
        cfg=carb.settings.get_settings()
        settings={"rendermode":"PathTracing","pathtracing/spp":8,"pathtracing/totalSpp":320,"pathtracing/maxBounces":8,
                  "pathtracing/optixDenoiser/enabled":True,"post/tonemap/op":4,"post/tonemap/whitepoint":6200.,
                  "post/tonemap/filmIso":225.,"post/dof/enabled":False,"post/motionblur/enabled":False,"post/aa/op":0}
        for k,v in settings.items():cfg.set("/rtx/"+k,v)
        with tempfile.TemporaryDirectory(dir=ROOT/"build",ignore_cleanup_errors=True) as tmp:
            calibrated=before["camera"]
            match={key:calibrated[key] for key in ("eye_m","target_m","focal_length_mm")}
            ops,_,scene=assemble(stage,model,Path(tmp),set(apex["links"])-{"floor"},match)
            scene["station"]=station(stage,Path(tmp));assert scene["station"]==before["station"]
            reference_staff(stage)
            def place(frame):
                err=0.
                for link,pose in zip(frame["links"],frame["poses"],strict=True):
                    if link not in ops:continue
                    expected=rigid(pose);op=ops[link];op.Set(Gf.Matrix4d(expected.tolist()))
                    actual=np.array(UsdGeom.Xformable(op.GetAttr().GetPrim()).ComputeLocalToWorldTransform(Usd.TimeCode.Default()))
                    err=max(err,float(np.max(np.abs(expected-actual))))
                if err>1e-8:raise ValueError("Transform changed by optical shell")
                return err
            def sensor(size):
                prod=rep.create.render_product("/World/PickupCamera",size)
                rgb=rep.AnnotatorRegistry.get_annotator("rgb");rgb.attach([prod])
                for _ in range(7):app.update()
                return prod,rgb
            def expose(rgb,size,spp):
                cfg.set("/rtx/pathtracing/totalSpp",spp);app.update();start=time.perf_counter()
                rep.orchestrator.step(rt_subframes=spp//8,delta_time=0.,wait_for_render=True)
                px=np.ascontiguousarray(np.asarray(rgb.get_data())[:,:,:3])
                if (px.shape!=(size[1],size[0],3) or px.dtype!=np.uint8 or px[::9,::9].std()<15 or
                        cfg.get("/rtx/rendermode")!="PathTracing" or timeline.is_playing()):
                    raise ValueError("Optical sensor readback differs from the registered capture")
                return px,time.perf_counter()-start
            def camera(view):
                c=UsdGeom.Camera.Get(stage,"/World/PickupCamera")
                xf=UsdGeom.Xformable(c).GetOrderedXformOps()[0]
                xf.Set(Gf.Matrix4d().SetLookAt(Gf.Vec3d(*view["eye_m"]),Gf.Vec3d(*view["target_m"]),Gf.Vec3d(0,0,1)).GetInverse())
                c.CreateFocalLengthAttr(view["focal_length_mm"])
                return dict(**view,world_matrix=np.array(c.ComputeLocalToWorldTransform(Usd.TimeCode.Default())).tolist(),
                            horizontal_aperture_mm=float(c.GetHorizontalApertureAttr().Get()),vertical_aperture_mm=float(c.GetVerticalApertureAttr().Get()))
            def photograph(view,name,spp,size):
                camera_data=camera(view);prod,rgb=sensor(size);px,wall=expose(rgb,size,spp)
                dest=out/name;Image.fromarray(px).save(dest,quality=97,subsampling=0)
                rgb.detach([prod]);prod.destroy()
                print("Photographed",name,size,spp,round(wall,2),flush=True)
                return dict(**witness(apex),file=name,sha256=digest(dest),width=size[0],height=size[1],samples_setting=spp,
                            camera=camera_data,render_wall_s=wall),px
            transform_error=place(apex)
            if preview:
                photograph(match,"preview.jpg",64,(1600,900))
                return
            photo,px=photograph(match,"production-apex.jpg",320,UHD)
            patch=compare(px,before);del px
            sheet=Image.new("RGB",(3840,720));prod,rgb=sensor(TILES);records=[]
            for i,archived in enumerate(before["sequence"]["frames"]):
                f=rows[archived["seq"]-1];record=witness(f)
                assert record==archived;transform_error=max(transform_error,place(f))
                px,_=expose(rgb,TILES,96);sheet.paste(Image.fromarray(px),(1280*i,0));records.append(record)
            dest=out/"jump-sequence.jpg";sheet.save(dest,quality=96,subsampling=0)
            rgb.detach([prod]);prod.destroy()
            sequence=dict(file=dest.name,sha256=digest(dest),width=3840,height=720,panel_size=list(TILES),frames=records)
            # Observe the entire launch cycle at normal speed with the original
            # physics clock. No held image is duplicated to extend the event.
            chosen=[r for r in rows if 1.12-1e-8<=r["time_s"]<=2.80+1e-8]
            film=out/"powered-jump.mp4";times=[];prod,rgb=sensor(FILM)
            args=[str(encoder),"-nostdin","-v","error","-f","rawvideo","-pix_fmt","rgb24","-s","1920x1080","-r","25","-i","-",
                  "-an","-c:v","libx264","-crf","15","-preset","fast","-pix_fmt","yuv420p","-movflags","+faststart",str(film)]
            with subprocess.Popen(args,stdin=subprocess.PIPE) as process:
                try:
                    for f in chosen:
                        transform_error=max(transform_error,place(f));px,elapsed=expose(rgb,FILM,40);times.append(elapsed)
                        process.stdin.write(px.tobytes())
                finally:process.stdin.close()
                if process.wait()!=0:raise RuntimeError("Short launch film encode failed")
            rgb.detach([prod]);prod.destroy()
            movie=dict(file=film.name,sha256=digest(film),width=FILM[0],height=FILM[1],fps=25,frames=len(chosen),
                       first_seq=chosen[0]["seq"],last_seq=chosen[-1]["seq"],first_time_s=chosen[0]["time_s"],last_time_s=chosen[-1]["time_s"],
                       samples=[witness(f) for f in chosen],samples_setting=40,p95_render_s=float(np.percentile(times,95)),probe=encode_info(encoder,film))
            # The comparison is now complete. Additional cameras receive a
            # dedicated assembly access shutter and physically oriented fill.
            assembly_backdrop(stage);place(apex)
            strip_light=UsdLux.RectLight.Define(stage,"/World/DriveInspectionStrip")
            strip_light.CreateWidthAttr(.70);strip_light.CreateHeightAttr(1.20)
            strip_light.CreateIntensityAttr(3200.);strip_light.CreateColorAttr((.92,.95,1.))
            strip_light.GetPrim().CreateAttribute("visibleInPrimaryRay",Sdf.ValueTypeNames.Bool).Set(False)
            strip_light.AddTransformOp().Set(Gf.Matrix4d().SetLookAt(Gf.Vec3d(-.81,-1.65,1.08),
                                              Gf.Vec3d(0,-.31,.31),Gf.Vec3d(0,0,1)).GetInverse())
            hero,_=photograph(dict(eye_m=(1.73,-2.03,.805),target_m=(.036,0,.449),focal_length_mm=49.),
                              "hero.jpg",400,UHD)
            detail,_=photograph(dict(eye_m=(.925,-1.05,.388),target_m=(.010,-.210,.323),focal_length_mm=47.),
                                "drive-detail.jpg",384,UHD)
            if digest(MESH)!=optical_digest:raise ValueError("The optical source was replaced while the GPU was rendering")
            info=dict(**photo,schema="loadwise-production-hop-camera/1",run_id=receipt["run_id"],mode=receipt["mode"],source=HOP.relative_to(ROOT).as_posix(),
                      physical_model=receipt["model"],source_files_sha256=receipt["recorded_sha256"],mechanism_sha256=optical_digest,
                      geometry_producer_sha256_lf=model["sources_sha256_lf"],
                      optical_model=MESH.relative_to(ROOT).as_posix(),code_sha256_lf=hashes,optical_assets_sha256={n:digest(ROOT/n) for n in ASSETS},
                      optical_revision="Factory service shell and twin powered shoes",photographic_gap_m=apex["telemetry"]["minimum_collider_z_m"],
                      full_resolution_solver=receipt["outcome"],transform_worst_abs=transform_error,matched_scene=scene,render_settings=settings,
                      before=dict(file="../"+before["file"],sha256=before["sha256"],receipt="../"+BASE.name,receipt_sha256=digest(BASE),
                                  seq=before["seq"],time_s=before["time_s"],pose_sha256=before["pose_sha256"],background_comparison=patch),
                      hero=hero,detail=detail,sequence=sequence,movie=movie,renderer="Isaac Sim 6.2 PathTracing",
                      gpu=subprocess.check_output([shutil.which("nvidia-smi"),"--id=0","--query-gpu=name,driver_version,memory.total","--format=csv,noheader"],text=True).strip())
            (out/"production-camera.json").write_text(json.dumps(info,indent=2,allow_nan=False)+"\n",encoding="utf8",newline="\n")
            ctx.close_stage()
    finally:app.close()


def verify(folder,encoder):
    if not __debug__:raise RuntimeError("Run without Python optimization")
    receipt,apex,before,model,rows=read()
    info=json.loads((folder/"production-camera.json").read_bytes())
    assert info["run_id"]==receipt["run_id"] and info["mode"]=="HOST REFERENCE" and info["source_files_sha256"]==receipt["recorded_sha256"]
    assert info["code_sha256_lf"]==files() and info["mechanism_sha256"]==digest(MESH) and info["transform_worst_abs"]<=1e-8
    assert info["geometry_producer_sha256_lf"]==model["sources_sha256_lf"]
    for n,v in info["geometry_producer_sha256_lf"].items():
        assert hashlib.sha256((ROOT/n).read_bytes().replace(b"\r\n",b"\n")).hexdigest()==v,n
    assert info["optical_assets_sha256"]=={n:digest(ROOT/n) for n in ASSETS} and info["before"]["receipt_sha256"]==digest(BASE)
    assert info["before"]["sha256"]==digest(PACKAGE/before["file"]) and info["pose_sha256"]==before["pose_sha256"]==witness(apex)["pose_sha256"]
    assert all(info["camera"][k]==before["camera"][k] for k in ("eye_m","target_m","focal_length_mm","horizontal_aperture_mm"))
    for region in PATCHES:
        p=info["before"]["background_comparison"][region];assert p["median_absolute_rgb"]<=5 and p["p95_absolute_rgb"]<=18
    for photo in (info,info["hero"],info["detail"]):
        assert digest(folder/photo["file"])==photo["sha256"] and jpeg_dimensions(folder/photo["file"])==UHD
        assert all(photo[k]==v for k,v in witness(apex).items())
    seq=info["sequence"];assert seq["frames"]==before["sequence"]["frames"] and digest(folder/seq["file"])==seq["sha256"]
    assert jpeg_dimensions(folder/seq["file"])==(3840,720)
    movie=info["movie"];assert digest(folder/movie["file"])==movie["sha256"]
    assert movie["samples"]==[witness(f) for f in rows[movie["first_seq"]-1:movie["last_seq"]]] and movie["frames"]==len(movie["samples"])
    probe=encode_info(encoder,folder/movie["file"]) if encoder else movie["probe"];stream=probe["streams"][0]
    assert (stream["width"],stream["height"],stream["r_frame_rate"],int(stream["nb_frames"]))==(*FILM,"25/1",movie["frames"])
    if encoder:subprocess.run([str(encoder),"-v","error","-xerror","-i",str(folder/movie["file"]),"-f","null","-"],check=True)
    print(json.dumps(dict(run=receipt["run_id"],photo_sample=apex["seq"],video_frames=movie["frames"],matched_background=info["before"]["background_comparison"]),indent=2))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);g=p.add_mutually_exclusive_group(required=True)
    g.add_argument("--output",type=Path);g.add_argument("--verify",type=Path)
    p.add_argument("--ffmpeg",type=Path);p.add_argument("--preview",action="store_true")
    args=p.parse_args()
    if args.verify:verify(args.verify,args.ffmpeg)
    elif args.preview or args.ffmpeg:capture(args.output,args.ffmpeg,args.preview)
    else:p.error("The film requires a local FFmpeg executable.")
