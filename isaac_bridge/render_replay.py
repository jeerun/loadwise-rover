"""Render verified Gazebo poses in Isaac Sim using the original recorded world transforms."""
import argparse
import hashlib
import json
import math
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from isaac_bridge.resources import ResourceSamples

SHOTS = {"dock": (("Follow", 1.80), ("Turn", 2.64), ("Stop", 6.56)),
         "roll": (("Turn", 2.64), ("Inspection", 2.64))}
WARM, SAMPLES = 12, 32


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def properties():
    smi = shutil.which("nvidia-smi")
    if smi is None:
        return None
    return subprocess.check_output([smi, "--id=0", "--query-gpu=name,driver_version,memory.total",
                                    "--format=csv,noheader,nounits"], text=True).strip()


def freeze(source, active, camera_path, seconds):
    """Bind a single authored pose into the in-memory session layer for an offline still."""
    from pxr import Usd, UsdGeom, UsdPhysics
    code = seconds * source.GetTimeCodesPerSecond()
    if code < source.GetStartTimeCode() or code > source.GetEndTimeCode()+1e-6:
        raise ValueError(f"Requested time {seconds} exceeds recorded trajectory")
    cache = UsdGeom.XformCache(Usd.TimeCode(code))
    observed = {}
    for prim in source.Traverse():
        if prim.IsA(UsdPhysics.Scene):
            raise ValueError("Replay contains an active physics scene")
        if prim.HasAPI(UsdPhysics.RigidBodyAPI) and UsdPhysics.RigidBodyAPI(prim).GetRigidBodyEnabledAttr().Get():
            raise ValueError(f"Replay contains an enabled physical body {prim.GetPath()}")
        node = UsdGeom.Xformable(prim)
        if not node:
            continue
        operations = node.GetOrderedXformOps()
        for op in operations:
            attr = op.GetAttr()
            if attr.GetNumTimeSamples():
                if not any(abs(code-k)<1e-6 for k in attr.GetTimeSamples()):
                    raise ValueError(f"Unrecorded sample time for {attr.GetPath()}")
                active.GetAttributeAtPath(attr.GetPath()).Set(attr.Get(Usd.TimeCode(code)))
        if any(op.GetAttr().GetNumTimeSamples() for op in operations) or str(prim.GetPath()) == camera_path:
            observed[str(prim.GetPath())] = cache.GetLocalToWorldTransform(prim)
    if camera_path not in observed:
        raise ValueError("Missing authored camera")
    actual = UsdGeom.XformCache(Usd.TimeCode.Default())
    for path, matrix in observed.items():
        rendered = actual.GetLocalToWorldTransform(active.GetPrimAtPath(path))
        if any(abs(matrix[i][j]-rendered[i][j])>1e-6 for i in range(4) for j in range(4)):
            raise ValueError(f"Frozen camera or link differs from source at {path}")
    return code, [[float(v) for v in row] for row in observed[camera_path]]


def timing(values, np):
    return dict(samples=len(values),wall_ms=values,p50_ms=float(np.percentile(values,50)),
                p95_ms=float(np.percentile(values,95)),p99_ms=float(np.percentile(values,99)),
                completed_captures_per_wall_s=1000/float(np.mean(values)))


def finish_surfaces(stage):
    """Original optical materials and visual wheel meshes in the unsaved session only."""
    from pxr import Gf, Sdf, UsdGeom, UsdShade
    from isaac_bridge.stage import box
    colors={
        "Floor":((.19,.205,.20),.91,0), "Paint":((.075,.13,.135),.42,.32),
        "Gold":((.65,.31,.053),.64,.04), "Rubber":((.018,.023,.024),.82,.0),
        "Alloy":((.37,.41,.40),.34,.69), "DarkSteel":((.095,.12,.125),.44,.58),
        "Honey":((.56,.30,.085),.72,.0), "Mark":((.45,.54,.52),.56,.1),
        "Screw":((.52,.54,.53),.41,.7),"Seam":((.12,.13,.13),.90,0)
    }
    materials={}
    for name,(color,rough,metal) in colors.items():
        mat=UsdShade.Material.Define(stage,"/World/ReplayedLooks/"+name)
        shader=UsdShade.Shader.Define(stage,str(mat.GetPath())+"/Surface")
        shader.CreateIdAttr("UsdPreviewSurface")
        for field,dtype,value in (("diffuseColor",Sdf.ValueTypeNames.Color3f,Gf.Vec3f(*color)),
                                  ("roughness",Sdf.ValueTypeNames.Float,rough),
                                  ("metallic",Sdf.ValueTypeNames.Float,metal)):
            shader.CreateInput(field,dtype).Set(value)
        mat.CreateSurfaceOutput().ConnectToSource(shader.ConnectableAPI(),"surface")
        materials[name]=mat
    def bind(prim,name):
        UsdShade.MaterialBindingAPI.Apply(prim).Bind(materials[name])
    ground=stage.GetPrimAtPath("/World/ground")
    bind(ground,"Floor")
    for prim in list(stage.Traverse()):
        name=prim.GetName()
        parent=str(prim.GetParent().GetPath())
        if parent=="/World/Rover/base":
            bind(prim,"Gold" if name=="cargo" or name.startswith("Rail") else
                 "DarkSteel" if name.startswith("Upright") else "Rubber" if name.startswith("CrateBand")
                 else "Paint" if name=="deck" else "DarkSteel")
        if name.startswith("Carton"): bind(prim,"Honey")
        if name.startswith("Post"): bind(prim,"DarkSteel")
    def detail(path,center,dimensions,finish):
        obj=box(stage,path,center,dimensions,colors[finish][0])
        bind(obj.GetPrim(),finish)
    # Flush service panels, lift points and molded cargo ribs follow the measured base transform.
    b="/World/Rover/base"
    for i,x in enumerate((-.245,-.175,-.105)):
        detail(b+f"/Vent{i}",(x,-.201,.173),(.037,.002,.006),"Rubber")
    for i,x in enumerate((-.176,.176)):
        detail(b+f"/RackLip{i}",(x,-.13,.918),(.018,.253,.019),"DarkSteel")
    for i,x in enumerate((-.136,-.045,.045,.136)):
        detail(b+f"/CargoRib{i}",(x,-.257,.961),(.008,.006,.119),"Honey")
    # Softened cylinder shoulders and finely sampled circumference follow each real wheel link.
    for tag in ("fl","fr","rl","rr"):
        wheel=f"/World/Rover/wheel_{tag}"
        for source_name,finish in (("Tread","Rubber"),("Hub","Alloy")):
            old=UsdGeom.Cylinder(stage.GetPrimAtPath(wheel+"/"+source_name))
            r=old.GetRadiusAttr().Get()
            half=old.GetHeightAttr().Get()/2
            old.CreateVisibilityAttr(UsdGeom.Tokens.invisible)
            mesh=UsdGeom.Mesh.Define(stage,wheel+"/Render"+source_name)
            pts=[]
            faces=[]
            n=64
            for y,radius in ((-half,.93*r),(-half+.002,r),(half-.002,r),(half,.93*r)):
                pts.extend([(radius*math.cos(a*2*math.pi/n), y, radius*math.sin(a*2*math.pi/n)) for a in range(n)])
            for ring in range(3):
                for i in range(n):
                    j=(i+1)%n
                    faces.append([ring*n+i,(ring+1)*n+i,(ring+1)*n+j,ring*n+j])
            faces.extend([list(range(n)),list(reversed(range(3*n,4*n)))])
            mesh.CreatePointsAttr(pts)
            mesh.CreateFaceVertexCountsAttr([len(f) for f in faces])
            mesh.CreateFaceVertexIndicesAttr([k for f in faces for k in f])
            mesh.CreateSubdivisionSchemeAttr("none")
            bind(mesh.GetPrim(),finish)
        for i in range(4):
            a=i*math.pi/2
            bolt=UsdGeom.Cylinder.Define(stage,wheel+f"/Lug{i}")
            bolt.CreateRadiusAttr(.0038)
            bolt.CreateHeightAttr(.004)
            bolt.CreateAxisAttr("Y")
            bolt.AddTranslateOp().Set(Gf.Vec3d(.018*math.cos(a),(.026 if tag[1]=="l" else -.026),.018*math.sin(a)))
            bind(bolt.GetPrim(),"Screw")
    for i,coord in enumerate(range(-6,11,3)):
        for axis in (0,1):
            center=(coord,1,.00012) if axis==0 else (2,coord,.00012)
            dims=(.006,16,.00015) if axis==0 else (20,.006,.00015)
            detail(f"/World/LoadingBay/Joint{axis}_{i}",center,dims,"Seam")
    for camera in ("Overview","Turn","Stop","Follow","Inspection"):
        optic=UsdGeom.Camera(stage.GetPrimAtPath("/World/Cameras/"+camera))
        optic.CreateHorizontalApertureAttr(36.0)
        optic.CreateVerticalApertureAttr(20.25)
        # The fixed Turn sensor window covers the union of both observed vehicle poses.
        # Inspection places the rotated rack above the evidence caption at terminal time.
        optic.CreateHorizontalApertureOffsetAttr({"Turn":4.9,"Inspection":2.8}.get(camera,0.0))
        optic.CreateVerticalApertureOffsetAttr(-5.0 if camera=="Inspection" else 0.0)


def annotate(rgb, record, path):
    from PIL import Image, ImageDraw, ImageFont
    image = Image.fromarray(rgb).convert("RGBA")
    overlay = Image.new("RGBA", image.size)
    draw = ImageDraw.Draw(overlay)
    scale = rgb.shape[1] / 1920
    def font(size, bold=False):
        for name in (("segoeuib.ttf","DejaVuSans-Bold.ttf") if bold else ("segoeui.ttf","DejaVuSans.ttf")):
            try:
                return ImageFont.truetype(name,round(size*scale))
            except OSError:
                continue
        return ImageFont.load_default(size=round(size*scale))
    w,h = image.size
    bar = round(83*scale)
    draw.rectangle((0,h-bar,w,h),fill=(12,26,29,235))
    draw.text((round(33*scale),h-bar+round(10*scale)),"RECORDED REPLAY",font=font(19,True),fill="#8ee3c5")
    draw.text((round(33*scale),h-bar+round(34*scale)),
              f"Raised offset  /  {record['policy'].capitalize()}  /  {record['camera']}",font=font(27,True),fill="white")
    draw.text((w-round(32*scale),h-bar+round(8*scale)),f"{record['time_sim_s']:.2f} s   Gazebo time",
              font=font(25,True),fill="white",anchor="ra")
    draw.text((w-round(32*scale),h-bar+round(42*scale)),record["run_id"],
              font=font(20),fill="#c4d4cf",anchor="ra")
    Image.alpha_composite(image,overlay).convert("RGB").save(path,quality=94,subsampling=0)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stages",type=Path,required=True,help="Contains dock-film.usdc and roll-film.usdc")
    parser.add_argument("--receipts",type=Path,default=ROOT/"results/replay-cameras")
    parser.add_argument("--out",type=Path,required=True,help="New render output directory")
    args=parser.parse_args()
    args.out.mkdir(parents=True,exist_ok=True)
    if any(args.out.iterdir()):
        parser.error("Use an empty output directory")
    stages={}
    for key in SHOTS:
        path=args.stages/f"{key}-film.usdc"
        receipt=json.loads((args.receipts/f"{key}.json").read_bytes())
        if (receipt["stage_sha256"]!=sha(path) or receipt["mode"]!="RECORDED REPLAY"
                or receipt["link_count"]!=9 or receipt["profile"]!="raised_offset"):
            raise ValueError(f"Unauthenticated stage {key}")
        stages[key]=(path,receipt)
    report=dict(mode="RECORDED REPLAY",resolution=[1920,1080],render_mode="RayTracedLighting",
                source_physics="Gazebo Sim 8 DART; no physics integration during replay rendering",
                gpu_name_driver_total_MiB=properties(),renderer_script_sha256_lf=hashlib.sha256(
                    Path(__file__).read_bytes().replace(b"\r\n",b"\n")).hexdigest(),shots=[])
    usage=ResourceSamples()
    from isaacsim import SimulationApp
    app=SimulationApp({"headless":True,"width":1920,"height":1080,"renderer":"RayTracedLighting",
                       "multi_gpu":False})
    try:
        import carb
        import numpy as np
        import omni.replicator.core as rep
        import omni.timeline
        import omni.usd
        from pxr import Usd
        context=omni.usd.get_context()
        rep.orchestrator.set_capture_on_play(False)
        settings=carb.settings.get_settings()
        settings.set("/rtx/post/tonemap/op",4)
        settings.set("/rtx/post/tonemap/filmIso",200.0)
        settings.set("/rtx/post/tonemap/whitepoint",6500.0)
        settings.set("/rtx/post/tonemap/enabled",True)
        report["tone_mapping"]=dict(operator="ACES",film_iso=200.0,whitepoint_K=6500)
        for key, shots in SHOTS.items():
            path,receipt=stages[key]
            source=Usd.Stage.Open(str(path.resolve()))
            if not context.open_stage(str(path.resolve())):
                raise RuntimeError(f"Isaac did not open {path.name}")
            for _ in range(8): app.update()
            active=context.get_stage()
            world=active.GetPrimAtPath("/World")
            if world.GetAttribute("loadwise:runId").Get()!=receipt["run_id"]:
                raise ValueError("Stage identity differs")
            active.SetEditTarget(active.GetSessionLayer())
            finish_surfaces(active)
            report["session_visuals"] = "36 x 20.25 USD film gate, Turn offset (4.9, 0), Inspection (2.8, -5); authored focal lengths and world transforms, original optical materials, beveled visual wheel meshes, trim and floor joints"
            timeline=omni.timeline.get_timeline_interface()
            timeline.pause()
            timeline.commit()
            for camera,seconds in shots:
                camera_path="/World/Cameras/"+camera
                code,matrix=freeze(source,active,camera_path,seconds)
                product=rep.create.render_product(camera_path,(1920,1080))
                color=rep.AnnotatorRegistry.get_annotator("rgb")
                color.attach([product])
                try:
                    for _ in range(200): app.update()
                    warm,durations=[],[]
                    for values,count in ((warm,WARM),(durations,SAMPLES)):
                        for _ in range(count):
                            start=time.perf_counter()
                            rep.orchestrator.step(rt_subframes=1,delta_time=0.,wait_for_render=True)
                            values.append((time.perf_counter()-start)*1000)
                    if timeline.is_playing():
                        raise RuntimeError("Render timeline advanced")
                    pixels=np.asarray(color.get_data())
                    if pixels.shape[:2]!=(1080,1920) or pixels.ndim!=3 or pixels.shape[2]<3:
                        raise RuntimeError(f"Unexpected RGB shape {pixels.shape}")
                    rgb=np.ascontiguousarray(pixels[:,:,:3])
                    mean=float(rgb.mean())
                    if not 10<mean<220 or int(rgb.max())-int(rgb.min())<50:
                        raise RuntimeError(f"Check exposure; scene mean {mean} range {rgb.min()}..{rgb.max()}")
                    record=dict(camera=camera,camera_world_matrix=matrix,source_timecode=code,time_sim_s=seconds,
                                run_id=receipt["run_id"],policy=receipt["policy"],stage_sha256=receipt["stage_sha256"],
                                native_receipt_sha256=receipt["native_receipt_sha256"],pose_sha256=receipt["source_files"]["poses.json.gz"],
                                warmup_app_updates=200,synchronous_warmup=timing(warm,np),frame_timing=timing(durations,np),
                                mean_rgb_before_caption=mean,raw_rgb_sha256=hashlib.sha256(rgb.tobytes()).hexdigest())
                    image=args.out/f"{key}-{camera.lower()}.jpg"
                    annotate(rgb,record,image)
                    record.update(file=image.name,sha256=sha(image))
                    report["shots"].append(record)
                    print(f"{key} {camera}: {seconds:.2f} sim s, RGB mean {mean:.1f}, p95={record['frame_timing']['p95_ms']:.2f} ms",flush=True)
                finally:
                    color.detach([product])
                    product.destroy()
            if sha(path)!=receipt["stage_sha256"]:
                raise ValueError("Source stage changed while rendering")
        first,second=[s for s in report["shots"] if s["camera"]=="Turn"]
        if first["camera_world_matrix"]!=second["camera_world_matrix"] or first["time_sim_s"]!=second["time_sim_s"]:
            raise ValueError("Comparison cameras differ")
        report["resources"]=usage.finish()
        (args.out/"render.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n",encoding="utf8")
    finally:
        usage.finish()
        app.close()


if __name__=="__main__":
    main()
