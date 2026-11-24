"""Photograph evaluated, source-checked studio frames on one headless Isaac RTX process."""
import argparse
import base64
from collections import defaultdict
import gzip
import hashlib
import json
import math
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from operator_ui.export_sim_library import CASES
from operator_ui.target_records import route_proof


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def presentation_hash(data):
    """Fingerprint the visual contents even if Three.js assigns different runtime object IDs."""
    def digest(obj):
        return hashlib.sha256(json.dumps(obj,sort_keys=True,separators=(",",":"),
                                         allow_nan=False).encode()).hexdigest()
    geometries={k:digest(g) for k,g in data["geometry"].items()}
    texture_hashes={k:hashlib.sha256(base64.b64decode(v.split(",",1)[1],validate=True)).hexdigest()
                    for k,v in data.get("inlineTextures",{}).items()}
    materials={k:digest({**m,"map":texture_hashes.get(m["map"],m["map"])}) for k,m in data["materials"].items()}
    omitted={"geometry","materials","inlineTextures","instances","source_page_sha256"}
    metadata={k:v for k,v in data.items() if k not in omitted}
    metadata["instances"]=[{**inst,"geometry":geometries[inst["geometry"]],"material":materials[inst["material"]]}
                           for inst in data["instances"]]
    return digest(metadata)


def verify(path):
    data = json.loads(path.read_bytes())
    i = int(path.stem)
    family, title, directory, anchor, _ = CASES[i]
    if (data["schema"], data["caseIndex"], data["family"], data["title"], data["directory"], data["anchor"]) != (
            "loadwise-studio-frame/1", i, family, title, directory, anchor):
        raise ValueError(f"Wrong source record in {path.name}")
    folder = ROOT / "results" / directory
    for name, digest in data["inputs"].items():
        if name not in ("poses.json.gz", "frames.ndjson.gz", "world.sdf", "geometry.json") or sha(folder/name) != digest:
            raise ValueError("Changed source asset: " + name)
    if "poses.json.gz" in data["inputs"]:
        rec = json.loads(gzip.decompress((folder/"poses.json.gz").read_bytes()))
        frames = rec["frames"]
        links = rec.get("link_order", rec.get("links"))
        run = rec.get("run_id", directory)
    else:
        frames = list(map(json.loads,gzip.decompress((folder/"frames.ndjson.gz").read_bytes()).splitlines()))
        links, run = frames[0]["links"], frames[0]["session_id"]
    raw = min(frames,key=lambda f:abs(f["time_s"]-data["time"]))
    pose = raw["poses"][links.index(anchor)]
    if (run != data["run"] or abs(raw["time_s"]-data["time"]) > 2e-5
            or math.dist(pose[:3], data["anchor_position_m"]) > 2e-5):
        raise ValueError(f"Unobserved anchor pose or simulation time: {directory}")
    native = None
    if (folder/"mission.json").is_file():
        native = route_proof(ROOT/"results",folder,json.loads((folder/"mission.json").read_bytes()))
    return data, dict(anchor=anchor, anchor_pose_m_xyzw=pose, time_sim_s=raw["time_s"],
                      native_route_proof_sha256=native["receipt_sha256"] if native else None)


def inline_textures(data, cache):
    cache.mkdir(parents=True,exist_ok=True)
    result={}
    for name,url in data.get("inlineTextures",{}).items():
        if not name.startswith("local-") or not name[6:].isdigit() or not url.startswith("data:image/png;base64,"):
            raise ValueError("Unsupported inline studio texture")
        img=base64.b64decode(url.split(",",1)[1],validate=True)
        if not img.startswith(b"\x89PNG\r\n\x1a\n") or len(img)>16_000_000:
            raise ValueError("Invalid studio PNG texture")
        digest=hashlib.sha256(img).hexdigest()
        path=cache/(digest+".png")
        if not path.exists():
            path.write_bytes(img)
        elif sha(path)!=digest:
            raise ValueError("Changed inline texture cache")
        result[name]=path.resolve()
    return result


def create_material(stage, key, props, texture, local):
    from isaac_bridge.finish import material
    from isaac_bridge.industrial_gallery import textured
    from pxr import Sdf, UsdShade
    name = "Studio_" + key
    pattern = props["map"]
    if pattern:
        if pattern not in local and pattern not in ("epoxy-srgb", "plate", "consignment"):
            raise ValueError("Unsupported original texture: " + pattern)
        files = {"diffuseColor": local.get(pattern,texture/(pattern+".png"))}
        if pattern == "epoxy-srgb":
            files.update(roughness=texture/"epoxy-roughness.png",normal=texture/"epoxy-normal.png")
        mat = textured(stage,name,files,props["roughness"])
        shader = UsdShade.Shader(stage.GetPrimAtPath(mat.GetPath().AppendChild("Surface")))
        shader.CreateInput("metallic",Sdf.ValueTypeNames.Float).Set(props["metalness"])
        return mat
    return material(stage,name,tuple(props["color"]),props["roughness"],props["metalness"],tuple(props["emissive"]))


def make_meshes(stage, source, texture):
    import numpy as np
    from pxr import UsdGeom, Sdf, Vt
    from isaac_bridge.finish import bind
    geometry = {}
    local = inline_textures(source,texture/"studio-local")
    for name,g in source["geometry"].items():
        p = np.asarray(g["position"],dtype="float32").reshape(-1,3)
        idx = np.arange(len(p),dtype="int32") if g["index"] is None else np.asarray(g["index"],dtype="int32")
        tri = idx.reshape(-1,3)
        if not len(tri) or idx.min()<0 or idx.max()>=len(p) or not np.isfinite(p).all():
            raise ValueError("Invalid evaluated triangle mesh: " + name)
        if g["normal"] is None:
            n = np.zeros_like(p)
            face = np.cross(p[tri[:,1]]-p[tri[:,0]],p[tri[:,2]]-p[tri[:,0]])
            for side in range(3):
                np.add.at(n,tri[:,side],face)
        else:
            n = np.asarray(g["normal"],dtype="float32").reshape(p.shape)
        uv = np.asarray(g["uv"],dtype="float32").reshape(-1,2) if g["uv"] is not None else np.zeros((len(p),2),dtype="float32")
        if len(uv)!=len(p) or not np.isfinite(n).all() or not np.isfinite(uv).all():
            raise ValueError("Invalid normal or UV array: " + name)
        geometry[name] = (p,n,uv,tri)
    batches = defaultdict(list)
    for inst in source["instances"]:
        batches[inst["material"]].append(inst)
    triangles = 0
    for key, instances in batches.items():
        positions,normals,uvs,faces=[],[],[],[]
        offset=0
        for inst in instances:
            p,n,uv,tri=geometry[inst["geometry"]]
            matrix=np.asarray(inst["matrix"],dtype="float64").reshape(4,4)
            if not np.isfinite(matrix).all() or not np.allclose(matrix[:,3],(0,0,0,1),atol=1e-7):
                raise ValueError("Invalid world matrix")
            linear=matrix[:3,:3]
            determinant=np.linalg.det(linear)
            if abs(determinant)<1e-19:
                raise ValueError("Degenerate world transform")
            # Three column-major serializes the row-vector equivalent in this NumPy reshape.
            positions.append(p@linear+matrix[3,:3])
            norm=n@np.linalg.inv(linear).T
            normals.append(norm/np.maximum(np.linalg.norm(norm,axis=1,keepdims=True),1e-20))
            faces.append((tri[:,::-1] if determinant<0 else tri)+offset)
            uvs.append(uv)
            offset+=len(p)
        pts=np.ascontiguousarray(np.concatenate(positions),dtype="float32")
        idx=np.ascontiguousarray(np.concatenate(faces).reshape(-1),dtype="int32")
        mesh=UsdGeom.Mesh.Define(stage,"/World/Frame/"+key)
        mesh.CreatePointsAttr(Vt.Vec3fArray.FromNumpy(pts))
        mesh.CreateNormalsAttr(Vt.Vec3fArray.FromNumpy(np.ascontiguousarray(np.concatenate(normals),dtype="float32")))
        mesh.SetNormalsInterpolation("vertex")
        mesh.CreateFaceVertexCountsAttr(Vt.IntArray.FromNumpy(np.full(len(idx)//3,3,dtype="int32")))
        mesh.CreateFaceVertexIndicesAttr(Vt.IntArray.FromNumpy(idx))
        mesh.CreateSubdivisionSchemeAttr("none")
        mesh.CreateDoubleSidedAttr(True)
        primvar=UsdGeom.PrimvarsAPI(mesh.GetPrim()).CreatePrimvar("st",Sdf.ValueTypeNames.TexCoord2fArray,"vertex")
        primvar.Set(Vt.Vec2fArray.FromNumpy(np.ascontiguousarray(np.concatenate(uvs),dtype="float32")))
        bind(mesh.GetPrim(),create_material(stage,key,source["materials"][key],texture,local))
        triangles+=len(idx)//3
    return triangles


def stage_frame(stage, data, texture):
    from pxr import Gf, UsdGeom, UsdLux
    from isaac_bridge.industrial_gallery import lighting, quad
    from isaac_bridge.industrial_racks import apply_environment
    from isaac_bridge.finish import material
    world=UsdGeom.Xform.Define(stage,"/World")
    stage.SetDefaultPrim(world.GetPrim())
    UsdGeom.SetStageUpAxis(stage,UsdGeom.Tokens.z)
    UsdGeom.SetStageMetersPerUnit(stage,1.)
    apply_environment(stage)
    UsdLux.DomeLight.Define(stage,"/World/Fill")
    UsdLux.DistantLight.Define(stage,"/World/Key")
    lighting(stage)
    triangles=make_meshes(stage,data,texture)
    basez=data["floorZ"]
    quad(stage,"/World/Apron",[(-80,-80,basez),(80,-80,basez),(80,80,basez),(-80,80,basez)],
         material(stage,"StudioApron",(.21,.23,.23),.75))
    eye=Gf.Vec3d(*data["eye"])
    target=Gf.Vec3d(*data["target"])
    cam=UsdGeom.Camera.Define(stage,"/World/Capture")
    cam.AddTransformOp().Set(Gf.Matrix4d().SetLookAt(eye,target,Gf.Vec3d(0,0,1)).GetInverse())
    # USD aperture/focal length use tenths of a stage unit. Preserve the actual studio vertical field of view.
    cam.CreateHorizontalApertureAttr(.36)
    cam.CreateVerticalApertureAttr(.2025)
    cam.CreateFocalLengthAttr(.10125/math.tan(math.radians(data["verticalFov"])/2))
    cam.CreateClippingRangeAttr((.0015,150))
    cam.CreateFStopAttr(0)
    if data["caseIndex"] >= 21 or data["anchor"]=="deck":
        # A camera-side, soft inspection light illuminates the undertray inside the narrow test fixture.
        # For an actual-size Scout the source should be closer than a full-size factory luminaire.
        anchor=Gf.Vec3d(*data["anchor_position_m"])
        ray=(eye-anchor).GetNormalized()
        reach=(eye-anchor).GetLength()
        place=anchor+ray*reach*.85+Gf.Vec3d(0,0,.31*reach)
        bounce=UsdLux.RectLight.Define(stage,"/World/InspectionSoftbox")
        bounce.AddTransformOp().Set(Gf.Matrix4d().SetLookAt(place,anchor,Gf.Vec3d(0,0,1)).GetInverse())
        bounce.CreateWidthAttr(.85*reach)
        bounce.CreateHeightAttr(.58*reach)
        bounce.CreateIntensityAttr(5200 if data["caseIndex"]>=21 else 3100)
        bounce.CreateColorAttr((.94,.97,1.0))
        side=Gf.Cross(ray,Gf.Vec3d(0,0,1)).GetNormalized()
        rim_place=anchor+side*reach*.78-ray*reach*.18+Gf.Vec3d(0,0,.44*reach)
        rim=UsdLux.RectLight.Define(stage,"/World/InspectionRim")
        rim.AddTransformOp().Set(Gf.Matrix4d().SetLookAt(rim_place,anchor,Gf.Vec3d(0,0,1)).GetInverse())
        rim.CreateWidthAttr(.20*reach)
        rim.CreateHeightAttr(.84*reach)
        rim.CreateIntensityAttr(3900)
        rim.CreateColorAttr((1.0,.88,.72))
    return triangles


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--frames",type=Path,default=ROOT/"build/studio-frames")
    parser.add_argument("--out",required=True,type=Path)
    parser.add_argument("--cases",type=int,nargs="+",default=list(range(len(CASES))))
    parser.add_argument("--samples",type=int,default=64)
    parser.add_argument("--resume",action="store_true",help="Append unused case indices after checking the existing atlas.")
    parser.add_argument("--textures",type=Path,default=ROOT/"build/industrial-textures")
    args=parser.parse_args()
    if args.samples<16 or args.samples>512 or len(set(args.cases))!=len(args.cases) or not all(0<=i<len(CASES) for i in args.cases):
        parser.error("Select unique valid case indices and 16–512 path samples.")
    args.out.mkdir(parents=True,exist_ok=True)
    prior_path=args.out/"atlas.json"
    if any((args.out/f"{i:02}.jpg").exists() for i in args.cases) or prior_path.exists()!=args.resume:
        parser.error("Choose an unused atlas destination.")
    index=json.loads((args.frames/"index.json").read_bytes())
    if index["schema"]!="loadwise-atlas-sources/1" or len(index["frames"])!=len(CASES):
        raise ValueError("Incomplete studio source index")
    from isaacsim import SimulationApp
    app=SimulationApp({"headless":True,"width":1920,"height":1080,"multi_gpu":False,"renderer":"RayTracedLighting"})
    try:
        import carb
        import omni.replicator.core as rep
        import omni.timeline
        import omni.usd
        import numpy as np
        from PIL import Image
        from isaac_bridge.industrial_gallery import textures
        from isaac_bridge.render_replay import properties
        texture=textures(args.textures)
        settings=carb.settings.get_settings()
        rep.orchestrator.set_capture_on_play(False)
        for name,value in (("/rtx/post/tonemap/op",4),("/rtx/post/tonemap/filmIso",200.),
                           ("/rtx/post/tonemap/whitepoint",6400.),("/rtx/post/motionblur/enabled",False),
                           ("/rtx/post/dof/enabled",False),("/rtx/pathtracing/totalSpp",args.samples),
                           ("/rtx/pathtracing/spp",4),("/rtx/pathtracing/maxBounces",5),("/rtx/pathtracing/optixDenoiser/enabled",True)):
            settings.set(name,value)
        report=dict(schema="loadwise-vehicle-atlas/1",mode="RECORDED REPLAY",renderer="Isaac Sim 6.2.0",
                    render_mode="PathTracing",samples=args.samples,resolution=[1920,1080],gpu=properties(),
                    source_page_sha256=index["source_page_sha256"],exporter_sha256_lf=hashlib.sha256(
                    (ROOT/"operator_ui/capture_studio_sources.mjs").read_bytes().replace(b"\r\n",b"\n")).hexdigest(),
                    renderer_sources_sha256_lf={name:hashlib.sha256((ROOT/"isaac_bridge"/name).read_bytes().replace(b"\r\n",b"\n")).hexdigest()
                    for name in ("studio_atlas.py","industrial_gallery.py","industrial_racks.py","finish.py")},shots=[])
        if args.resume:
            prior=json.loads(prior_path.read_bytes())
            for field in ("schema","mode","renderer","render_mode","samples","resolution","exporter_sha256_lf","renderer_sources_sha256_lf"):
                if prior[field]!=report[field]:
                    raise ValueError("Incompatible prior atlas: "+field)
            for shot in prior["shots"]:
                if shot["file"]!=f"{shot['index']:02}.jpg" or sha(args.out/shot["file"])!=shot["sha256"]:
                    raise ValueError("Changed prior image")
            report["shots"]=prior["shots"]
        context=omni.usd.get_context()
        for i in args.cases:
            then=time.monotonic()
            path=args.frames/f"{i:02}.json"
            if path.name!=index["frames"][i]["file"] or sha(path)!=index["frames"][i]["sha256"]:
                raise ValueError("Changed evaluated studio source: "+path.name)
            data,physical=verify(path)
            settings.set("/rtx/rendermode","RayTracedLighting")
            context.new_stage()
            stage=context.get_stage()
            timeline=omni.timeline.get_timeline_interface()
            timeline.pause();timeline.commit()
            triangles=stage_frame(stage,data,texture)
            product=rep.create.render_product("/World/Capture",(1920,1080))
            color=rep.AnnotatorRegistry.get_annotator("rgb")
            color.attach([product])
            try:
                for _ in range(35):
                    app.update()
                settings.set("/rtx/rendermode","PathTracing")
                app.update()
                for _ in range(3):
                    rep.orchestrator.step(rt_subframes=max(8,args.samples//4),delta_time=0,wait_for_render=True)
                rgb=np.ascontiguousarray(np.asarray(color.get_data())[:,:,:3])
                if (rgb.shape!=(1080,1920,3) or not 12<float(rgb.mean())<233 or float(np.std(rgb))<14
                        or timeline.is_playing() or settings.get("/rtx/rendermode")!="PathTracing"):
                    raise ValueError(f"Invalid RTX image or active timeline for {i}: {rgb.shape}, mean={rgb.mean():.1f}")
                jpg=args.out/f"{i:02}.jpg"
                Image.fromarray(rgb).save(jpg,quality=93,subsampling=0)
                report["shots"].append(dict(index=i,file=jpg.name,sha256=sha(jpg),family=data["family"],title=data["title"],
                    directory=data["directory"],run=data["run"],frame=data["frame"],time_sim_s=physical["time_sim_s"],
                    inputs=data["inputs"],physical=physical,evaluated_frame_sha256=sha(path),camera=data["preset"],eye_m=data["eye"],
                    source_page_sha256=data["source_page_sha256"],presentation_sha256=presentation_hash(data),
                    target_m=data["target"],vertical_fov_deg=data["verticalFov"],instances=len(data["instances"]),triangles=triangles,
                    render_mode_setting=settings.get("/rtx/rendermode"),mean_rgb=float(rgb.mean()),std_rgb=float(rgb.std()),
                    elapsed_wall_s=round(time.monotonic()-then,3)))
                report["shots"].sort(key=lambda s:s["index"])
                report["source_page_sha256s"]=sorted({s["source_page_sha256"] for s in report["shots"]})
                (args.out/"atlas.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n",encoding="utf8",newline="\n")
                print(f"ATLAS {i:02} {data['title']} {physical['time_sim_s']:.3f}s, {triangles} triangles, RGB {rgb.mean():.1f}, {time.monotonic()-then:.1f}s",flush=True)
            finally:
                color.detach([product])
                product.destroy()
    except Exception:
        import traceback
        traceback.print_exc()
        raise
    finally:
        app.close()


if __name__=="__main__":
    main()
