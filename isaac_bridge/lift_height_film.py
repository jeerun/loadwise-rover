"""Film measured fork and onboard-platform trajectories in the original LoadWise warehouse."""
import argparse
import gzip
import hashlib
import json
import math
from pathlib import Path
import shutil
import subprocess
import sys
import time


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
FPS = 25
SIZE = (1920,1080)
INPUTS = {"low":"forklift/qnx-low","high":"forklift/qnx-high","fork-cycle":"lift-cycle/2ms",
          "platform":"platform-lift/qnx-high","platform-low":"platform-lift/qnx-low"}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def recording(folder):
    mission=json.loads((folder/"mission.json").read_bytes())
    if "artifacts" in mission and "run" in mission:
        mission={**mission,"artifact_sha256":mission["artifacts"],"run_id":mission["run"]}
    journal=json.loads(gzip.decompress((folder/"poses.json.gz").read_bytes()))
    for name,digest in mission["artifact_sha256"].items():
        if sha(folder/name)!=digest:
            raise ValueError(f"Changed {name} in {folder}")
    order=journal["link_order"]
    if journal["run_id"]!=mission["run_id"] or len(set(order))!=len(order):
        raise ValueError("Uncorrelated pose journal")
    rows=journal["frames"]
    for i,f in enumerate(rows):
        if (f["tick"]!=i or abs(f["time_s"]-.02*(i+1))>1e-5 or len(f["poses"])!=len(order)
                or any(len(v)!=7 or not all(map(math.isfinite,v)) or abs(sum(x*x for x in v[3:])-1)>.00005
                       for v in f["poses"])):
            raise ValueError(f"Invalid 50 Hz observation at {i}")
    return mission,order,rows


def transform(pose):
    from pxr import Gf
    return Gf.Matrix4d(1).SetRotate(Gf.Quatd(pose[6],Gf.Vec3d(*pose[3:6]))).SetTranslateOnly(Gf.Vec3d(*pose[:3]))


def operator(stage,path):
    from pxr import UsdGeom
    xf=UsdGeom.Xformable(stage.GetPrimAtPath(path))
    if not xf:
        raise ValueError(f"Missing optical link {path}")
    return xf.MakeMatrixXform()


def set_hall(stage):
    from pxr import UsdGeom, UsdLux
    from isaac_bridge.industrial_gallery import lighting
    from isaac_bridge.industrial_racks import apply_environment
    apply_environment(stage)
    UsdLux.DomeLight.Define(stage,"/World/Fill")
    UsdLux.DistantLight.Define(stage,"/World/Key")
    lighting(stage)
    cam=UsdGeom.Camera.Define(stage,"/World/LiftCamera")
    cam.CreateHorizontalApertureAttr(.36)
    cam.CreateVerticalApertureAttr(.2025)
    cam.CreateClippingRangeAttr((.005,150))
    cam.CreateFStopAttr(0)
    return cam, cam.AddTransformOp()


def platform_scene(ctx,work):
    from pxr import Gf, Sdf, UsdGeom, UsdPhysics
    from operator_ui.export_studio_assets import optical_stage,PAYLOAD
    from isaac_bridge.lifting_hardware import DeckLinkage
    from isaac_bridge.finish import BASE
    # Build this presentation on a fresh empty stage for each run. The source
    # product skin is the same calibrated cargo AMR used in the warehouse gallery.
    src=optical_stage("raised_offset",work)
    layer=src.Flatten()
    stage_file=(work/"platform-product.usdc").resolve()
    layer.Export(str(stage_file))
    if not ctx.open_stage(str(stage_file)):
        raise RuntimeError("Could not open optical platform scene")
    stage=ctx.get_stage()
    stage.SetEditTarget(stage.GetSessionLayer())
    for node in list(stage.Traverse()):
        if node.IsA(UsdPhysics.Scene):
            node.SetActive(False)
        elif node.HasAPI(UsdPhysics.RigidBodyAPI):
            UsdPhysics.RigidBodyAPI(node).CreateRigidBodyEnabledAttr(False)
    UsdGeom.Xformable(stage.GetPrimAtPath("/World/Rover")).ClearXformOpOrder()
    tray="/World/IndependentTray"
    case="/World/RetainedCargo"
    UsdGeom.Xform.Define(stage,tray)
    UsdGeom.Xform.Define(stage,case)
    case_origin=UsdGeom.Xform.Define(stage,case+"/OriginalProduct")
    case_origin.AddTranslateOp().Set((0,.13,-.960))
    hidden=[]
    for node in list(stage.GetPrimAtPath(BASE).GetChildren()):
        name=node.GetName()
        if not name.startswith(PAYLOAD):
            continue
        if name!="cargo" and not name.startswith(("Upright","RackDiagonal")):
            if not Sdf.CopySpec(layer,node.GetPath(),stage.GetSessionLayer(),case_origin.GetPath().AppendChild(name)):
                raise RuntimeError(f"Could not transplant product skin {name}")
        UsdGeom.Imageable(node).MakeInvisible()
        hidden.append(name)
    if len(hidden)<28:
        raise ValueError("Original rigid rack or cargo skin was not fully located")
    mechanism=DeckLinkage(stage,BASE,tray)
    cam, lens=set_hall(stage)
    ops={name:operator(stage,path) for name,path in
         {"base":BASE,"platform":tray,"cargo":case,
          **{f"wheel_{c}":f"/World/Rover/wheel_{c}" for c in ("fl","fr","rl","rr")}}.items()}
    knuckles={c:operator(stage,f"/World/Rover/knuckle_{c}") for c in ("fl","fr","rl","rr")}

    def place(poses):
        matrices={k:transform(v) for k,v in poses.items()}
        for k,op in ops.items():
            op.Set(matrices[k])
        base=matrices["base"]
        relative=matrices["platform"]*base.GetInverse()
        mechanism.update(relative.ExtractTranslation()[2])
        for c,op in knuckles.items():
            wheel=matrices["wheel_"+c]
            # Visible cast bearing carries the measured spin axis without following tire spin.
            axis=wheel.TransformDir(Gf.Vec3d(0,1,0))
            yaw=math.degrees(math.atan2(-axis[0],axis[1]))
            op.Set(Gf.Matrix4d().SetRotate(Gf.Rotation(Gf.Vec3d(0,0,1),yaw)).SetTranslateOnly(wheel.ExtractTranslation()))
        xyz=base.ExtractTranslation()
        heading=base.TransformDir(Gf.Vec3d(1,0,0))
        angle=math.atan2(heading[1],heading[0])
        vec=lambda x,y,z: Gf.Vec3d(x*math.cos(angle)-y*math.sin(angle),x*math.sin(angle)+y*math.cos(angle),z)
        target=xyz+vec(0,-.045,.482)
        eye=target+vec(1.05,-1.63,.37)
        lens.Set(Gf.Matrix4d().SetLookAt(eye,target,Gf.Vec3d(0,0,1)).GetInverse())
        cam.GetFocalLengthAttr().Set(.291)
        return relative.ExtractTranslation()[2]
    return stage,place,dict(rig="dual two-stage guided scissor and sliding drive nut",axes="x forward, y left, z up",
                            camera="base yaw follow, same focal length and target height through the cycle",
                            hidden_original_rack_and_case=hidden,scissor_pin_spacing_m=.320,
                            scope="Rigid platform and cargo use independent observed poses. Pivots, drive and bearings are optical kinematics.")


def fork_scene(ctx,frames_dir,cache):
    from pxr import Gf,Sdf,UsdGeom
    import numpy as np
    from isaac_bridge.studio_atlas import make_meshes,presentation_hash,verify
    from isaac_bridge.industrial_gallery import quad,textured
    from isaac_bridge.lifting_hardware import ForkGuides
    template=frames_dir/"07.json"
    source,_=verify(template)
    atlas=json.loads((ROOT/"results/vehicle-atlas/atlas.json").read_bytes())
    expected=next(s for s in atlas["shots"] if s["index"]==7)
    if presentation_hash(source)!=expected["presentation_sha256"]:
        raise ValueError("Regenerate the matching forklift mesh snapshot from Vehicle Studio")
    posefile=ROOT/"results"/source["directory"]/"poses.json.gz"
    original=json.loads(gzip.decompress(posefile.read_bytes()))
    snap=min(original["frames"],key=lambda f:abs(f["time_s"]-source["time"]))
    origins=dict(zip(original["link_order"],snap["poses"]))
    ctx.new_stage()
    stage=ctx.get_stage()
    stage.SetDefaultPrim(UsdGeom.Xform.Define(stage,"/World").GetPrim())
    UsdGeom.SetStageMetersPerUnit(stage,1.)
    UsdGeom.SetStageUpAxis(stage,UsdGeom.Tokens.z)
    cam,lens=set_hall(stage)
    epoxy=textured(stage,"MeasuredApron",dict(diffuseColor=cache/"epoxy-srgb.png",
                   roughness=cache/"epoxy-roughness.png",normal=cache/"epoxy-normal.png"))
    quad(stage,"/World/Floor",[(-35,-15,-.0004),(25,-15,-.0004),(25,15,-.0004),(-35,15,-.0004)],epoxy,
         ((0,0),(30,0),(30,15),(0,15)))
    ops={}
    for link,origin in origins.items():
        root="/World/Machine/"+link
        UsdGeom.Xform.Define(stage,root)
        inv=np.array(transform(origin).GetInverse())
        instances=[{**inst,"matrix":(np.array(inst["matrix"]).reshape(4,4)@inv).reshape(-1).tolist()}
                   for inst in source["instances"] if inst["link"]==link]
        if not instances:
            raise ValueError("No optical skin for "+link)
        make_meshes(stage,{**source,"instances":instances},cache)
        edit=Sdf.BatchNamespaceEdit()
        edit.Add("/World/Frame",root+"/ProductSkin")
        if not stage.GetRootLayer().Apply(edit):
            raise RuntimeError("Could not mount "+link+" skin")
        ops[link]=operator(stage,root)
    mechanism=ForkGuides(stage,"/World/Machine/base","/World/Machine/fork")

    def place(poses):
        matrices={k:transform(v) for k,v in poses.items()}
        for k,op in ops.items():
            op.Set(matrices[k])
        base=matrices["base"]
        q=(matrices["fork"]*base.GetInverse()).ExtractTranslation()[2]
        mechanism.update(q)
        a=base.ExtractTranslation()
        b=matrices["load"].ExtractTranslation()
        forward=base.TransformDir(Gf.Vec3d(1,0,0))
        angle=math.atan2(forward[1],forward[0])
        # Slight front three-quarter throughout the trip while keeping pallet and tire contacts in frame.
        target=Gf.Vec3d(.46*a[0]+.54*b[0],.46*a[1]+.54*b[1],.408)
        dx,dy=.84,-1.80
        eye=target+Gf.Vec3d(dx*math.cos(angle)-dy*math.sin(angle),dx*math.sin(angle)+dy*math.cos(angle),.39)
        lens.Set(Gf.Matrix4d().SetLookAt(eye,target,Gf.Vec3d(0,0,1)).GetInverse())
        cam.GetFocalLengthAttr().Set(.303)
        return q
    return stage,place,dict(rig="paired overhead rams, racing faces and carriage shoes",
                            camera="fixed base-heading three-quarter angle, horizontal target follows pallet and chassis",
                            source_atlas_hash=expected["presentation_sha256"],source_asset="operator_ui/static/studio-assets.json.gz",
                            scope="Seven physical links use measured transforms. Nested ram sleeves illustrate the observed prismatic travel.")


def render(args,app,ctx,rep,cfg,case):
    import numpy as np
    import omni.timeline
    from PIL import Image
    from isaac_bridge.render_replay import properties
    folder=ROOT/"results"/INPUTS[case]
    mission,order,rows=recording(folder)
    proof=None
    if case in ("low","high"):
        from operator_ui.export_forklift import trial
        proof=trial(folder,case)["native"]["receipt_sha256"]
    if case.startswith("platform"):
        stage,place,info=platform_scene(ctx,args.work)
    else:
        stage,place,info=fork_scene(ctx,args.frames,args.cache)
    timeline=omni.timeline.get_timeline_interface()
    timeline.pause()
    timeline.commit()
    rep.orchestrator.set_capture_on_play(False)
    cfg.set("/rtx/rendermode","RayTracedLighting")
    media=args.out/(case+".mp4")
    poster=args.out/(case+".jpg")
    product=rep.create.render_product("/World/LiftCamera",SIZE)
    rgb=rep.AnnotatorRegistry.get_annotator("rgb")
    rgb.attach([product])
    first=rows[1]
    frames=rows[1::2]
    elevations=[]
    then=time.monotonic()
    def pose(f):
        return dict(zip(order,f["poses"]))
    def pixels(count):
        rep.orchestrator.step(rt_subframes=count,delta_time=0,wait_for_render=True)
        frame=np.ascontiguousarray(np.asarray(rgb.get_data())[:,:,:3])
        if frame.shape!=(SIZE[1],SIZE[0],3) or timeline.is_playing():
            raise RuntimeError("Invalid optical capture or timeline advanced")
        return frame
    # Select the first fully raised settled pose for a matched, sharply resolved product portrait.
    measure=lambda f: (transform(pose(f)[order[1]])*transform(pose(f)["base"]).GetInverse()).ExtractTranslation()[2]
    raw_height=[measure(f) for f in frames]
    hi=max(raw_height)
    poster_index=next(i for i,v in enumerate(raw_height) if v>=hi-.003)
    if case=="platform":
        poster_index=min(range(len(frames)),key=lambda i:abs(frames[i]["time_s"]-mission["events"]["carry"]))
    place(pose(frames[poster_index]))
    for _ in range(28):
        app.update()
    cfg.set("/rtx/rendermode","PathTracing")
    for _ in range(3):
        img=pixels(16)
    if not 15<img.mean()<218 or img.std()<17:
        raise ValueError("Unexpected exposure of the photographed product")
    Image.fromarray(img).save(poster,quality=95,subsampling=0)
    print(f"PORTRAIT {case} at {frames[poster_index]['time_s']} s",flush=True)
    if case=="platform":
        from pxr import Gf, UsdGeom
        detail_index=min(range(poster_index+1),key=lambda i:abs(raw_height[i]-.652))
        witness=frames[detail_index]
        p=pose(witness)
        place(p)
        b=transform(p["base"])
        target=b.Transform(Gf.Vec3d(0,-.080,.475))
        eye=b.Transform(Gf.Vec3d(.55,-.93,.56))
        cam=UsdGeom.Camera(stage.GetPrimAtPath("/World/LiftCamera"))
        cam.GetOrderedXformOps()[0].Set(Gf.Matrix4d().SetLookAt(eye,target,Gf.Vec3d(0,0,1)).GetInverse())
        cam.GetFocalLengthAttr().Set(.455)
        for _ in range(3):
            detail=pixels(16)
        image=args.out/"platform-linkage.jpg"
        Image.fromarray(detail).save(image,quality=95,subsampling=0)
        info["linkage_detail"]=dict(file=image.name,sha256=sha(image),sim_time_s=witness["time_s"],source_tick=witness["tick"])
    if args.stills:
        rgb.detach([product])
        product.destroy()
        return
    cfg.set("/rtx/rendermode","RayTracedLighting")
    place(pose(first))
    for _ in range(10):
        app.update()
    command=[str(args.ffmpeg),"-hide_banner","-loglevel","error","-y","-f","rawvideo","-pix_fmt","rgb24",
             "-s",f"{SIZE[0]}x{SIZE[1]}","-r",str(FPS),"-i","-","-an","-c:v","libx264","-preset","veryfast",
             "-crf","20","-g","25","-pix_fmt","yuv420p","-movflags","+faststart",str(media)]
    process=subprocess.Popen(command,stdin=subprocess.PIPE)
    try:
        for seq,f in enumerate(frames):
            elevations.append(place(pose(f)))
            arr=pixels(2)
            process.stdin.write(memoryview(arr))
            if seq%100==0:
                print(f"FILM {case} {seq+1}/{len(frames)}",flush=True)
        process.stdin.close()
        if process.wait()!=0:
            raise RuntimeError("H.264 encoder failed")
    finally:
        if process.poll() is None:
            process.kill()
            process.wait()
        rgb.detach([product])
        product.destroy()
    native=folder/"native-session/native.json"
    info.update(key=case,source_run=mission["run_id"],source_dir=folder.relative_to(ROOT).as_posix(),
                source_mode=mission.get("mode",mission.get("producer")),source_artifacts=mission["artifact_sha256"],
                source_mission_sha256=sha(folder/"mission.json"),native_fork_receipt_sha256=proof,
                native_receipt_sha256=sha(native) if native.is_file() else None,
                video=media.name,poster=poster.name,video_sha256=sha(media),poster_sha256=sha(poster),
                first_sim_time_s=first["time_s"],last_sim_time_s=frames[-1]["time_s"],fps=FPS,
                frame_count=len(frames),first_source_tick=first["tick"],source_tick_stride=2,
                poster_sim_time_s=frames[poster_index]["time_s"],dimensions=list(SIZE),
                observed_relative_link_z_range_m=[min(elevations),max(elevations)],
                renderer="Isaac Sim 6.2.0",gpu=properties(),elapsed_wall_s=round(time.monotonic()-then,2),
                movie_render_mode="RayTracedLighting",poster_render_mode="PathTracing, 128 spp",
                code_sha256_lf={p.name:hashlib.sha256(p.read_bytes().replace(b"\r\n",b"\n")).hexdigest()
                                for p in (Path(__file__),Path(__file__).with_name("lifting_hardware.py"))})
    manifest=args.out/"media.json"
    data=json.loads(manifest.read_bytes()) if manifest.exists() else dict(schema="loadwise-lift-films/1",mode="RECORDED REPLAY",clips={})
    data["clips"][case]=info
    manifest.write_text(json.dumps(data,indent=2,allow_nan=False)+"\n",encoding="utf-8",newline="\n")
    print(f"READY {case} {len(frames)} x 1080p in {info['elapsed_wall_s']}s",flush=True)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases",nargs="+",choices=INPUTS,required=True)
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--ffmpeg",type=Path,default=shutil.which("ffmpeg"))
    parser.add_argument("--work",type=Path,default=ROOT/"build/lift-film-work")
    parser.add_argument("--frames",type=Path,default=ROOT/"build/final-studio-frames")
    parser.add_argument("--cache",type=Path,default=ROOT/"build/industrial-textures")
    parser.add_argument("--stills",action="store_true",help="Capture photographic quality checks without starting an encoder.")
    args=parser.parse_args()
    if not args.stills and (not args.ffmpeg or not args.ffmpeg.is_file()):
        parser.error("Pass the verified FFmpeg executable for this installation")
    args.out.mkdir(exist_ok=True,parents=True)
    args.work.mkdir(exist_ok=True,parents=True)
    from isaacsim import SimulationApp
    app=SimulationApp({"headless":True,"width":SIZE[0],"height":SIZE[1],"multi_gpu":False,"renderer":"RayTracedLighting"})
    try:
        import carb
        import omni.replicator.core as rep
        import omni.usd
        settings=carb.settings.get_settings()
        for name,value in {"post/tonemap/op":4,"post/tonemap/filmIso":200.,"post/tonemap/whitepoint":6400.,
                           "post/motionblur/enabled":False,"post/dof/enabled":False,"pathtracing/totalSpp":128,
                           "pathtracing/spp":8,"pathtracing/maxBounces":5,"pathtracing/optixDenoiser/enabled":True}.items():
            settings.set("/rtx/"+name,value)
        for case in args.cases:
            render(args,app,omni.usd.get_context(),rep,settings,case)
    finally:
        app.close()


if __name__=="__main__":
    main()
