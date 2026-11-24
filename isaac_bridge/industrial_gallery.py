"""Photograph the observed four-wheel dock trials in an original, inert industrial workcell."""
import argparse
import csv
import gzip
import hashlib
import json
import math
import subprocess
import sys
from functools import lru_cache
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from isaac_bridge.render_replay import finish_surfaces, freeze, properties, sha
from operator_ui.rack_records import read_packets, read_samples
from operator_ui.target_records import route_proof

SPEC = {"aisle":("low_centered",1.36), "overview":("raised_offset",3.80), "detail":("low_centered",1.36)}
STAGES = {"low_centered":("low-film.usdc","industrial/low.json"), "raised_offset":("dock-film.usdc","dock.json")}
FILES = ("industrial_gallery.py","industrial_vehicle.py","industrial_racks.py","finish.py","render_replay.py")


def hashes():
    return {f:hashlib.sha256((ROOT/"isaac_bridge"/f).read_bytes().replace(b"\r\n",b"\n")).hexdigest() for f in FILES}


@lru_cache(maxsize=2)
def native_inputs(profile):
    folder=ROOT/"results/robot_motion"/(profile+"_adaptive")
    mission=json.loads((folder/"mission.json").read_bytes())
    if not route_proof(ROOT/"results",folder,mission):
        raise ValueError("Native execution or trace hash missing")
    read_samples(folder,mission)
    states, cmds=read_packets(folder/"packets.csv.gz",mission)
    with (folder/"trace.csv").open(encoding="utf8",newline="") as stream:
        readings={round(100*float(row["time_s"])):row for row in csv.DictReader(stream)}
    return mission,readings,states,cmds


def native(profile, seconds):
    mission,readings,states,cmds=native_inputs(profile)
    row=readings[round(100*seconds)]
    if row["reason"].startswith("HOST_"):
        return dict(authority="HOST",run_id=mission["run_id"],sequence=0,source_seq=0,source_tick=0,
                    sample_time_s=seconds,reason=row["reason"],steer_reason=row["steer_reason"],
                    requested_speed_mps=float(row["nominal_mps"]),approved_speed_mps=0.0,
                    observed_speed_mps=float(row["speed_mps"]),applied_target_mps=float(row["target_mps"]),
                    curvature_1pm=float(row["curvature_1pm"]))
    command=cmds[int(row["command_seq"])]
    state=states[int(command[4])]
    return dict(authority="QNX",run_id=mission["run_id"],sequence=int(command[3]),source_seq=int(command[4]),
                source_tick=int(command[5]),sample_time_s=seconds,reason=row["reason"],steer_reason=row["steer_reason"],
                requested_speed_mps=float(state[16]),approved_speed_mps=float(command[8]),
                observed_speed_mps=float(row["speed_mps"]),applied_target_mps=float(row["target_mps"]),
                curvature_1pm=float(row["curvature_1pm"]))


def textures(directory):
    import numpy as np
    from PIL import Image, ImageDraw, ImageFont
    directory.mkdir(parents=True,exist_ok=True)
    n=1024
    rng=np.random.default_rng(341824)
    noise=np.zeros((n,n),dtype=np.float32)
    for pixels,amplitude in ((10,3.0),(76,2.0),(400,1.1),(n,1.6)):
        field=Image.fromarray(rng.integers(0,255,(pixels,pixels),dtype=np.uint8))
        noise+=amplitude*(np.asarray(field.resize((n,n),Image.Resampling.BICUBIC),dtype=np.float32)-127)/76
    scars=Image.new("L",(n,n),0)
    lines=ImageDraw.Draw(scars)
    for _ in range(300):
        x,y,extent=rng.integers(0,n),rng.integers(0,n),rng.integers(3,60)
        lines.line((x,y,x+extent,y+int(rng.integers(-15,15))),fill=int(rng.integers(20,80)),width=1)
    sc=np.asarray(scars,dtype=np.float32)
    albedo=np.stack([np.clip(v+noise-.13*sc,0,255).astype("uint8") for v in (119,125,124)],axis=-1)
    Image.fromarray(albedo).save(directory/"epoxy-srgb.png")
    Image.fromarray(np.clip(122+noise*1.2+sc,90,185).astype("uint8")).convert("RGB").save(directory/"epoxy-roughness.png")
    gy,gx=np.gradient(noise*.12-sc*.065)
    normal=np.stack([128-gx,128-gy,np.full_like(gx,254)],axis=-1)
    Image.fromarray(np.clip(normal,0,255).astype("uint8")).save(directory/"epoxy-normal.png")
    def font(size):
        for name in ("bahnschrift.ttf","DejaVuSans.ttf","segoeui.ttf"):
            try:return ImageFont.truetype(name,size)
            except OSError:continue
        return ImageFont.load_default(size=size)
    for mark in ("plate","consignment"):
        dark=mark=="plate"
        bg,fg=("#22292a","#e4e5d6") if dark else ("#dfd9bc","#262824")
        label=Image.new("RGB",(640,192),bg)
        draw=ImageDraw.Draw(label)
        if dark:
            for j in range(3):
                x=18+j*24
                draw.polygon(((x,95),(x+22,47),(x+34,47),(x+13,95)),fill="#e9ae51")
            draw.text((106,23),"LOADWISE",font=font(76),fill=fg)
            draw.line((21,113,620,113),fill="#929281",width=2)
            draw.text((22,123),"FIELD SYSTEMS    /    LW-04",font=font(37),fill=fg)
        else:
            draw.text((17,8),"LOADWISE  /  COMPONENTS",font=font(29),fill=fg)
            draw.text((15,46),"30.0 KG     RIGID PAYLOAD",font=font(34),fill=fg)
            x=20
            for width in rng.integers(1,7,size=120):
                draw.rectangle((x,110,x+int(width),171),fill=fg)
                x+=int(width)+3
        label.save(directory/(mark+".png"))
    return directory


def textured(stage, name, paths, rough=.5):
    from pxr import Sdf, UsdShade
    from isaac_bridge.finish import material
    mat=material(stage,name,(.18,.19,.19),rough)
    shader=UsdShade.Shader(stage.GetPrimAtPath(mat.GetPath().AppendChild("Surface")))
    uv=UsdShade.Shader.Define(stage,mat.GetPath().AppendChild("UV"))
    uv.CreateIdAttr("UsdPrimvarReader_float2");uv.CreateInput("varname",Sdf.ValueTypeNames.Token).Set("st")
    uv.CreateOutput("result",Sdf.ValueTypeNames.Float2)
    for field,path in paths.items():
        tex=UsdShade.Shader.Define(stage,mat.GetPath().AppendChild("Map"+field.title()))
        tex.CreateIdAttr("UsdUVTexture")
        tex.CreateInput("file",Sdf.ValueTypeNames.Asset).Set(Sdf.AssetPath(path.resolve().as_posix()))
        tex.CreateInput("st",Sdf.ValueTypeNames.Float2).ConnectToSource(uv.ConnectableAPI(),"result")
        tex.CreateInput("sourceColorSpace",Sdf.ValueTypeNames.Token).Set("sRGB" if field=="diffuseColor" else "raw")
        for axis in "ST": tex.CreateInput("wrap"+axis,Sdf.ValueTypeNames.Token).Set("repeat")
        channel="r" if field=="roughness" else "rgb"
        typ=Sdf.ValueTypeNames.Float if channel=="r" else Sdf.ValueTypeNames.Float3
        tex.CreateOutput(channel,typ)
        if field=="normal":
            tex.CreateInput("scale",Sdf.ValueTypeNames.Float4).Set((2,2,2,1))
            tex.CreateInput("bias",Sdf.ValueTypeNames.Float4).Set((-1,-1,-1,0))
        shader.CreateInput(field,{"diffuseColor":Sdf.ValueTypeNames.Color3f,"roughness":Sdf.ValueTypeNames.Float,
                           "normal":Sdf.ValueTypeNames.Normal3f}[field]).ConnectToSource(tex.ConnectableAPI(),channel)
    return mat


def quad(stage, name, corners, mat, uv=((0,0),(1,0),(1,1),(0,1))):
    from pxr import Sdf,UsdGeom
    from isaac_bridge.finish import bind
    mesh=UsdGeom.Mesh.Define(stage,name)
    mesh.CreatePointsAttr(corners);mesh.CreateFaceVertexCountsAttr([4]);mesh.CreateFaceVertexIndicesAttr([0,1,2,3])
    mesh.CreateSubdivisionSchemeAttr("none");mesh.CreateDoubleSidedAttr(True)
    UsdGeom.PrimvarsAPI(mesh.GetPrim()).CreatePrimvar("st",Sdf.ValueTypeNames.TexCoord2fArray,UsdGeom.Tokens.vertex).Set(uv)
    bind(mesh.GetPrim(),mat)


def floor_and_marks(stage, texture, profile):
    from pxr import UsdGeom
    from isaac_bridge.finish import BASE, block, material
    UsdGeom.Imageable(stage.GetPrimAtPath("/World/LoadingBay")).MakeInvisible()
    for path in ("/World/StripeLeft","/World/StripeRight"):
        UsdGeom.Imageable(stage.GetPrimAtPath(path)).MakeInvisible()
    glossy=textured(stage,"HallConcrete",dict(diffuseColor=texture/"epoxy-srgb.png",
                    roughness=texture/"epoxy-roughness.png",normal=texture/"epoxy-normal.png"))
    z=.00015
    quad(stage,"/World/IndustrialFloor/Concrete",[(-29,-8,z),(17,-8,z),(17,11,z),(-29,11,z)],glossy,
         ((0,0),(23,0),(23,9.5),(0,9.5)))
    seam=material(stage,"ExpansionJoint",(.043,.047,.045),.75)
    paint=material(stage,"TrafficAmber",(.61,.32,.054),.49)
    white=material(stage,"LaneWhite",(.62,.65,.58),.53)
    for i,x in enumerate(range(-25,17,4)):
        block(stage,f"/World/IndustrialFloor/X{i}",(x,1,.00045),(.009,18,.00025),seam)
    for i,y in enumerate(range(-7,11,4)):
        block(stage,f"/World/IndustrialFloor/Y{i}",(-5,y,.00042),(45,.009,.00022),seam)
    for i,x in enumerate(range(-19,12)):
        block(stage,f"/World/IndustrialFloor/Lane{i}",(x,-.94,.00083),(.64,.037,.00025),paint)
    for k in range(2):
        block(stage,f"/World/IndustrialFloor/Dock{k}",(5.45,4.19+k*.12,.0009),(1.24,.049,.0004),white)
    plate=textured(stage,"CompanyMetal",{"diffuseColor":texture/"plate.png"},.34)
    paper=textured(stage,"ConsignmentLabel",{"diffuseColor":texture/"consignment.png"},.65)
    quad(stage,BASE+"/CompanyLabel",[(.338,-.082,.141),(.338,.082,.141),(.338,.082,.185),(.338,-.082,.185)],plate)
    cargo=stage.GetPrimAtPath(BASE+"/cargo").GetAttribute("xformOp:translate").Get()
    x,y,h=cargo
    quad(stage,BASE+"/ShippingLabel",[(x+.192,y-.069,h-.046),(x+.192,y+.069,h-.046),
                                      (x+.192,y+.069,h-.005),(x+.192,y-.069,h-.005)],paper)


def lighting(stage):
    from pxr import Gf, UsdGeom, UsdLux
    dome=UsdLux.DomeLight(stage.GetPrimAtPath("/World/Fill"))
    dome.CreateIntensityAttr(270.);dome.CreateColorAttr((.75,.85,1.0))
    sun=UsdLux.DistantLight(stage.GetPrimAtPath("/World/Key"))
    sun.CreateIntensityAttr(1700.);sun.CreateAngleAttr(2.1);sun.CreateColorAttr((1.0,.81,.61))
    UsdGeom.Xformable(sun).ClearXformOpOrder()
    UsdGeom.Xformable(sun).AddTransformOp(opSuffix="window").Set(
        Gf.Matrix4d().SetLookAt(Gf.Vec3d(-6,-9,7),Gf.Vec3d(2,0,0),Gf.Vec3d(0,0,1)).GetInverse())
    for k,x in enumerate((-16,-10,-4,2,8)):
        rect=UsdLux.RectLight.Define(stage,f"/World/Studio/HighBay{k}")
        rect.CreateWidthAttr(2.0);rect.CreateHeightAttr(.32);rect.CreateColorAttr((.81,.89,1))
        rect.CreateIntensityAttr(12000.)
        UsdGeom.Xformable(rect).AddTranslateOp().Set((x,1.8,6.2))
    for k,x in enumerate((-10,-4,2.7,8.5)):
        rect=UsdLux.RectLight.Define(stage,f"/World/Studio/Strip{k}")
        rect.CreateWidthAttr(1.45);rect.CreateHeightAttr(2.5);rect.CreateColorAttr((1,.78,.56))
        rect.CreateIntensityAttr(1700.)
        eye=Gf.Vec3d(x,-2.76,3.3)
        UsdGeom.Xformable(rect).AddTransformOp().Set(Gf.Matrix4d().SetLookAt(
            eye,eye+Gf.Vec3d(.55,1,-.8),Gf.Vec3d(0,0,1)).GetInverse())
    for name,eye,target,size,power,tint in (
        ("DoorBounce",(4.15,-1.3,1.65),(2,0,.14),(1.65,1.4),12500.,(1,.94,.86)),
        ("SilverCard",(1.1,1.55,1.75),(2,0,.18),(1.45,.65),3400.,(.75,.87,1.0)),
        ("DockWindow",(6.75,5.42,1.95),(5.4,3.35,.16),(2.0,1.65),8700.,(.91,.96,1.0)),
        ("TurnFill",(7.05,.49,2.4),(5.0,.42,.12),(1.7,1.1),4800.,(.94,.91,.83)),
        ("LoadingDoors",(-15.6,.6,4.7),(-20.0,.8,2.1),(2.0,1.3),6200.,(.77,.86,1.0))):
        rect=UsdLux.RectLight.Define(stage,"/World/Studio/"+name)
        rect.CreateWidthAttr(size[0]);rect.CreateHeightAttr(size[1])
        rect.CreateIntensityAttr(power);rect.CreateColorAttr(tint)
        UsdGeom.Xformable(rect).AddTransformOp().Set(Gf.Matrix4d().SetLookAt(
            Gf.Vec3d(*eye),Gf.Vec3d(*target),Gf.Vec3d(0,0,1)).GetInverse())


def route_line(stage, profile):
    from pxr import UsdGeom
    from isaac_bridge.finish import bind,material
    folder=ROOT/"results/robot_motion"/(profile+"_adaptive")
    poses=json.loads(gzip.decompress((folder/"poses.json.gz").read_bytes()))
    coords=[(f["poses"][0][0],f["poses"][0][1],.004) for f in poses["frames"][::20]]
    fin=poses["frames"][-1]["poses"][0]
    coords.append((fin[0],fin[1],.004))
    curve=UsdGeom.BasisCurves.Define(stage,"/World/TwinOverlay/RecordedPath")
    curve.CreateTypeAttr("linear");curve.CreateCurveVertexCountsAttr([len(coords)]);curve.CreatePointsAttr(coords)
    curve.CreateWidthsAttr([.032]);curve.SetWidthsInterpolation("constant")
    bind(curve.GetPrim(),material(stage,"DigitalPath",(.026,.50,.49),.42,0,(.02,.27,.24)))


def camera(stage, key, base, seconds):
    from pxr import Gf,UsdGeom,Usd
    position=UsdGeom.XformCache(Usd.TimeCode.Default()).GetLocalToWorldTransform(base)
    if key=="overview":
        eye,target,up,focus=(9.6,-2.35,7.25),(2.35,1.50,.20),(0,0,1),25.
    else:
        a,b,focus=((1.55,-.76,.32),(0,0,.214),42.) if key=="aisle" else ((.79,-.42,.40),(.185,-.024,.236),57.)
        eye=position.Transform(Gf.Vec3d(*a));target=position.Transform(Gf.Vec3d(*b));up=(0,0,1)
    cam=UsdGeom.Camera.Define(stage,"/World/IndustrialCamera")
    ops=cam.GetOrderedXformOps()
    op=ops[0] if ops else cam.AddTransformOp(opSuffix="composition")
    transform=Gf.Matrix4d().SetLookAt(Gf.Vec3d(*eye),Gf.Vec3d(*target),Gf.Vec3d(*up)).GetInverse()
    op.Set(transform)
    # USD focal lengths and aperture use tenths of the stage's length unit.
    # One length unit is a metre here, so a 48 mm photographic lens is 0.48.
    cam.CreateFocalLengthAttr(focus/100);cam.CreateHorizontalApertureAttr(.36);cam.CreateVerticalApertureAttr(.2025)
    cam.CreateClippingRangeAttr((.018,120));cam.CreateFStopAttr(0.0)
    cam.CreateFocusDistanceAttr((Gf.Vec3d(*eye)-Gf.Vec3d(*target)).GetLength())
    return dict(eye_m=list(eye),target_m=list(target),up=list(up),focal_mm=focus,
                horizontal_aperture_mm=36.,vertical_aperture_mm=20.25,
                f_stop=cam.GetFStopAttr().Get(),focus_distance_m=cam.GetFocusDistanceAttr().Get())


def moving_run(app, rep, color, source, stage, receipt, encoder, out):
    import numpy as np
    fps=25
    end=round(100*receipt["duration_sim_s"])
    if end%4:raise ValueError("Expected a terminal recorded pose on the 25 fps grid")
    times=list(range(0,end+1,4))+[end]*15
    file=out/"Aisle-Run.mp4"
    with subprocess.Popen([str(encoder),"-loglevel","error","-f","rawvideo","-pix_fmt","rgb24",
                           "-s","1920x1080","-r",str(fps),"-i","pipe:0","-an","-c:v","libx264",
                           "-preset","medium","-crf","18","-pix_fmt","yuv420p","-movflags","+faststart",str(file)],
                          stdin=subprocess.PIPE) as ff:
        frames=[]
        previous=None
        with ff.stdin:
            for index,cs in enumerate(times):
                hold=cs==previous
                if not hold:
                    sec=cs/100
                    freeze(source,stage,"/World/Cameras/Inspection",sec)
                    lens=camera(stage,"aisle",stage.GetPrimAtPath("/World/Rover/base"),sec)
                    app.update()
                    rep.orchestrator.step(rt_subframes=3,delta_time=0.,wait_for_render=True)
                    rgb=np.ascontiguousarray(np.asarray(color.get_data())[:,:,:3])
                    if rgb.shape!=(1080,1920,3) or np.ptp(rgb)<50:raise ValueError("Invalid movie readback")
                    buffer=rgb.tobytes()
                    approved=native("low_centered",sec)
                ff.stdin.write(buffer)
                frames.append(dict(index=index,time_sim_s=cs/100,hold=hold,run_id=receipt["run_id"],key="aisle",
                                   eye_m=lens["eye_m"],target_m=lens["target_m"],command=approved))
                previous=cs
        if ff.wait():raise RuntimeError("Aisle FFmpeg encoding failed")
    probe=encoder.with_name("ffprobe"+encoder.suffix)
    media=json.loads(subprocess.check_output([str(probe),"-v","error","-of","json","-show_entries",
        "format=duration,size:stream=codec_name,width,height,nb_frames,r_frame_rate",str(file)]))
    video=media["streams"][0]
    if (video["codec_name"]!="h264" or int(video["nb_frames"])!=len(times) or (video["width"],video["height"])!=(1920,1080)
            or float(media["format"]["duration"])!=len(times)/fps):raise ValueError("Aisle movie format differs")
    subprocess.run([str(encoder),"-v","error","-i",str(file),"-f","null","-"],check=True)
    return dict(file=file.name,sha256=sha(file),duration_s=len(times)/fps,fps=fps,frame_count=len(times),
                frames=frames,run_id=receipt["run_id"],policy="adaptive",profile="low_centered",mode="RECORDED REPLAY",
                render_mode="RayTracedLighting",resolution=[1920,1080],source_duration_s=end/100,ffprobe=media,stage_sha256=receipt["stage_sha256"],
                pose_sha256=receipt["source_files"]["poses.json.gz"],native_receipt_sha256=receipt["native_receipt_sha256"])


def render(args):
    from isaacsim import SimulationApp
    app=SimulationApp({"headless":True,"width":1920,"height":1080,"multi_gpu":False,
                       "renderer":"RayTracedLighting","fast_shutdown":False})
    try:
        import carb, numpy as np, omni.usd, omni.timeline
        import omni.replicator.core as rep
        from pxr import Usd,UsdGeom
        from PIL import Image
        from isaac_bridge.finish import apply_finish
        from isaac_bridge.industrial_vehicle import apply_vehicle
        from isaac_bridge.industrial_racks import apply_environment
        args.out.mkdir(parents=True,exist_ok=True)
        if any(args.out.iterdir()):raise ValueError("Choose an empty render destination")
        texture=textures(args.cache)
        setting=carb.settings.get_settings()
        rep.orchestrator.set_capture_on_play(False)
        setting.set("/rtx/post/tonemap/op",4);setting.set("/rtx/post/tonemap/filmIso",200.)
        setting.set("/rtx/post/tonemap/whitepoint",6400.);setting.set("/rtx/post/motionblur/enabled",False)
        setting.set("/rtx/post/dof/enabled",False)
        setting.set("/rtx/pathtracing/totalSpp",args.samples);setting.set("/rtx/pathtracing/spp",4)
        setting.set("/rtx/pathtracing/maxBounces",5);setting.set("/rtx/pathtracing/optixDenoiser/enabled",True)
        report=dict(schema="loadwise-industrial-gallery/1",mode="RECORDED REPLAY",renderer="Isaac Sim 6.2.0",
                    gpu=properties(),render_mode=args.renderer,requested_samples=args.samples,
                    source_hashes_lf=hashes(),render_source_sha256_lf=hashes()["industrial_gallery.py"],
                    texture_sha256={f.name:sha(f) for f in sorted(texture.glob("*.png"))},shots=[])
        context=omni.usd.get_context()
        for key in args.shots:
            setting.set("/rtx/rendermode","RayTracedLighting")
            profile,seconds=SPEC[key]
            filename,receiptfile=STAGES[profile]
            path=args.stages/filename
            receipt=json.loads((args.receipts/receiptfile).read_bytes())
            if receipt["stage_sha256"]!=sha(path) or receipt["profile"]!=profile:raise ValueError("Stage digest/profile mismatch")
            source=Usd.Stage.Open(str(path.resolve()))
            if not context.open_stage(str(path.resolve())): raise RuntimeError(f"Cannot open {path}")
            for _ in range(8):app.update()
            stage=context.get_stage();stage.SetEditTarget(stage.GetSessionLayer())
            if stage.GetPrimAtPath("/World").GetAttribute("loadwise:runId").Get()!=receipt["run_id"]:raise ValueError("Wrong trial")
            timeline=omni.timeline.get_timeline_interface();timeline.pause();timeline.commit()
            freeze(source,stage,"/World/Cameras/Inspection",seconds)
            finish_surfaces(stage);apply_finish(stage);apply_vehicle(stage,profile)
            apply_environment(stage);floor_and_marks(stage,texture,profile);lighting(stage)
            if key=="overview":
                for hide in ("Roof","Envelope"):
                    prim=stage.GetPrimAtPath("/World/IndustrialHall/"+hide)
                    if prim:UsdGeom.Imageable(prim).MakeInvisible()
                route_line(stage,profile)
            lens=camera(stage,key,stage.GetPrimAtPath("/World/Rover/base"),seconds)
            product=rep.create.render_product("/World/IndustrialCamera",(1920,1080))
            color=rep.AnnotatorRegistry.get_annotator("rgb")
            color.attach([product])
            try:
                for _ in range(120):app.update()
                setting.set("/rtx/rendermode",args.renderer)
                app.update()
                for _ in range(4):rep.orchestrator.step(rt_subframes=max(8,args.samples//4),delta_time=0,wait_for_render=True)
                rgb=np.ascontiguousarray(np.asarray(color.get_data())[:,:,:3])
                if rgb.shape!=(1080,1920,3) or not 16<float(rgb.mean())<225 or timeline.is_playing():
                    raise ValueError("Exposure, timeline or readback dimensions differ")
                image=args.out/(key+".jpg")
                Image.fromarray(rgb).save(image,quality=95,subsampling=0)
                from sim.parameters import SPEC as vehicle_spec
                cache=UsdGeom.XformCache(Usd.TimeCode.Default())
                wheel_gaps={tag:cache.GetLocalToWorldTransform(stage.GetPrimAtPath("/World/Rover/wheel_"+tag)).ExtractTranslation()[2]
                           -vehicle_spec["wheel_radius_m"] for tag in ("fl","fr","rl","rr")}
                report["shots"].append(dict(key=key,file=image.name,sha256=sha(image),policy="adaptive",profile=profile,
                    run_id=receipt["run_id"],time_sim_s=seconds,stage_sha256=receipt["stage_sha256"],
                    pose_sha256=receipt["source_files"]["poses.json.gz"],native_receipt_sha256=receipt["native_receipt_sha256"],
                    resolution=[1920,1080],camera=lens,overlay="recorded world-space base trajectory" if key=="overview" else "none",
                    command=native(profile,seconds),mean_rgb=float(rgb.mean()),recorded_wheel_gap_m=wheel_gaps,
                    render_mode_setting=setting.get("/rtx/rendermode")))
                print(f"{key} {receipt['run_id']} {seconds:.2f} s, RGB mean {rgb.mean():.1f}",flush=True)
                if key=="aisle" and args.ffmpeg:
                    setting.set("/rtx/rendermode","RayTracedLighting")
                    for _ in range(12):app.update()
                    report["movie"]=moving_run(app,rep,color,source,stage,receipt,args.ffmpeg,args.out)
                    print(f"Aisle movie: {report['movie']['frame_count']} frames",flush=True)
            finally:
                color.detach([product]);product.destroy()
        (args.out/"gallery.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n",encoding="utf8")
    except Exception:
        import traceback
        traceback.print_exc()
        raise
    finally:
        app.close()


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",required=True,type=Path)
    parser.add_argument("--cache",type=Path,default=ROOT/"build/industrial-textures")
    parser.add_argument("--stages",type=Path,default=ROOT/"build/isaac-scenes")
    parser.add_argument("--receipts",type=Path,default=ROOT/"results/replay-cameras")
    parser.add_argument("--renderer",choices=("RayTracedLighting","PathTracing"),default="RayTracedLighting")
    parser.add_argument("--samples",type=int,default=48)
    parser.add_argument("--ffmpeg",type=Path,help="Also encode the short filmed adaptive run")
    parser.add_argument("--shots",nargs="+",choices=tuple(SPEC),default=list(SPEC))
    render(parser.parse_args())
