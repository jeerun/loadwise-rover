"""Photograph every measured industrial Scout pickup pose in a life-size assembly bay."""
import argparse
import gzip
import hashlib
import json
import math
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from isaac_bridge.capture_scout_grip import ASSETS, CODE, assemble, digest, encode_info, jpeg_dimensions
from isaac_bridge.capture_scout_pivot import REQUIRED

DIRECTORY=ROOT/"results/scout-industrial-grip"
EXTRA=("isaac_bridge/capture_industrial_scout.py","isaac_bridge/capture_scout_pivot.py",
       "isaac_bridge/scout_factory_station.py","isaac_bridge/industrial_racks.py","isaac_bridge/industrial_shoulder_lighting.py")
CAMERA=dict(eye_m=(2.62,-1.74,1.07),target_m=(.065,.015,.510),focal_length_mm=47.)
SHOULDER="scout-industrial-shoulder-v2"
def model_links(model):
    return REQUIRED|{"riser_l","riser_r"} if model==SHOULDER else REQUIRED
FPS=25
MASTER=(3840,2160)
MOVIE=(1920,1080)


def source_hashes():
    return {name:hashlib.sha256((ROOT/name).read_bytes().replace(b"\r\n",b"\n")).hexdigest() for name in (*CODE,*EXTRA)}


def read_trial(folder,preview=False):
    folder=folder.resolve()
    receipt=json.loads((folder/"receipt.json").read_bytes())
    run=receipt["run_id"]
    assert receipt["model"] in ("scout-industrial-pickup-v1",SHOULDER) and receipt["mass_g"]==1000
    source_files={k:digest(folder/k) for k in receipt["recorded_sha256"]}
    assert source_files==receipt["recorded_sha256"]
    source_files["receipt.json"]=digest(folder/"receipt.json")
    if not preview:
        assert all(receipt["gate"].get(k,False) for k in ("bilateral","unsupported","lifted","balanced","returned"))
        native=json.loads((folder.parent/"native.json").read_bytes())
        assert native["run_id"]==run and native["status"]=="completed" and native["guest_identity"]["system"]=="QNX"
        assert "QNX" in receipt["decision_owner"] and native["artifact_sha256"]["motion/receipt.json"]==source_files["receipt.json"]
        source_files["../native.json"]=digest(folder.parent/"native.json")
    frames=[json.loads(line) for line in gzip.decompress((folder/"frames.ndjson.gz").read_bytes()).splitlines()]
    contacts=json.loads(gzip.decompress((folder/"contact-times.json.gz").read_bytes()))
    matching={name:{round(t,6) for p,times in contacts.items() if "specimen::" in p and s in p for t in times}
              for name,s in (("left","::pad_l::"),("right","::pad_r::"),("source","source_table::"))}
    assert len(frames)==receipt["pose_count"] and all(set(f["links"])==model_links(receipt["model"])|{"floor"} for f in frames)
    witnesses=[]
    for i,f in enumerate(frames):
        t=round(f["time_s"],6)
        assert (f["session_id"],f["seq"],t)==(run,i+1,round((i+1)/FPS,6))
        if not all(math.isfinite(x) for p in f["poses"] for x in p):
            raise ValueError("Invalid Gazebo pose")
        keys=["shoulder_l","elbow_l","wrist_pitch_l","shoulder_r","elbow_r","wrist_pitch_r"]
        if receipt["model"]==SHOULDER: keys.extend(("deck_pivot_l","deck_pivot_r"))
        angles={k:f["telemetry"][k] for k in keys}
        witnesses.append(dict(seq=f["seq"],time_s=t,poses_sha256=hashlib.sha256(json.dumps(f["poses"],separators=(",",":")).encode()).hexdigest(),
                              case_xyz_m=f["poses"][f["links"].index("specimen")][:3],clearance_m=f["telemetry"]["clearance_m"],
                              body_pitch_deg=f["telemetry"]["pitch_deg"],joint_angles_rad=angles,
                              pad_l_contact=t in matching["left"],pad_r_contact=t in matching["right"],source_contact=t in matching["source"]))
    hold=receipt["hold_window_s"]
    valid=[i for i,w in enumerate(witnesses) if hold[0]<=w["time_s"]<=hold[1] and w["pad_l_contact"]
           and w["pad_r_contact"] and not w["source_contact"]]
    if not valid:
        if not preview:
            raise ValueError("No time-resolved bilateral unsupported sample")
        valid=list(range(len(frames)))
    hero=min(valid,key=lambda i:abs(witnesses[i]["time_s"]-sum(hold)/2))
    world=ET.parse(folder/"world.sdf")
    case=world.find(".//model[@name='specimen']/link")
    case_size=[float(s) for s in case.findtext("collision/geometry/box/size").split()]
    assert math.isclose(float(case.findtext("inertial/mass")),1.) and min(case_size)>=.1
    assert tuple(case_size)==(.135,.1275,.100)
    return receipt,source_files,frames,witnesses,hero,case_size


def capture(args):
    receipt,files,frames,observations,hero,size=read_trial(args.source,args.preview)
    asset=json.loads(gzip.decompress(args.mechanism.read_bytes()))
    is_shoulder=receipt["model"]==SHOULDER
    film_enabled=not (args.photo_only or args.joints or args.preview)
    if args.joints and not is_shoulder:raise ValueError("The bearing camera requires the physical deck joints")
    assert asset["source_geometry_sha256"]==files["geometry.json"] and asset["source_world_sha256"]==files["world.sdf"]
    assert asset["run_id"]==receipt["run_id"]
    sources=source_hashes()
    args.output.mkdir(parents=True,exist_ok=False)
    from isaacsim import SimulationApp
    app=SimulationApp(dict(headless=True,width=640,height=360,disable_viewport_updates=True,
                           multi_gpu=False,fast_shutdown=False,renderer="PathTracing"))
    try:
        import carb
        import numpy as np
        import omni.usd,omni.timeline,omni.replicator.core as rep
        from pxr import Gf, Usd, UsdGeom, UsdShade
        from PIL import Image
        from isaac_bridge.finish import bind,material
        from isaac_bridge.product_motion import rigid
        from isaac_bridge.scout_factory_station import station
        ctx=omni.usd.get_context();ctx.new_stage();stage=ctx.get_stage()
        clock=omni.timeline.get_timeline_interface();clock.pause();clock.commit()
        rep.orchestrator.set_capture_on_play(False)
        cfg=carb.settings.get_settings()
        settings={"post/tonemap/op":4,"post/tonemap/whitepoint":6200.,"post/tonemap/filmIso":230.,
                  "post/aa/op":0,"post/dof/enabled":False,"post/motionblur/enabled":False,
                  "pathtracing/maxBounces":6,"pathtracing/spp":8,"pathtracing/optixDenoiser/enabled":True}
        for k,v in settings.items():cfg.set("/rtx/"+k,v)
        cfg.set("/rtx/rendermode","PathTracing")
        with tempfile.TemporaryDirectory(dir=ROOT/"build",ignore_cleanup_errors=True) as tmp:
            camera=CAMERA
            if args.joints:
                pin_positions=[frames[hero]["poses"][frames[hero]["links"].index(n)][:3] for n in ("upper_l","upper_r")]
                center=np.mean(pin_positions,axis=0)
                camera=dict(eye_m=(center+np.array([1.14,-.56,.50])).tolist(),target_m=(center+[.015,0,.012]).tolist(),focal_length_mm=56.)
            ops,surfaces,scene=assemble(stage,asset,Path(tmp),model_links(receipt["model"]),camera)
            scene["optical_backdrop"]=station(stage,Path(tmp))
            from isaac_bridge.industrial_shoulder_lighting import assembly_backdrop
            assembly_backdrop(stage)
            def place(f):
                for n,pose in zip(f["links"],f["poses"],strict=True):
                    if n in ops:ops[n].Set(Gf.Matrix4d(rigid(pose).tolist()))
            def sensor(dim):
                prod=rep.create.render_product("/World/PickupCamera",dim)
                rgb=rep.AnnotatorRegistry.get_annotator("rgb");rgb.attach([prod])
                for _ in range(6):app.update()
                return prod,rgb
            def expose(rgb,dim,samples):
                cfg.set("/rtx/pathtracing/totalSpp",samples)
                app.update();start=time.perf_counter()
                rep.orchestrator.step(rt_subframes=samples//8,delta_time=0.,wait_for_render=True)
                px=np.ascontiguousarray(np.asarray(rgb.get_data())[:,:,:3])
                if (px.shape!=(dim[1],dim[0],3) or px.dtype!=np.uint8 or px[::9,::9].std()<16
                        or clock.is_playing() or cfg.get("/rtx/rendermode")!="PathTracing"):
                    raise ValueError("Unexpected optical sensor, color distribution or timeline")
                return px,time.perf_counter()-start
            place(frames[hero])
            transforms={}
            for n,op in ops.items():
                recorded=rigid(frames[hero]["poses"][frames[hero]["links"].index(n)])
                actual=np.array(UsdGeom.Xformable(op.GetAttr().GetPrim()).ComputeLocalToWorldTransform(Usd.TimeCode.Default()))
                if np.max(np.abs(actual-recorded))>1e-8:raise ValueError("Unregistered link "+n)
                transforms[n]=actual.tolist()
            main_dimensions=(1600,900) if args.preview else MASTER
            prod,rgb=sensor(main_dimensions)
            beauty,wall=expose(rgb,main_dimensions,64 if args.preview else 384)
            photograph=args.output/("joints.jpg" if args.joints else "grip.jpg")
            Image.fromarray(beauty).save(photograph,quality=97,subsampling=0)
            rgb.detach([prod]);prod.destroy()
            print("Held factory trial photographed",frames[hero]["seq"],photograph,flush=True)
            if args.preview:return
            # The sole transfer of the sensor pixel array goes directly to the
            # encoder. No semantic material has been bound to the scene yet.
            if film_enabled:
                prod,rgb=sensor(MOVIE)
                film=args.output/"grip.mp4"
                command=[str(args.ffmpeg),"-nostdin","-v","error","-f","rawvideo","-pix_fmt","rgb24","-s","1920x1080","-r",
                         str(FPS),"-i","-","-an","-c:v","libx264","-preset","fast","-crf","16","-pix_fmt","yuv420p","-movflags","+faststart",str(film)]
                times=[];maximum_magenta=0.;movie_hero=None
                with subprocess.Popen(command,stdin=subprocess.PIPE) as process:
                    try:
                        for i,f in enumerate(frames):
                            place(f);px,dt=expose(rgb,MOVIE,32);times.append(dt)
                            red,green,blue=px[::6,::6,:].astype(np.int16).transpose(2,0,1)
                            measured=float(((red>125)&(blue>125)&(red-green>45)&(blue-green>45)).mean())
                            maximum_magenta=max(maximum_magenta,measured)
                            if measured>.0005:raise ValueError("Unexpected magenta in the production camera")
                            if i==hero:movie_hero=px[::3,::3].copy()
                            process.stdin.write(px.tobytes())
                            if i%25==0:print("Baked actual pose",i+1,"of",len(frames),flush=True)
                    finally:process.stdin.close()
                    if process.wait():raise RuntimeError("Unable to encode native motion")
                rgb.detach([prod]);prod.destroy()
            place(frames[hero]);prod,rgb=sensor(MASTER)
            marker=material(stage,"IndustrialLooseCaseWitness",(.003,.003,.003),.85,0,(3,.001,3))
            for prim,_ in surfaces:bind(prim,marker)
            tagged,_=expose(rgb,MASTER,48)
            for prim,previous in surfaces:bind(prim,previous)
            cam=UsdGeom.Camera.Get(stage,"/World/PickupCamera").GetCamera(Usd.TimeCode.Default()).frustum
            corners=np.array([[x*size[0]/2,y*size[1]/2,z*size[2]/2,1] for x in (-1,1) for y in (-1,1) for z in (-1,1)])
            clip=corners@np.array(transforms["specimen"])@np.array(cam.ComputeViewMatrix())@np.array(cam.ComputeProjectionMatrix())
            coords=(clip[:,:2]/clip[:,3,None]*[.5,-.5]+.5)*MASTER
            lo=np.maximum(np.floor(coords.min(axis=0)).astype(int),0);hi=np.minimum(np.ceil(coords.max(axis=0)).astype(int),MASTER)
            r,g,b=tagged.astype(np.int16).transpose(2,0,1)
            mask=(r>110)&(b>110)&(r-g>42)&(b-g>42)&((b-beauty[:,:,2])>36)
            inside=np.zeros(mask.shape,dtype=bool);inside[lo[1]:hi[1],lo[0]:hi[0]]=True
            selected=mask&inside;coverage=selected.sum()/max(1,inside.sum())
            if not args.joints and coverage<.22:raise ValueError("Too little visible case in measured working pose")
            scene["specimen_visibility"]=dict(pixels=int(selected.sum()),projected_box_xy=[lo.tolist(),hi.tolist()],
                                              sensor_size=list(MASTER),fraction_of_projected_box=float(coverage))
            if film_enabled:
                values=selected[::6,::6]
                p=beauty[::6,::6].astype(np.int16)[values];m=movie_hero.astype(np.int16)[values]
                error=np.median(np.abs(p-m),axis=0)
                if max(error)>18:raise ValueError("Photo and recorded movie disagree on case color")
                scene["production_color"]=dict(probe_after_all_frames=True,maximum_magenta_image_fraction=maximum_magenta,
                                               median_absolute_error_rgb=error.tolist(),hero_pixels_compared=int(values.sum()))
            rgb.detach([prod]);prod.destroy()
            tool=shutil.which("nvidia-smi")
            gpu=subprocess.check_output([tool,"--id=0","--query-gpu=name,driver_version,memory.total","--format=csv,noheader"],
                                        text=True).strip() if tool else None
            if is_shoulder:
                from isaac_bridge.industrial_shoulder_lighting import check_pins
                scene["deck_pins"]=check_pins(stage,asset,ops,frames[hero],beauty,sensor,expose,MASTER)
            meta=dict(schema="loadwise-industrial-scout-media/1",model_id=receipt["model"],run_id=receipt["run_id"],source=args.source.resolve().relative_to(ROOT).as_posix(),
                      mode="RECORDED REPLAY",physics="Gazebo Sim 8 / DART",decision_producer=receipt["decision_owner"],
                      hand_owner=receipt["hand_owner"],simulation_timeline="paused",gpu=gpu,renderer="Isaac Sim 6.2 PathTracing",
                      code_sha256_lf=sources,optical_assets_sha256={n:digest(ROOT/n) for n in ASSETS},source_files_sha256=files,
                      mechanism_sha256=digest(args.mechanism),case_size_m=size,mass_kg=1.,frames=observations,scene=scene,
                      photo_link_matrices=transforms,gate=receipt["gate"],renderer_settings=settings,
                      photo=dict(file=photograph.name,sha256=digest(photograph),seq=frames[hero]["seq"],time_s=frames[hero]["time_s"],
                                 width=MASTER[0],height=MASTER[1],native_rgb_shape=list(beauty.shape),samples_setting=384,render_wall_s=wall))
            if film_enabled:
                meta["movie"]=dict(file=film.name,sha256=digest(film),first_seq=frames[0]["seq"],last_seq=frames[-1]["seq"],first_time_s=frames[0]["time_s"],
                                 last_time_s=frames[-1]["time_s"],width=MOVIE[0],height=MOVIE[1],fps=FPS,frames=len(frames),samples_setting=32,
                                 render_s_per_frame=dict(median=float(np.median(times)),p95=float(np.percentile(times,95))),
                                 probe=encode_info(args.ffmpeg,film))
            else:meta.update(meta["photo"])
            dest="media.json" if film_enabled else ("joints-camera.json" if args.joints else "photo.json")
            (args.output/dest).write_text(json.dumps(meta,indent=2,allow_nan=False)+"\n",encoding="utf8",newline="\n")
            ctx.close_stage()
    finally:app.close()


def verify(folder,encoder,kind):
    if not __debug__:raise RuntimeError("Verification requires enabled assertions")
    meta=json.loads((folder/kind).read_bytes())
    receipt,files,frames,rows,hero,size=read_trial(ROOT/meta["source"])
    assert meta["source_files_sha256"]==files and meta["run_id"]==receipt["run_id"] and meta["frames"]==rows
    assert meta["gate"]==receipt["gate"] and meta["code_sha256_lf"]==source_hashes() and meta["case_size_m"]==size
    assert meta["hand_owner"]==receipt["hand_owner"] and meta["decision_producer"]==receipt["decision_owner"]
    assert meta["optical_assets_sha256"]=={n:digest(ROOT/n) for n in ASSETS}
    assert digest(folder/"mechanism.json.gz")==meta["mechanism_sha256"] and set(meta["photo_link_matrices"])==model_links(receipt["model"])
    photo=meta["photo"]
    assert digest(folder/photo["file"])==photo["sha256"]
    assert jpeg_dimensions(folder/photo["file"])==MASTER and photo["native_rgb_shape"]==[2160,3840,3]
    assert photo["seq"]==frames[hero]["seq"] and photo["time_s"]==frames[hero]["time_s"]
    if kind!="joints-camera.json":assert meta["scene"]["specimen_visibility"]["fraction_of_projected_box"]>=.22
    if receipt["model"]==SHOULDER:
        assert all(meta["scene"]["deck_pins"][s]["visible_pixels"]>=70 for s in ("l","r"))
    if kind!="media.json":
        return dict(run=meta["run_id"],photo=photo["file"],seq=photo["seq"],width=photo["width"])
    movie=meta["movie"]
    assert digest(folder/movie["file"])==movie["sha256"]
    info=encode_info(encoder,folder/movie["file"]) if encoder else movie["probe"]
    stream=info["streams"][0]
    assert (stream["width"],stream["height"],stream["r_frame_rate"],int(stream["nb_frames"]))==(*MOVIE,"25/1",len(rows))
    assert math.isclose(float(info["format"]["duration"]),len(rows)/FPS,abs_tol=1.e-6)
    assert movie["first_seq"]==frames[0]["seq"] and movie["last_seq"]==frames[-1]["seq"]
    if encoder:
        from isaac_bridge.check_scout_film_color import verify as verify_color
        measured=verify_color(folder,encoder)
    else:measured=None
    return dict(run=meta["run_id"],frames=len(rows),native_photo_seq=photo["seq"],kg=1.,decoded_color=measured)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source",type=Path,default=DIRECTORY/"native/motion")
    parser.add_argument("--mechanism",type=Path,default=DIRECTORY/"mechanism.json.gz")
    parser.add_argument("--output",type=Path);parser.add_argument("--verify",type=Path)
    parser.add_argument("--photo-only",action="store_true");parser.add_argument("--joints",action="store_true")
    parser.add_argument("--ffmpeg",type=Path);parser.add_argument("--preview",action="store_true")
    args=parser.parse_args()
    if args.verify:print(json.dumps(verify(args.verify,args.ffmpeg,"joints-camera.json" if args.joints else ("photo.json" if args.photo_only else "media.json")),indent=2))
    elif args.output and (args.photo_only or args.joints or args.preview or args.ffmpeg):capture(args)
    else:parser.error("Supply --verify or --output and --ffmpeg.")
