"""Photograph the recorded native two-hand Scout pickup and its independent loose specimen."""
import argparse
from collections import defaultdict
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

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from isaac_bridge.check_endurance_media import digest,jpeg_dimensions

DIRECTORY="results/scout-balanced/native/place/2g-2ms"
RUN="scout-floor-6ceaef9c535d4bdb"
START,END,HERO=2.,6.56,6.
FPS=25
REQUIRED={"body","left","right","forearm_l","forearm_r","pad_l","pad_r","carriage_l","carriage_r",
          "specimen","source","receiver"}
CODE=("isaac_bridge/capture_scout_grip.py","isaac_bridge/grip_photo_cell.py","isaac_bridge/product_motion.py","isaac_bridge/factory_survey_mesh.py",
      "isaac_bridge/factory_studio_finishes.py","isaac_bridge/finish.py")
ASSETS=("assets/factory-optics/concrete_floor_02_diff_1k.jpg","assets/factory-optics/machine_shop_01_1k.hdr")


def source_data():
    root=ROOT/DIRECTORY
    native=json.loads((root/"native.json").read_bytes())
    summary=json.loads((root/"summary.json").read_bytes())["summary"]
    assert native["session_id"]==summary["session_id"]==RUN and native["guest_identity"]["system"]=="QNX"
    assert native["mass_g"]==2 and math.isclose(native["step_s"],.002)
    assert summary["registered_lift"] and summary["physical_deposit"] and not summary["fully_qualified"]
    files=("native.json","summary.json","motion/frames.ndjson.gz","motion/geometry.json","motion/world.sdf",
           "motion/contact-times.json.gz","motion/receipt.json","exchange.jsonl.gz")
    hashes={k:digest(root/k) for k in files}
    unpacked=gzip.decompress((root/"motion/frames.ndjson.gz").read_bytes())
    receipt=json.loads((root/"motion/receipt.json").read_bytes())
    assert hashlib.sha256(unpacked).hexdigest()==receipt["artifact_sha256"]["frames.ndjson"]
    assert receipt["artifact_sha256"]["world.sdf"]==hashes["motion/world.sdf"]
    original=[json.loads(row) for row in unpacked.splitlines()]
    frames=[f for f in original if START-1.e-8<=f["time_s"]<=END+1.e-8]
    assert len(frames)==round((END-START)*FPS)+1
    contact_times=json.loads(gzip.decompress((root/"motion/contact-times.json.gz").read_bytes()))
    matching={}
    for key,portion in (("left","balance_scout::pad_l::"),("right","balance_scout::pad_r::"),("source","source_table::source::")):
        matching[key]={round(t*1000) for pair,ts in contact_times.items() if "specimen::specimen::loose" in pair and portion in pair for t in ts}
    witnesses=[]
    for i,f in enumerate(frames):
        assert abs(f["time_s"]-(START+i/FPS))<1.e-7 and f["session_id"]==RUN and len(f["links"])==27
        assert f["seq"]==frames[0]["seq"]+i
        xyz=f["poses"][f["links"].index("specimen")][:3]
        t=round(f["time_s"]*1000)
        witnesses.append(dict(index=i,seq=f["seq"],simulation_s=round(f["time_s"],6),phase=f["phase"],
            specimen_xyz_m=xyz,pad_l_contact=t in matching["left"],pad_r_contact=t in matching["right"],
            source_contact=t in matching["source"],
            poses_sha256=hashlib.sha256(json.dumps(f["poses"],separators=(",",":")).encode()).hexdigest()))
    return frames,witnesses,hashes,summary


def encode_info(encoder,path):
    ffprobe=encoder.with_name("ffprobe"+encoder.suffix)
    stream=json.loads(subprocess.check_output([str(ffprobe),"-v","error","-of","json","-show_entries",
        "stream=width,height,codec_name,nb_frames,r_frame_rate:format=duration",str(path)]))
    return stream


def assemble(stage,data,tmp,required=REQUIRED,camera_spec=None):
    import numpy as np
    from pxr import Gf,Sdf,UsdGeom,UsdLux,UsdShade,Vt
    from isaac_bridge.factory_survey_mesh import geometry_arrays
    from isaac_bridge.factory_studio_finishes import microfinish,texture_input
    from isaac_bridge.finish import bind,material
    world=UsdGeom.Xform.Define(stage,"/World")
    stage.SetDefaultPrim(world.GetPrim());UsdGeom.SetStageMetersPerUnit(stage,1);UsdGeom.SetStageUpAxis(stage,"Z")
    mats={}
    for idx,(key,description) in enumerate(data["materials"].items()):
        color=description["color_srgb"]
        rgb=tuple(c/12.92 if c<=.04045 else ((c+.055)/1.055)**2.4 for c in color)
        rough=description.get("roughness",.6);metal=description.get("metalness",0.)
        env=tuple(description.get("emissive",(0,0,0)))
        mat=material(stage,"GripFinish%03d"%idx,rgb,rough,metal,env if max(env)>.002 else None)
        microfinish(stage,mat,tmp,"grip%03d"%idx,description.get("name",key).lower(),color,rough)
        mats[key]=mat
    geometry={k:geometry_arrays(v) for k,v in data["geometry"].items()}
    groups=defaultdict(list)
    for item in data["instances"]:
        link=item["link"]
        if link=="floor":continue
        p,n,idx,*_=geometry[item["geometry"]]
        M=np.array(item["matrix"]).reshape(4,4).T;A=M[:3,:3]
        xyz=p@A.T+M[:3,3]
        norm=n@np.linalg.inv(A);norm/=np.maximum(np.linalg.norm(norm,axis=1)[:,None],1.e-12)
        indices=idx if np.linalg.det(A)>0 else idx.reshape(-1,3)[:,::-1].ravel()
        groups[link,item["material"]].append((xyz,norm,indices))
    present={k[0] for k in groups}
    if not required<=present:raise ValueError("Missing optical links: "+str(required-present))
    poses={name:UsdGeom.Xform.Define(stage,"/World/Rig/"+name).AddTransformOp() for name in present}
    specimen_surfaces=[]
    for j,((link,mat),items) in enumerate(groups.items()):
        xyz=[];norm=[];faces=[];at=0
        for p,n,i in items:
            xyz.append(p);norm.append(n);faces.append(i+at);at+=len(p)
        xyz=np.concatenate(xyz);norm=np.concatenate(norm);faces=np.concatenate(faces)
        mesh=UsdGeom.Mesh.Define(stage,f"/World/Rig/{link}/Finish{j}")
        mesh.CreatePointsAttr(Vt.Vec3fArray.FromNumpy(xyz.astype(np.float32)))
        mesh.CreateNormalsAttr(Vt.Vec3fArray.FromNumpy(norm.astype(np.float32)));mesh.SetNormalsInterpolation("vertex")
        mesh.CreateFaceVertexCountsAttr(Vt.IntArray.FromNumpy(np.full(len(faces)//3,3,dtype=np.int32)))
        mesh.CreateFaceVertexIndicesAttr(Vt.IntArray.FromNumpy(faces.astype(np.int32)))
        mesh.CreateSubdivisionSchemeAttr("none");mesh.CreateDoubleSidedAttr(True)
        uv=np.empty((len(xyz),2),dtype=np.float32);axis=np.argmax(abs(norm),axis=1)
        for k,(u,v) in enumerate(((1,2),(0,2),(0,1))):
            ids=axis==k;uv[ids,0]=xyz[ids,u]*5;uv[ids,1]=xyz[ids,v]*5
        UsdGeom.PrimvarsAPI(mesh).CreatePrimvar("st",Sdf.ValueTypeNames.TexCoord2fArray,"vertex").Set(Vt.Vec2fArray.FromNumpy(uv))
        bind(mesh.GetPrim(),mats[mat])
        if link=="specimen":specimen_surfaces.append((mesh.GetPrim(),mats[mat]))
    # The recorded floor is a 120 m square box, top z=0. This optical face
    # occupies that same surface with a neutral, sealed floor coating.
    floor=UsdGeom.Mesh.Define(stage,"/World/Floor")
    floor.CreatePointsAttr([(-60,-60,0),(60,-60,0),(60,60,0),(-60,60,0)])
    floor.CreateFaceVertexCountsAttr([4]);floor.CreateFaceVertexIndicesAttr([0,1,2,3]);floor.CreateSubdivisionSchemeAttr("none")
    UsdGeom.PrimvarsAPI(floor).CreatePrimvar("st",Sdf.ValueTypeNames.TexCoord2fArray,"vertex").Set([(-30,-30),(30,-30),(30,30),(-30,30)])
    finish=material(stage,"WorkFloor",(.19,.20,.19),.52,.09)
    from PIL import Image
    src=np.asarray(Image.open(ROOT/ASSETS[0]).convert("L"),dtype=float)/255
    values=np.clip((src-np.median(src))*.29+.305,0,1)
    texture=tmp/"floor.png";Image.fromarray((255*np.repeat(values[:,:,None],3,axis=2)).astype(np.uint8)).save(texture)
    texture_input(stage,finish,UsdShade.Shader.Get(stage,finish.GetPath().AppendChild("Surface")),"diffuseColor",texture,True);bind(floor.GetPrim(),finish)
    dome=UsdLux.DomeLight.Define(stage,"/World/WorkshopLight");dome.CreateTextureFileAttr(Sdf.AssetPath((ROOT/ASSETS[1]).as_posix()))
    dome.CreateTextureFormatAttr("latlong");dome.CreateIntensityAttr(470.)
    dome.GetPrim().CreateAttribute("visibleInPrimaryRay",Sdf.ValueTypeNames.Bool).Set(False)
    aim=Gf.Vec3d(.02,0,.105)
    for k,(eye,width,height,power,tint) in enumerate((
        ((.29,-.17,.40),.35,.20,5800.,(.99,.95,.88)),((-.24,.14,.30),.20,.32,6100.,(.83,.91,1.)),
        ((.16,.26,.17),.12,.20,2800.,(.91,.95,1.)))):
        light=UsdLux.RectLight.Define(stage,f"/World/Task{k}")
        light.CreateWidthAttr(width);light.CreateHeightAttr(height);light.CreateIntensityAttr(power);light.CreateColorAttr(tint)
        light.GetPrim().CreateAttribute("visibleInPrimaryRay",Sdf.ValueTypeNames.Bool).Set(False)
        light.AddTransformOp().Set(Gf.Matrix4d().SetLookAt(Gf.Vec3d(*eye),aim,Gf.Vec3d(0,0,1)).GetInverse())
    from isaac_bridge.grip_photo_cell import dress
    backdrop=dress(stage)
    eye=(.470,-.166,.263);target=(.026,0,.081)
    focal=40.
    if camera_spec:
        eye=camera_spec["eye_m"];target=camera_spec["target_m"];focal=camera_spec["focal_length_mm"]
    camera=UsdGeom.Camera.Define(stage,"/World/PickupCamera")
    camera.AddTransformOp().Set(Gf.Matrix4d().SetLookAt(Gf.Vec3d(*eye),Gf.Vec3d(*target),Gf.Vec3d(0,0,1)).GetInverse())
    camera.CreateHorizontalApertureAttr(36.);camera.CreateVerticalApertureAttr(20.25);camera.CreateFocalLengthAttr(focal)
    camera.CreateClippingRangeAttr((.002,120.));camera.CreateFStopAttr(0.)
    return poses,specimen_surfaces,dict(eye_m=eye,target_m=target,horizontal_aperture_mm=36.,focal_length_mm=focal,
                      links=sorted(present),link_material_batches=len(groups),instances=len(data["instances"]),
                      optical_backdrop=backdrop)


def native_trial():
    frames,witness,hashes,summary=source_data()
    return dict(frames=frames,witness=witness,hashes=hashes,run_id=RUN,source=DIRECTORY+"/motion",
                hero=HERO,first=START,last=END,required=REQUIRED,world_sha256=hashes["motion/world.sdf"],
                geometry_sha256=hashes["motion/geometry.json"],producer=summary["decision_producer"],
                schema="loadwise-scout-grip-review/1",physics="Gazebo Sim 8 / DART",
                observations={k:summary[k] for k in ("minimum_lift_clearance_m","last_source_contact_s",
                "first_receiver_contact_s","registered_lift","physical_deposit","hands_withdrawn_and_at_rest","fully_qualified")})


def render(args,trial=None):
    trial=native_trial() if trial is None else trial
    frames,witness,hashes=trial["frames"],trial["witness"],trial["hashes"]
    model=json.loads(gzip.decompress(args.mechanism.read_bytes()))
    assert model["run_id"]==trial["run_id"] and model["source_world_sha256"]==trial["world_sha256"]
    if trial.get("geometry_sha256"):assert model["source_geometry_sha256"]==trial["geometry_sha256"]
    source_code={k:hashlib.sha256((ROOT/k).read_bytes().replace(b"\r\n",b"\n")).hexdigest()
                 for k in (*CODE,*trial.get("extra_code",()))}
    encoder=args.ffmpeg.resolve()
    if not args.preview and not encoder.is_file():
        raise FileNotFoundError("Enter the local FFmpeg executable using --ffmpeg")
    args.output.mkdir(parents=True,exist_ok=False)
    from isaacsim import SimulationApp
    app=SimulationApp(dict(headless=True,width=640,height=360,disable_viewport_updates=True,
                           multi_gpu=False,fast_shutdown=False,renderer="PathTracing"))
    try:
        import carb
        import numpy as np
        import omni.usd,omni.timeline,omni.replicator.core as rep
        from PIL import Image
        from pxr import Gf
        from isaac_bridge.product_motion import rigid
        ctx=omni.usd.get_context();ctx.new_stage();stage=ctx.get_stage()
        timeline=omni.timeline.get_timeline_interface();timeline.pause();timeline.commit()
        rep.orchestrator.set_capture_on_play(False)
        settings=carb.settings.get_settings()
        for key,value in {"post/tonemap/op":4,"post/tonemap/filmIso":180.,"post/tonemap/whitepoint":6200.,
                          "post/aa/op":0,"post/motionblur/enabled":False,"post/dof/enabled":False,
                          "pathtracing/spp":8,"pathtracing/maxBounces":6,"pathtracing/optixDenoiser/enabled":True}.items():
            settings.set("/rtx/"+key,value)
        with tempfile.TemporaryDirectory(dir=ROOT/"build",ignore_cleanup_errors=True) as tmp:
            ops,specimen_surfaces,scene=assemble(stage,model,Path(tmp),trial["required"],trial.get("camera"))
            links=frames[0]["links"]
            assert set(ops.keys())<=set(links)
            def set_pose(frame):
                for link,op in ops.items():
                    op.Set(Gf.Matrix4d(rigid(frame["poses"][links.index(link)]).tolist()))
            def expose(annotator,w,h,samples):
                settings.set("/rtx/pathtracing/totalSpp",samples)
                app.update();rep.orchestrator.step(rt_subframes=samples//8,delta_time=0.,wait_for_render=True)
                px=np.ascontiguousarray(np.asarray(annotator.get_data())[:,:,:3])
                if px.shape!=(h,w,3) or px[::12,::12].std()<16 or timeline.is_playing():
                    raise ValueError("Unexpected optical sensor image or an advancing timeline")
                return px
            product=rep.create.render_product("/World/PickupCamera",(2560,1440));rgb=rep.AnnotatorRegistry.get_annotator("rgb")
            rgb.attach([product])
            hero=next(i for i,f in enumerate(frames) if abs(f["time_s"]-trial["hero"])<1.e-8)
            set_pose(frames[hero])
            for _ in range(14):app.update()
            photo=args.output/"grip.jpg"
            beauty=expose(rgb,2560,1440,192)
            Image.fromarray(beauty).save(photo,quality=96,subsampling=0)
            def observe_visibility(rgb):
                # The isolated target material preserves the hands, table and all
                # visibility. Only truly visible specimen fragments emit magenta.
                from isaac_bridge.finish import bind,material
                fluorescent=material(stage,"SpecimenVisibility",(.003,.003,.003),.85,0.,(3.,.001,3.))
                for prim,_ in specimen_surfaces:bind(prim,fluorescent)
                probe_img=expose(rgb,2560,1440,48).astype(np.int16)
                for prim,original in specimen_surfaces:bind(prim,original)
                mask=(probe_img[:,:,0]>110)&(probe_img[:,:,2]>110)&(probe_img[:,:,0]-probe_img[:,:,1]>42)&(
                    probe_img[:,:,2]-probe_img[:,:,1]>42)&(probe_img[:,:,2]-beauty[:,:,2]>36)
                # Restrict indirect spill to the physically projected case footprint.
                center=frames[hero]["poses"][links.index("specimen")]
                from pxr import Usd,UsdGeom
                cam=UsdGeom.Camera.Get(stage,"/World/PickupCamera").GetCamera(Usd.TimeCode.Default()).frustum
                corners=np.array([[x,y,z,1] for x in (-.0135,.0135) for y in (-.015,.015) for z in (-.010,.010)])
                clip=corners@rigid(center)@np.asarray(cam.ComputeViewMatrix())@np.asarray(cam.ComputeProjectionMatrix())
                ndc=clip[:,:3]/clip[:,3,None];uv=(ndc[:,:2]*[.5,-.5]+.5)*[2560,1440]
                lo=np.maximum(uv.min(axis=0).astype(int),0);hi=np.minimum(np.ceil(uv.max(axis=0)).astype(int),(2560,1440))
                visible=mask[lo[1]:hi[1],lo[0]:hi[0]]
                scene["specimen_visibility"]=dict(raw_frame=frames[hero]["seq"],sensor_size=[2560,1440],
                    projected_box_xy=[lo.tolist(),hi.tolist()],magenta_pixels=int(visible.sum()),
                    fraction_of_projected_box=float(visible.mean()))
                print("Actual camera specimen coverage",scene["specimen_visibility"],flush=True)
                if visible.mean()<.22:
                    raise ValueError("Jaws or fixture hide too much of the specimen in the lifted photograph")
                return mask,lo,hi
            if args.preview:
                observe_visibility(rgb)
            rgb.detach([product]);product.destroy()
            if args.preview:
                return
            product=rep.create.render_product("/World/PickupCamera",(1920,1080))
            rgb=rep.AnnotatorRegistry.get_annotator("rgb");rgb.attach([product])
            movie=args.output/"grip.mp4";times=[]
            movie_hero=None
            max_magenta=0.
            cmd=[str(encoder),"-v","error","-f","rawvideo","-pix_fmt","rgb24","-s","1920x1080","-r",
                 str(FPS),"-i","-","-an","-c:v","libx264","-preset","fast","-crf","16","-pix_fmt","yuv420p",
                 "-movflags","+faststart",str(movie)]
            with subprocess.Popen(cmd,stdin=subprocess.PIPE) as process:
                try:
                    for idx,frame in enumerate(frames):
                        set_pose(frame);start=time.perf_counter();px=expose(rgb,1920,1080,48)
                        times.append(time.perf_counter()-start)
                        rgb_sample=px[::6,::6].astype(np.int16)
                        r,g,b=rgb_sample[:,:,0],rgb_sample[:,:,1],rgb_sample[:,:,2]
                        magenta_fraction=float(((r>125)&(b>125)&(r-g>45)&(b-g>45)).mean())
                        max_magenta=max(magenta_fraction,max_magenta)
                        if magenta_fraction>.0005:
                            raise ValueError(f"Diagnostic magenta visible in frame {idx}")
                        if idx==hero:
                            movie_hero=px[::3,::3].astype(np.int16)
                        process.stdin.write(px.tobytes())
                        if idx in (0,45,len(frames)-1):
                            Image.fromarray(px).save(args.output/("sample-%03d.jpg"%idx),quality=94,subsampling=0)
                        if idx%25==0:print("Recorded optical frame",idx,"of",len(frames),flush=True)
                finally:
                    process.stdin.close()
                if process.wait()!=0:raise RuntimeError("FFmpeg encoder failed")
            rgb.detach([product]);product.destroy()
            # Mark the specimen only after the complete production sequence has
            # been encoded. No production frame can inherit this RTX material.
            set_pose(frames[hero])
            product=rep.create.render_product("/World/PickupCamera",(2560,1440))
            rgb=rep.AnnotatorRegistry.get_annotator("rgb");rgb.attach([product])
            for _ in range(6):app.update()
            mask,low,high=observe_visibility(rgb)
            rgb.detach([product]);product.destroy()
            inside=np.zeros(mask.shape,dtype=bool)
            inside[low[1]:high[1],low[0]:high[0]]=True
            sampled=(inside&mask)[::4,::4]
            photo_rgb=beauty[::4,::4].astype(np.int16)[sampled]
            film_rgb=movie_hero[sampled]
            channel_error=np.median(np.abs(photo_rgb-film_rgb),axis=0)
            if not len(film_rgb) or max(channel_error)>16:
                raise ValueError(f"Movie and photograph disagree on the specimen color: {channel_error}")
            scene["production_color"]=dict(probe_after_all_frames=True,
                maximum_magenta_image_fraction=max_magenta,hero_pixels_compared=len(film_rgb),
                poster_median_srgb=np.median(photo_rgb,axis=0).tolist(),film_median_srgb=np.median(film_rgb,axis=0).tolist(),
                median_absolute_error_rgb=channel_error.tolist())
            media=encode_info(encoder,movie)
            gpu=shutil.which("nvidia-smi")
            gpu=subprocess.check_output([gpu,"--id=0","--query-gpu=name,driver_version,memory.total",
                                         "--format=csv,noheader"],text=True).strip() if gpu else None
            meta=dict(schema=trial["schema"],run_id=trial["run_id"],source=trial["source"],
                mode="RECORDED REPLAY",physics=trial["physics"],renderer="Isaac Sim 6.2 PathTracing",
                simulation_timeline="paused",decision_producer=trial["producer"],source_files_sha256=hashes,
                code_sha256_lf=source_code,
                optical_assets_sha256={k:digest(ROOT/k) for k in ASSETS},mechanism_sha256=digest(args.mechanism),
                gpu=gpu,scene=scene,observations=trial["observations"],frames=witness,
                photo=dict(file=photo.name,sha256=digest(photo),seq=frames[hero]["seq"],time_s=trial["hero"],
                           width=2560,height=1440,samples_setting=192),
                movie=dict(file=movie.name,sha256=digest(movie),first_seq=frames[0]["seq"],last_seq=frames[-1]["seq"],
                           first_time_s=trial["first"],last_time_s=trial["last"],width=1920,height=1080,fps=FPS,frames=len(frames),
                           samples_setting=48,probe=media,render_wall_s=dict(min=min(times),median=float(np.median(times)),
                           p95=float(np.percentile(times,95)),max=max(times))))
            (args.output/"media.json").write_text(json.dumps(meta,indent=2,allow_nan=False)+"\n",encoding="utf8",newline="\n")
            ctx.close_stage()
    finally:app.close()


def verify(folder,encoder=None):
    if not __debug__:raise RuntimeError("Enable Python assertions")
    meta=json.loads((folder/"media.json").read_bytes())
    frames,witness,hashes,summary=source_data()
    assert meta["source_files_sha256"]==hashes and meta["frames"]==witness and meta["run_id"]==RUN
    assert meta["source"]==DIRECTORY+"/motion" and digest(folder/"mechanism.json.gz")==meta["mechanism_sha256"]
    for k,v in meta["code_sha256_lf"].items():
        assert hashlib.sha256((ROOT/k).read_bytes().replace(b"\r\n",b"\n")).hexdigest()==v,k
    for k,v in meta["optical_assets_sha256"].items():assert digest(ROOT/k)==v,k
    assert meta["observations"]=={k:summary[k] for k in meta["observations"]}
    photo=meta["photo"];movie=meta["movie"]
    assert jpeg_dimensions(folder/photo["file"])==(photo["width"],photo["height"])==(2560,1440)
    assert photo["sha256"]==digest(folder/photo["file"]) and photo["time_s"]==HERO
    sample=next(f for f in witness if f["seq"]==photo["seq"])
    assert sample["simulation_s"]==HERO and sample["pad_l_contact"] and sample["pad_r_contact"] and not sample["source_contact"]
    assert movie["sha256"]==digest(folder/movie["file"]) and movie["fps"]==FPS and movie["frames"]==len(frames)
    assert (movie["first_seq"],movie["last_seq"])==(frames[0]["seq"],frames[-1]["seq"])
    info=encode_info(encoder,folder/movie["file"]) if encoder else movie["probe"]
    stream=info["streams"][0]
    assert (stream["width"],stream["height"],stream["r_frame_rate"],int(stream["nb_frames"]))==(1920,1080,"25/1",len(frames))
    assert abs(float(info["format"]["duration"])-len(frames)/FPS)<1.e-6
    if encoder:
        subprocess.run([str(encoder),"-v","error","-i",str(folder/movie["file"]),"-f","null","-"],check=True)
    return dict(run=RUN,links_per_frame=len(frames[0]["links"]),movie_frames=len(frames),physical_step_ms=2,
                poster_measured_time_s=HERO,registered_lift_clearance_mm=summary["minimum_lift_clearance_m"]*1000)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mechanism",type=Path,default=ROOT/"results/scout-grip-review/mechanism.json.gz")
    parser.add_argument("--output",type=Path,default=ROOT/"build/optics/grip-movie")
    parser.add_argument("--ffmpeg",type=Path);parser.add_argument("--preview",action="store_true")
    parser.add_argument("--verify",type=Path)
    args=parser.parse_args()
    if args.verify:print(json.dumps(verify(args.verify,args.ffmpeg),indent=2))
    else:
        if not args.ffmpeg and not args.preview:parser.error("Pass --ffmpeg for motion capture")
        if not args.ffmpeg:args.ffmpeg=Path("ffmpeg")
        render(args)
