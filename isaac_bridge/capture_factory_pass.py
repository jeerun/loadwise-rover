"""Photograph two independent factory carriers from the recorded passing-bay trial."""
import argparse
import csv
import gzip
import hashlib
import json
import math
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from isaac_bridge.capture_endurance import LINKS, SOURCES, sha
from sim.endurance import MODEL_ID, model_sha256


def load_pass(folder):
    trial = json.loads((folder/"trial.json").read_bytes())
    native = json.loads((folder/"receipt.json").read_bytes())
    poses = json.loads(gzip.decompress((folder/"poses.json.gz").read_bytes()))
    with (folder/"trace.csv").open(encoding="utf8", newline="") as stream:
        samples = list(csv.DictReader(stream))
    exchange = [json.loads(line) for line in gzip.decompress((folder/"exchange.ndjson.gz").read_bytes()).splitlines()]
    if (trial["control"] != "QNX 8.0" or trial["status"] != "PASS" or trial["mode"] != "rolling" or
        native["status"] != "passed" or native["guest_identity"]["system"] != "QNX" or
        native["exchange_sha256"] != sha(folder/"exchange.ndjson.gz") or
        trial["run_id"] != poses["run_id"] or trial["run_id"] != native["run_id"] or
        any(d["model_id"] != MODEL_ID or d["model_sha256"] != model_sha256() for d in (trial,poses)) or
        poses["link_order"] != list(LINKS) or len(samples) != len(poses["frames"]) or len(exchange) != len(samples)):
        raise ValueError("Require a completed rolling Gazebo trial with native QNX arbiter and two nine-link records")
    for name, digest in trial["files"].items():
        if sha(folder/name) != digest:
            raise ValueError(f"Changed passing-bay source {name}")
    for row,frame,wire in zip(samples,poses["frames"],exchange,strict=True):
        if (int(row["seq"]) != frame["seq"] or wire["seq"] != frame["seq"] or
            float(row["time_s"]) != frame["time_s"] or frame["seq"] != int(wire["reply"].split()[3])):
            raise ValueError("Pose, decision and Gazebo observation disagree on the same source sample")
    side_by_side = min(range(len(samples)), key=lambda i: abs(float(samples[i]["a_x_m"])-float(samples[i]["b_x_m"])))
    first = max(0, min(len(samples)-151, side_by_side-74))
    indexes = list(range(first, first+151, 2))
    if len(indexes) != 76 or any(abs(float(samples[b]["time_s"])-float(samples[a]["time_s"])-.04)>1e-8
                                 for a,b in zip(indexes,indexes[1:])):
        raise ValueError("Missing a complete 25 Hz encounter window")
    return trial,native,samples,poses["frames"],exchange,side_by_side,indexes


def barriers(stage,world):
    from isaac_bridge.finish import shell,material
    shell_mat=material(stage,"PassBarrierFoot",(.16,.19,.18),.60,.23)
    rail_mat=material(stage,"PassRail",(.61,.35,.048),.42,.32)
    post_mat=material(stage,"PassPost",(.101,.137,.14),.40,.54)
    count=0
    for model in ET.parse(world).findall("./world/model"):
        box=model.find("link[@name='barrier']/collision/geometry/box/size")
        if box is None:
            continue
        x,y,z,*angles=map(float,model.findtext("pose").split())
        a,b,h=map(float,box.text.split())
        if any(angles) or abs(h/2-z)>1e-7:
            raise ValueError("Unrecognized physical barrier frame")
        path="/World/ActualBarriers/"+model.get("name");count+=1
        shell(stage,path+"/Boot",(x,y,.049),(a,b,.098),.012,shell_mat)
        shell(stage,path+"/TopRail",(x,y,h-.036),(a-.006,b-.006,.072),.010,rail_mat)
        length=max(a,b);posts=max(2,math.ceil(length/1.22)+1)
        for i in range(posts):
            d=(length-.12)*(i/(posts-1)-.5)
            pos=(x+(d if a>=b else 0),y+(d if b>a else 0),h/2)
            shell(stage,path+f"/Upright{i}",pos,(.059,.059,h-.066),.003,post_mat)
    if count != 6:
        raise ValueError(f"Expected six open-bay barrier boxes, found {count}")
    return count


def render(args):
    trial,native,rows,frames,exchange,event,indexes=load_pass(args.source)
    from isaacsim import SimulationApp
    app=SimulationApp(dict(headless=True,width=640,height=360,disable_viewport_updates=True,
                           multi_gpu=False,fast_shutdown=False,renderer="PathTracing"))
    try:
        import carb
        import numpy as np
        import omni.replicator.core as rep
        import omni.timeline
        import omni.usd
        from PIL import Image
        from pxr import Gf,UsdGeom,UsdShade
        from isaac_bridge.endurance_vehicle import stage_for_profile
        from isaac_bridge.endurance_scene import test_bay
        with tempfile.TemporaryDirectory(dir=ROOT/"build",prefix="factory-pass-",ignore_cleanup_errors=True) as cache_dir:
            cache=Path(cache_dir)
            source=stage_for_profile(trial["profile"])
            asset=cache/"carrier.usdc";source.GetRootLayer().Export(str(asset))
            ctx=omni.usd.get_context();ctx.new_stage();stage=ctx.get_stage()
            world=UsdGeom.Xform.Define(stage,"/World");stage.SetDefaultPrim(world.GetPrim())
            UsdGeom.SetStageMetersPerUnit(stage,1.);UsdGeom.SetStageUpAxis(stage,UsdGeom.Tokens.z)
            test_bay(stage,cache/"textures")
            guards=barriers(stage,args.source/"world.sdf")
            rigs={}
            for label in ("a","b"):
                root=f"/World/Cell/Carrier_{label}"
                node=UsdGeom.Xform.Define(stage,root);node.GetPrim().GetReferences().AddReference(str(asset),"/World")
                rigs[label]=[UsdGeom.Xformable(stage.GetPrimAtPath(root+"/Rover/"+link)).GetOrderedXformOps() for link in LINKS]
                caster=stage.GetPrimAtPath(root+"/Rover/wheel_fl/Rotating/TubelessCarcass")
                if not UsdShade.MaterialBindingAPI(caster).ComputeBoundMaterial()[0]:
                    raise ValueError("Referenced carrier lost its optical materials")
                if label=="b":
                    for finish,color in (("Case",(.050,.270,.34)),("DarkOrange",(.017,.103,.134))):
                        shader=UsdShade.Shader.Get(stage,root+"/GuardianFinish/Endurance"+finish+"/Surface")
                        shader.GetInput("diffuseColor").Set(Gf.Vec3f(*color))
            targets=[frames[event]["poses_"+k][0][:3] for k in ("a","b")]
            tx=sum(row[0] for row in targets)/2;ty=sum(row[1] for row in targets)/2
            target=Gf.Vec3d(tx,ty,.18);eye=Gf.Vec3d(tx+1.32,-2.75,4.05)
            camera=UsdGeom.Camera.Define(stage,"/World/PassCamera")
            camera.AddTransformOp().Set(Gf.Matrix4d().SetLookAt(eye,target,Gf.Vec3d(0,0,1)).GetInverse())
            camera.CreateHorizontalApertureAttr(36.);camera.CreateVerticalApertureAttr(20.25)
            camera.CreateFocalLengthAttr(33.);camera.CreateClippingRangeAttr((.03,100))
            timeline=omni.timeline.get_timeline_interface();timeline.pause();timeline.commit()
            rep.orchestrator.set_capture_on_play(False)
            cfg=carb.settings.get_settings()
            for k,v in {"post/tonemap/op":4,"post/tonemap/filmIso":200.,"post/tonemap/whitepoint":6400.,
                        "post/motionblur/enabled":False,"post/dof/enabled":False,"post/aa/op":0,
                        "pathtracing/totalSpp":128,"pathtracing/spp":8,"pathtracing/maxBounces":6,
                        "pathtracing/optixDenoiser/enabled":True}.items():cfg.set("/rtx/"+k,v)
            product=rep.create.render_product(str(camera.GetPath()),(1920,1080))
            rgb=rep.AnnotatorRegistry.get_annotator("rgb");rgb.attach([product])
            def photograph(i,subframes):
                state=frames[i]
                for label,links in rigs.items():
                    for (loc,ori),p in zip(links,state["poses_"+label],strict=True):
                        if not all(math.isfinite(v) for v in p) or abs(sum(v*v for v in p[3:])-1)>1e-5:
                            raise ValueError("Invalid observed wheel or body orientation")
                        loc.Set(Gf.Vec3d(*p[:3]));ori.Set(Gf.Quatd(p[6],Gf.Vec3d(*p[3:6])))
                app.update();rep.orchestrator.step(rt_subframes=subframes,delta_time=0,wait_for_render=True)
                arr=np.ascontiguousarray(np.asarray(rgb.get_data())[:,:,:3])
                if arr.shape!=(1080,1920,3) or timeline.is_playing() or arr[::8,::8].std()<15:
                    raise ValueError("Invalid paused optical readback")
                return arr
            for _ in range(12):app.update()
            poster=args.output/"passing-bay.jpg";film=args.output/"passing-bay.mp4"
            Image.fromarray(photograph(event,16)).save(poster,quality=95,subsampling=0)
            cfg.set("/rtx/rendermode","RealTimePathTracing");cfg.set("/rtx/post/aa/op",4)
            photograph(indexes[0],8)
            cmd=[str(args.ffmpeg),"-v","error","-n","-f","rawvideo","-pixel_format","rgb24","-video_size","1920x1080",
                 "-framerate","25","-i","pipe:0","-an","-c:v","libx264","-preset","fast","-crf","17","-threads","6",
                 "-pix_fmt","yuv420p","-g","25","-movflags","+faststart",str(film)]
            proc=subprocess.Popen(cmd,stdin=subprocess.PIPE)
            try:
                for i in indexes:proc.stdin.write(memoryview(photograph(i,4)))
                proc.stdin.close()
                if proc.wait()!=0:raise RuntimeError("Encounter encoder failed")
            finally:
                if proc.poll() is None:proc.kill();proc.wait()
            rgb.detach([product]);product.destroy()
            identity=trial["run_id"]
            def witness(i):
                row=rows[i]
                return dict(seq=frames[i]["seq"],time_s=frames[i]["time_s"],reason=row["reason"],
                            a_state=row["a_state"],b_state=row["b_state"],clearance_m=float(row["clearance_m"]),
                            a_speed_mps=float(row["a_speed_mps"]),b_speed_mps=float(row["b_speed_mps"]),
                            native_reply=exchange[i]["reply"])
            stream=json.loads(subprocess.check_output([str(args.ffmpeg.with_name("ffprobe"+args.ffmpeg.suffix)),"-v","error",
                "-count_frames","-select_streams","v:0","-show_entries","stream=width,height,nb_read_frames,r_frame_rate,duration",
                "-of","json",str(film)]))["streams"][0]
            if (stream["width"],stream["height"],stream["r_frame_rate"],int(stream["nb_read_frames"]))!=(1920,1080,"25/1",len(indexes)):
                raise ValueError("Encoded motion differs from measured sequence")
            manifest=dict(schema="loadwise-factory-passing-film/1",mode="RECORDED REPLAY",run_id=identity,
                          model_id=MODEL_ID,model_sha256=model_sha256(),profile=trial["profile"],
                          source_folder=args.source.relative_to(ROOT).as_posix(),source_files_sha256={
                              name:sha(args.source/name) for name in (*trial["files"],"trial.json","receipt.json","exchange.ndjson.gz")},
                          code_sha256_lf={p:hashlib.sha256((ROOT/p).read_bytes().replace(b"\r\n",b"\n")).hexdigest()
                              for p in (*SOURCES,"isaac_bridge/capture_factory_pass.py")},
                          engine="Isaac Sim 6.2.0, paused optical stage",physics=trial["plant"],
                          authority="Native QNX traffic arbiter chose lanes, speed caps and holds; host steering and wheel effort followed those commands.",
                          guest=native["guest_identity"],barrier_count=guards,cargo_identity={"a":"orange","b":"teal"},
                          pose_links_per_frame=18,camera=dict(eye_m=list(eye),target_m=list(target),focal_mm=33.,aperture_mm=36.),
                          photo=dict(file=poster.name,sha256=sha(poster),render_mode="PathTracing",samples_setting=128,**witness(event)),
                          movie=dict(file=film.name,sha256=sha(film),render_mode="RTX real time, native DLAA",stream=stream,
                                     sequence=[witness(i) for i in indexes]))
            smi=shutil.which("nvidia-smi")
            if smi:
                manifest["gpu"]=subprocess.check_output([smi,"--id=0","--query-gpu=name,driver_version,memory.total",
                                                         "--format=csv,noheader"],text=True).strip()
            (args.output/"media.json").write_text(json.dumps(manifest,indent=2,allow_nan=False)+"\n",encoding="utf8",newline="\n")
            ctx.close_stage()
    finally:
        app.close()


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source",type=Path,required=True);parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--ffmpeg",type=Path,required=True)
    args=parser.parse_args();args.source=args.source.resolve();args.output=args.output.resolve()
    if not args.ffmpeg.is_file():parser.error("Specify the local FFmpeg executable")
    args.output.mkdir(exist_ok=False,parents=True)
    render(args)
