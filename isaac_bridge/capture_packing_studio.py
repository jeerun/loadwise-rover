"""Photograph the enlarged static factory planning model using its authored Three.js geometry."""
import argparse
import hashlib
import json
import platform
from pathlib import Path
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from isaac_bridge import capture_factory_hall as hall

OUT = ROOT / "results/endurance-review/packing-map/studio"
LAYOUT = "results/factory-studio/layout.json.gz"
ZONE = "operator_ui/factory_annex.json"
MESH = "isaac_bridge/packing_layout_mesh.cjs"
CODE = (MESH, "isaac_bridge/capture_packing_studio.py", "operator_ui/static/factory_annex.js","operator_ui/static/factory_interior.js",
        "operator_ui/vendor/three-r160/three.min.js", *hall.CODE)
ENV = (hall.ENVIRONMENT, hall.FLOOR_COLOR, hall.FLOOR_NORMAL, hall.PALLET_COLOR)


def sha(path, text=False):
    raw = path.read_bytes()
    return hashlib.sha256(raw.replace(b"\r\n", b"\n") if text else raw).hexdigest()


def source():
    zone = json.loads((ROOT / ZONE).read_bytes())
    raw = subprocess.check_output(["node", str(ROOT / MESH)], cwd=ROOT)
    pack = json.loads(raw)
    if pack["fixture_ids"] != [f["id"] for f in zone["fixtures"]]:
        raise ValueError("Rendered fixture identities differ from the planning catalog")
    model = hall.read_layout(ROOT / LAYOUT)
    # The archived survey separates static cutaway structure (visible in all
    # six cameras) from moving robots and closed, eye-level exterior walls.
    common = set(model["cameras"])
    original = [i for i in model["instances"] if set(i["views"]) == common]
    if len(original) != 2257 or any(model["materials"][i["material"]]["name"].startswith(("GuardianFinish", "Scout ")) for i in original):
        raise ValueError("Survey cohort changed; review every static-source selection")
    model["instances"] = [*original, *pack["instances"]]
    model["materials"].update(pack["materials"])
    model["geometry"].update(pack["geometry"])
    used_materials = {i["material"] for i in model["instances"]}
    used_geometry = {i["geometry"] for i in model["instances"]}
    model["materials"] = {k:v for k,v in model["materials"].items() if k in used_materials}
    model["geometry"] = {k:v for k,v in model["geometry"].items() if k in used_geometry}
    inputs = {"source_files":{f:sha(ROOT/f) for f in (LAYOUT,ZONE,*ENV)},
              "code_sha256_lf":{f:sha(ROOT/f,True) for f in CODE},
              "annex_mesh_sha256":hashlib.sha256(raw).hexdigest(),
              "survey_static_instances":len(original),"annex_instances":pack["annex_count"],"shell_instances":pack["architecture_count"],
              "fixture_ids":pack["fixture_ids"],"bounds_xy_m":zone["bounds_xy_m"],"entry_xy_m":zone["entry_xy_m"],
              "portal_rays":pack["portal_rays"],"wall_control_crossings":pack["wall_control_crossings"],
              "floor_profiles":pack["floor_profiles"]}
    return model, zone, inputs


def optics(zone):
    import numpy as np
    lo, hi, sy, ny = zone["original_bounds_xy_m"]
    ax, bx, ay, by = zone["bounds_xy_m"]
    lo,hi,sy,ny=min(lo,ax),max(hi,bx),min(sy,ay),max(ny,by)
    target=np.array(((lo+hi)/2,(sy+ny)/2,.70))
    direction=np.array((.16,-.91,.64));direction/=np.linalg.norm(direction)
    right=np.cross((0,0,1),direction);right/=np.linalg.norm(right)
    up=np.cross(direction,right)
    focal=42.;tan=18./focal
    points=np.array([(x,y,z) for x in (lo,hi) for y in (sy,ny) for z in (0,4.45)])-target
    distance=max(float(np.max(points@direction+abs(points@right)/(tan*.91))),
                 float(np.max(points@direction+abs(points@up)/(tan*9/16*.88))))
    feed=next(f for f in zone["fixtures"] if f["kind"]=="outfeed")
    x,y=feed["center_xy_m"]
    ex,ey=zone["entry_xy_m"]
    return {"whole":{"eye_m":(target+direction*distance).tolist(),"look_at_m":target.tolist(),"focal_mm":focal},
            "packing":{"eye_m":[x+6.35,y-3.75,2.28],"look_at_m":[x+.47,y+.55,.59],"focal_mm":35.},
            "doorway":{"eye_m":[ex-3.6,ey-3.62,1.47],"look_at_m":[ex+3.25,ey+3.64,1.10],"focal_mm":29.}}


def capture(folder, preview, recorded=None, movie=None):
    model,zone,inputs=source()
    from isaacsim import SimulationApp
    app=SimulationApp(dict(headless=True,width=640,height=360,disable_viewport_updates=True,
                           fast_shutdown=False,multi_gpu=False,renderer="PathTracing"))
    try:
        import carb
        import numpy as np
        import omni.replicator.core as rep
        import omni.timeline
        import omni.usd
        from PIL import Image
        from pxr import Gf,Usd,UsdGeom,UsdLux
        from isaac_bridge.factory_survey_mesh import geometry_batches
        from isaac_bridge.factory_studio_finishes import machine_lights
        from isaac_bridge.finish import block,material
        folder.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(dir=ROOT/"build",prefix="packing-materials-",ignore_cleanup_errors=True) as temp:
            ctx=omni.usd.get_context();ctx.new_stage();stage=ctx.get_stage()
            stage.SetDefaultPrim(UsdGeom.Xform.Define(stage,"/World").GetPrim())
            UsdGeom.SetStageMetersPerUnit(stage,1.);UsdGeom.SetStageUpAxis(stage,UsdGeom.Tokens.z)
            UsdGeom.Xform.Define(stage,"/World/Factory");UsdGeom.Xform.Define(stage,"/World/Studio")
            mats=hall.surface_finishes(stage,model,Path(temp))
            # Both neutral slab finishes use the existing measured concrete scan.
            ivory=next(k for k,v in model["materials"].items() if v["name"]=="ivory")
            mats["annexconcrete::floor"]=mats[ivory+"::floor"]
            show,geometry=geometry_batches(stage,model,mats);show("hall");hall.lighting(stage)
            lighting={"machine_lights":machine_lights(stage,model),"annex_panels":[]}
            # A remote studio sweep gives the physically open cutaway a neutral
            # backdrop in eye-level views. It is outside the 31.2 m floor model.
            backdrop=material(stage,"PackingStudioSweep",(.27,.29,.265),.85,0.,(.10,.115,.11))
            sweeps=[block(stage,"/World/Studio/NorthSweep",(9.,37.,10.),(95.,.12,25.),backdrop),
                    block(stage,"/World/Studio/EastSweep",(48.,8.,10.),(.12,85.,25.),backdrop)]
            lighting["studio_sweep_m"]={"north_y":37.,"east_x":48.,"height":25.,"views":"eye-level"}
            for n,(eye,at,size,intensity,tint) in enumerate([
                ((17.4,.1,5.8),(17.0,3.9,.5),(5.7,2.2),1050,(.92,.97,1.)),
                ((21.8,8.,5.6),(18.2,3.3,.5),(4.7,1.45),1250,(1.,.91,.78))]):
                light=UsdLux.RectLight.Define(stage,"/World/Studio/PackingPanel"+str(n))
                light.CreateWidthAttr(size[0]);light.CreateHeightAttr(size[1]);light.CreateIntensityAttr(intensity);light.CreateColorAttr(tint)
                light.AddTransformOp().Set(Gf.Matrix4d().SetLookAt(Gf.Vec3d(*eye),Gf.Vec3d(*at),Gf.Vec3d(0,0,1)).GetInverse())
                lighting["annex_panels"].append(dict(eye_m=eye,aim_m=at,size_m=size,intensity=intensity,rgb=tint))
            timeline=omni.timeline.get_timeline_interface();timeline.pause();timeline.commit();rep.orchestrator.set_capture_on_play(False)
            dim=(1440,810) if preview else (3840,2160);spp=48 if preview else 256
            settings={"rendermode":"PathTracing","post/tonemap/op":4,"post/tonemap/filmIso":200.,
                      "post/tonemap/whitepoint":6400.,"post/aa/op":0,"post/motionblur/enabled":False,"post/dof/enabled":False,
                      "pathtracing/totalSpp":spp,"pathtracing/spp":8,"pathtracing/maxBounces":7,"pathtracing/optixDenoiser/enabled":True}
            cfg=carb.settings.get_settings()
            for k,v in settings.items():cfg.set("/rtx/"+k,v)
            cam=UsdGeom.Camera.Define(stage,"/World/LayoutCamera");op=cam.AddTransformOp()
            cam.CreateHorizontalApertureAttr(36.);cam.CreateVerticalApertureAttr(20.25);cam.CreateClippingRangeAttr((.05,120.))
            product=rep.create.render_product(str(cam.GetPath()),dim)
            rgb=rep.AnnotatorRegistry.get_annotator("rgb");rgb.attach([product])
            shots={};camera_views=optics(zone);recorded_proof=None
            if recorded is not None:
                camera_views,recorded_proof=recorded(stage,Path(temp))
            for name,view in camera_views.items():
                for sweep in sweeps:
                    if name=="whole":sweep.MakeInvisible()
                    else:sweep.MakeVisible()
                look=Gf.Matrix4d().SetLookAt(Gf.Vec3d(*view["eye_m"]),Gf.Vec3d(*view["look_at_m"]),Gf.Vec3d(0,0,1)).GetInverse()
                op.Set(look);cam.CreateFocalLengthAttr(view["focal_mm"])
                frustum=cam.GetCamera(Usd.TimeCode.Default()).frustum
                vp=np.asarray(frustum.ComputeViewMatrix())@np.asarray(frustum.ComputeProjectionMatrix())
                def project(x,y,z):
                    point=np.array([x,y,z,1.])@vp
                    return [float(.5+point[0]/point[3]*.5),float(.5-point[1]/point[3]*.5)]
                anchors={k:project(*v) for k,v in {**model["anchors"],"packing":zone["anchor_xyz_m"]}.items()}
                ex,ey=zone["entry_xy_m"];_,_,ay0,ay1=zone["transfer_aisle_bounds_xy_m"]
                portal_uv=[project(ex,y,z) for y,z in ((ay0,0),(ay1,0),(ay1,zone["clear_height_m"]),(ay0,zone["clear_height_m"]))]
                if name=="whole" and not all(.01<c<.99 for a in anchors.values() for c in a):
                    raise ValueError("A surveyed department would be clipped")
                if name=="doorway" and not all(.02<c<.98 for a in portal_uv for c in a):
                    raise ValueError("Inter-room doorway clipped")
                for _ in range(10):app.update()
                start=time.perf_counter();rep.orchestrator.step(rt_subframes=spp//8,delta_time=0,wait_for_render=True)
                elapsed=time.perf_counter()-start;px=np.ascontiguousarray(rgb.get_data()[:,:,:3]);sub=px[::8,::8]
                if px.shape!=(dim[1],dim[0],3) or timeline.is_playing() or not (20<sub.mean()<220 and sub.std()>22):
                    raise ValueError(f"Unexpected shutter {name} {px.shape} mean {sub.mean()} deviation {sub.std()}")
                file=folder/(name+".jpg");Image.fromarray(px).save(file,quality=96,subsampling=0)
                shots[name]=dict(file=file.name,sha256=sha(file),width=dim[0],height=dim[1],camera=dict(**view,
                    matrix_world=np.asarray(look).tolist(),aperture_mm=[36.,20.25]),anchor_uv=anchors,portal_corners_uv=portal_uv,
                    render_wall_s=elapsed,mean_rgb=sub.mean(axis=(0,1)).tolist(),std_rgb=float(sub.std()))
                print("Captured",file,"mean",round(float(sub.mean()),1),flush=True)
            rgb.detach([product]);product.destroy()
            receipt=dict(schema="loadwise-packing-studio/1",mode="STATIC FACTORY LAYOUT",timeline="paused",actors=0,
                         renderer="Isaac Sim 6.2 PathTracing",host=platform.platform(),python=platform.python_version(),
                         gpu=subprocess.check_output(["nvidia-smi","--id=0","--query-gpu=name,driver_version,memory.total","--format=csv,noheader"],text=True).strip(),
                         command="python.bat isaac_bridge/capture_packing_studio.py",sources=inputs,geometry=geometry,
                         lighting=lighting,settings=settings,views=shots)
            if recorded_proof is not None:
                receipt.update(schema="loadwise-factory-fleet-portrait/1",mode="RECORDED REPLAY",actors=len(recorded_proof["vehicles"]),
                               recorded=recorded_proof,command="python.bat isaac_bridge/capture_portal_fleet.py")
                receipt.update(recorded_proof,**shots["fleet"])
            (folder/("fleet-camera.json" if recorded_proof else "camera.json")).write_text(json.dumps(receipt,indent=2)+"\n",encoding="utf-8")
            if movie is not None:
                movie(stage,folder,app,cfg,cam,op,rep,timeline,receipt)
    finally:
        app.close()


def verify(folder):
    from isaac_bridge.check_endurance_media import jpeg_dimensions
    _,_,inputs=source();r=json.loads((folder/"camera.json").read_bytes())
    if r["sources"]!=inputs or r["actors"]!=0 or r["timeline"]!="paused" or set(r["views"])!={"whole","packing","doorway"}:
        raise ValueError("Layout inputs, configuration or camera roster differ")
    if r["geometry"]["source_instances"]!=inputs["survey_static_instances"]+inputs["annex_instances"]+inputs["shell_instances"]:
        raise ValueError("Instantiated factory count differs from sources")
    for view in r["views"].values():
        file=folder/view["file"]
        if jpeg_dimensions(file)!=(3840,2160) or sha(file)!=view["sha256"] or not 22<view["std_rgb"]<128:
            raise ValueError("UHD shutter failed a source, dimension or exposure check")
    print("PASS UHD photographs, catalog, source geometry, renderer and recording-free layout.")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path,default=OUT);parser.add_argument("--preview",action="store_true");parser.add_argument("--check",action="store_true")
    args=parser.parse_args()
    if args.preview and args.output==OUT:parser.error("Choose a build directory for preview images")
    if args.check:verify(args.output)
    else:capture(args.output,args.preview)
