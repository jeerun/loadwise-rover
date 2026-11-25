"""Render the registered square factory layout and its static display inventory in Isaac Sim."""
import argparse
import base64
import gzip
import hashlib
import itertools
import json
from pathlib import Path
import subprocess
import sys
import time
import traceback

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from isaac_bridge.capture_mobile_battery import sha
from isaac_bridge.check_endurance_media import jpeg_dimensions

SITE=ROOT/"sim/factory_square.json"
FLEET=ROOT/"sim/square_equipment.json"
ARCHIVE=ROOT/"results/endurance-review/factory-square/isaac"
SOURCES=("isaac_bridge/capture_square_factory.py","isaac_bridge/export_square_factory_stage.mjs",
         "isaac_bridge/capture_mobile_battery.py","isaac_bridge/finish.py","isaac_bridge/factory_studio_finishes.py",
         "operator_ui/static/square_factory_optics.js","operator_ui/static/square_asset.js","operator_ui/static/shipping_f_optics.js",
         "operator_ui/static/shipping_f_van.js","operator_ui/static/outbound_arm.js","operator_ui/static/mobile_battery_optics.js",
         "operator_ui/static/factory_annex.js","operator_ui/static/factory_interior.js","operator_ui/static/outbound_hall.js")

def require(result,message):
    if not result:raise ValueError(message)

def read(path):
    raw=path.read_bytes()
    if path.suffix==".gz":raw=gzip.decompress(raw)
    return json.loads(raw)

def registration(m):
    site=read(SITE);fleet=read(FLEET)["equipment"];state=m["registration"]
    require(m["site_sha256"]==sha(SITE) and m["inventory_sha256"]==sha(FLEET),"Square registry hash changed")
    require(state["bounds"]==site["bounds_xy_m"] and state["registration"]==site["banks"][0]["translation_xy_m"],
            "Bank registration changed")
    require(state["portals"]=={p["id"]:[*p["xy_m"],0] for p in site["portals"]},"Aperture survey changed")
    crew=m["equipment"]
    require(set(crew)=={p["id"] for p in fleet},"Equipment missing")
    for a in fleet:
        info=crew[a["id"]]
        require(max(abs(k-v) for k,v in zip(a["xy_m"],info["anchor"][:2]))<.012 and info["state"]==a["state"],
                "Misplaced "+a["id"])
    expected={p["id"] for p in site["portals"]}-{"shipping_gate","packing_portal"}
    require(set(m["portal_rays"])==expected and all(v==dict(rays=18,blocked=[]) for v in m["portal_rays"].values()),
            "A square corridor intersects structural solids")
    return site,m["registration"]

def decode(m,np):
    for geo in m["geometry"]:
        for name,dtype in (("p","<f4"),("n","<f4"),("i","<u4"),("uv","<f4")):
            raw=geo[name]
            if raw:geo[name]=np.frombuffer(base64.b64decode(raw),dtype=dtype)
        if geo["uv"] is not None:geo["uv"]=geo["uv"].tolist()

def survey_finishes(stage,cache,model,np):
    """Restore the archived machine finishes and their authored vertex UVs."""
    from pxr import Gf,UsdGeom,UsdShade,Vt
    from isaac_bridge.factory_studio_finishes import texture_input
    from isaac_bridge.scout_material_studio import normal_input
    from isaac_bridge.finish import LOOKS
    survey=read(ROOT/"results/endurance-review/mixed-floor/orbit/scene.json.gz")
    files={}
    for i,m in enumerate(model["materials"]):
        albedo=m.get("source_albedo");normal=m.get("source_normal")
        if not (albedo or normal):continue
        record=survey["materials"][m["name"]]
        require(normal==record["normal"] and albedo==record["albedo"],"Archived material binding changed")
        mat=UsdShade.Material.Get(stage,f"{LOOKS}/M{i:03d}")
        shader=UsdShade.Shader.Get(stage,mat.GetPath().AppendChild("Surface"))
        for key in filter(None,(albedo,normal)):
            raw=base64.b64decode(survey["images"][key]);digest=hashlib.sha256(raw).hexdigest()
            require(digest.startswith(key),"Changed archived texture")
            files[key]=digest
            tex=cache/(key+".jpg");tex.write_bytes(raw)
            if key==albedo:texture_input(stage,mat,shader,"diffuseColor",tex,True)
            else:
                normal_input(mat,stage,shader,tex)
                node=UsdShade.Shader.Get(stage,mat.GetPath().AppendChild("MappedSurfaceNormal"))
                sx,sy=m["normal_scale"]
                node.GetInput("scale").Set(Gf.Vec4f(2*sx,2*sy,2,1));node.GetInput("bias").Set(Gf.Vec4f(-sx,-sy,-1,0))
        rough=shader.GetInput("roughness");rough.DisconnectSource();rough.Set(m["rough"])
        uvs=[np.asarray(model["geometry"][geo]["uv"],dtype=np.float32).reshape(-1,2)
             for _,geo,mi,_ in model["instances"] if mi==i]
        mesh=UsdGeom.Mesh.Get(stage,f"/World/Hall/Material_{i:03d}")
        uv=np.concatenate(uvs)
        require(len(mesh.GetPointsAttr().Get())==len(uv),"Original UV and mesh vertex counts differ")
        UsdGeom.PrimvarsAPI(mesh).GetPrimvar("st").Set(Vt.Vec2fArray.FromNumpy(uv))
    require(len(files)==5,"Expected all five archived machine texture images")
    return files

def lighting(stage,site):
    from pxr import Gf,Sdf,UsdGeom,UsdLux
    from isaac_bridge.finish import block,bar,material
    for i in range(3):stage.RemovePrim(f"/World/Light_{i}")
    dome=UsdLux.DomeLight.Get(stage,"/World/Overhead");dome.CreateIntensityAttr(145.)
    base=material(stage,"ArchitecturalGround",(.017,.024,.031),.85,.02)
    block(stage,"/World/StudioGround",(40.8,12.45,-.565),(420,420,.035),base)
    sun=UsdLux.DistantLight.Define(stage,"/World/ClerestorySun");sun.CreateIntensityAttr(630.)
    sun.CreateAngleAttr(4.7);sun.CreateColorAttr((1.,.93,.84))
    target=Gf.Vec3d(40.8,12.45,0.0);up=Gf.Vec3d(0,0,1)
    sun.AddTransformOp().Set(Gf.Matrix4d().SetLookAt(Gf.Vec3d(10.,-14.,42.),target,up).GetInverse())
    lights=(("North",(37.,27.,12.),(39.,17.,.8),14.,5.,650.,(.83,.91,1.)),
            ("South",(50.,1.,11.),(48.,8.,.9),13.,4.5,680.,(.98,.94,.82)),
            ("Inspection",(46.,12.,3.80),(49.7,15.7,1.12),2.6,1.25,3650.,(.88,.95,1.)),
            ("Packing",(46.80,19.05,3.9),(46.4,20.40,.85),2.15,1.15,3250.,(1.,.94,.85)))
    for name,eye,aim,w,h,level,col in lights:
        lamp=UsdLux.RectLight.Define(stage,"/World/WorkLights/"+name)
        lamp.CreateIntensityAttr(level);lamp.CreateWidthAttr(w);lamp.CreateHeightAttr(h);lamp.CreateColorAttr(col)
        lamp.GetPrim().CreateAttribute("visibleInPrimaryRay",Sdf.ValueTypeNames.Bool).Set(False)
        lamp.AddTransformOp().Set(Gf.Matrix4d().SetLookAt(Gf.Vec3d(*eye),Gf.Vec3d(*aim),up).GetInverse())
    # A removable optical roof supports the eye-level interior exposure. The
    # architectural overview reveals the same floor by hiding this one group.
    roof=UsdGeom.Xform.Define(stage,"/World/EyeLevelRoof");prefix=str(roof.GetPath())
    steel=material(stage,"CourtBeam",(.25,.30,.29),.54,.47);pan=material(stage,"RoofPanel",(.55,.59,.55),.64,.20)
    diffuser=material(stage,"FactoryPrismaticLens",(.76,.79,.75),.43,.05,(2.4,2.6,2.5))
    x0,x1,y0,y1=site["bounds_xy_m"];height=4.85;depth=y1-y0;center=(y0+y1)/2
    for i in range(18):
        x=x0+(i+.5)*(x1-x0)/18
        block(stage,f"{prefix}/Roof{i}",(x,center,height+.17),((x1-x0)/18-.016,depth,.068),pan)
    for name,y in (("North",y1),("South",y0)):
        block(stage,f"{prefix}/{name}Fascia",((x0+x1)/2,y,4.01),(x1-x0,.12,2.1),pan)
    for name,x in (("East",x1),("West",x0)):
        block(stage,f"{prefix}/{name}Fascia",(x,center,3.96),(.12,depth,2.2),pan)
    # Through the exits the floor-level lenses see an adjacent service hall.
    # Its far wall stands beyond the surveyed site and is invisible in plan.
    shadow=material(stage,"ExteriorWindowFrame",(.11,.16,.17),.49,.44)
    glass=material(stage,"WorkshopTransom",(.24,.37,.41),.26,.39)
    far=x0-6.4
    for j in range(12):
        y=y0-3.8+j*3.7
        block(stage,f"{prefix}/YardWall{j}",(far,y,1.12),(.22,3.69,2.24),pan)
        block(stage,f"{prefix}/YardSkirting{j}",(far+.126,y,.20),(.05,3.69,.36),steel)
        block(stage,f"{prefix}/YardTransom{j}",(far,y,2.76),(.14,3.69,1.04),glass)
        block(stage,f"{prefix}/YardHead{j}",(far,y,3.45),(.21,3.69,.29),pan)
        for i in range(4):
            block(stage,f"{prefix}/YardMullion{j}_{i}",(far+.085,y-1.8+i*.92,2.75),(.042,.047,1.14),shadow)
        block(stage,f"{prefix}/YardJoint{j}",(far+.115,y-1.84,1.14),(.014,.027,2.17),steel)
    for i in range(10):
        x=x0+1.5+3.70*i
        for idx,h in enumerate((height+.06,height-.28)):
            block(stage,f"{prefix}/Chord{i}_{idx}",(x,center,h),(.105,depth,.074),steel)
        for j in range(40):
            y=y0+depth*j/40;dy=depth/40
            bar(stage,f"{prefix}/Brace{i}_{j}",(x,y,height+(.06 if j%2 else -.28)),
                (x,y+dy,height+(-.28 if j%2 else .06)),.031,.032,steel)
        for j,y in enumerate((1.5,7.1,12.4,18.1,22.6,27.5)):
            block(stage,f"{prefix}/LightHousing{i}_{j}",(x,y,height-.34),(.19,1.0,.059),steel)
            block(stage,f"{prefix}/VisibleLight{i}_{j}",(x,y,height-.376),(.153,.972,.010),diffuser)
    fill=UsdGeom.Xform.Define(stage,"/World/EyeLevelLamps")
    for name,eye,aim,w,h,level,col in (
        ("DockKey",(51.7,12.1,3.7),(48.7,15.6,1.20),3.6,2.0,5600.,(.95,.98,1.)),
        ("PalletFaces",(47.8,17.55,3.45),(46.15,20.5,.52),2.8,1.5,4950.,(1.,.93,.82)),
        ("CourtWest",(42.9,12.8,3.56),(41.7,16.0,1.05),3.15,1.75,3900.,(.87,.95,1.)),
        ("ShelfRow",(49.35,21.90,3.7),(48.2,25.3,.7),3.65,1.52,3450.,(1.,.94,.81)),
        ("MastRim",(44.58,21.75,2.65),(46.25,20.40,.55),1.6,.55,3300.,(.70,.85,1.)),
        ("ScoutInspection",(29.05,18.7,2.6),(27.45,18.85,.45),1.55,1.0,4550.,(1.,.95,.84)),
        ("ScoutRim",(26.1,19.75,1.78),(27.45,18.85,.42),.48,1.27,3450.,(.69,.86,1.)),
        ("ScoutServiceSoftbox",(27.46,16.96,1.42),(27.49,18.8,.36),1.15,.78,4600.,(1.,.92,.82)),
        ("ForkFill",(47.2,18.7,1.5),(46.35,20.5,.42),1.25,.64,1850.,(.79,.89,1.))):
        rect=UsdLux.RectLight.Define(stage,str(fill.GetPath())+"/"+name)
        rect.CreateWidthAttr(w);rect.CreateHeightAttr(h);rect.CreateIntensityAttr(level);rect.CreateColorAttr(col)
        rect.GetPrim().CreateAttribute("visibleInPrimaryRay",Sdf.ValueTypeNames.Bool).Set(False)
        rect.AddTransformOp().Set(Gf.Matrix4d().SetLookAt(Gf.Vec3d(*eye),Gf.Vec3d(*aim),up).GetInverse())
    return roof,fill

def lenses(site,np):
    lo,hi,so,no=site["bounds_xy_m"];center=np.array([(lo+hi)/2,(so+no)/2,1.0])
    points=np.asarray(list(itertools.product((lo,hi),(so,no),(-.55,4.6))))
    # Perspective fitter uses every extreme corner of the registered site prism.
    vec=np.array([.48,-1.00,.89]);vec/=np.linalg.norm(vec)
    forward=-vec;right=np.cross(forward,[0,0,1]);right/=np.linalg.norm(right);up=np.cross(right,forward)
    focal=58.;du=.454;dv=.440
    offsets=points-center
    fit=np.maximum(np.abs(offsets@right)*focal/(36*du),np.abs(offsets@up)*focal/(20.25*dv))-(offsets@forward)
    eye=center+(float(np.max(fit))+.2)*vec
    return {"square":{"eye_m":eye.tolist(),"aim_m":center.tolist(),"focal_mm":focal},
            "court":{"eye_m":[48.25,17.68,1.01],"aim_m":[46.47,20.53,.40],"focal_mm":45.0,"equipment":"forklift_d"},
            "scout":{"eye_m":[28.34,16.92,.69],"aim_m":[27.52,18.84,.345],"focal_mm":40.0,"equipment":"scout_c"}}

def produce(a):
    import numpy as np
    from isaacsim import SimulationApp
    m=read(a.scene);site,_=registration(m);decode(m,np)
    app=SimulationApp(dict(headless=True,width=640,height=360,disable_viewport_updates=True,multi_gpu=False,
                           renderer="PathTracing",fast_shutdown=False))
    try:
        import carb,omni.replicator.core as rep,omni.timeline,omni.usd
        from PIL import Image
        from pxr import Gf,Usd,UsdGeom
        from isaac_bridge.capture_mobile_battery import world
        ctx=omni.usd.get_context();ctx.new_stage();stage=ctx.get_stage()
        cache=a.scene.resolve().parent/"square-textures"
        stage_info=world(stage,cache,m,{},{"poses":{}})
        originals=survey_finishes(stage,cache,m,np)
        eye_level_fittings=lighting(stage,site)
        clock=omni.timeline.get_timeline_interface();clock.pause();clock.commit();rep.orchestrator.set_capture_on_play(False)
        dim=(1440,810) if a.preview else (3840,2160);spp=40 if a.preview else 256
        settings={"rendermode":"PathTracing","post/tonemap/op":4,"post/tonemap/filmIso":200.0,
                  "post/tonemap/whitepoint":6000.,"post/dof/enabled":False,"post/motionblur/enabled":False,"post/aa/op":0,
                  "pathtracing/totalSpp":spp,"pathtracing/spp":8,"pathtracing/maxBounces":7,"pathtracing/optixDenoiser/enabled":True}
        cfg=carb.settings.get_settings()
        for k,v in settings.items():cfg.set("/rtx/"+k,v)
        cam=UsdGeom.Camera.Define(stage,"/World/SquareCamera");op=cam.AddTransformOp()
        cam.CreateHorizontalApertureAttr(36.);cam.CreateVerticalApertureAttr(20.25);cam.CreateClippingRangeAttr((.045,350.))
        product=rep.create.render_product(str(cam.GetPath()),dim);rgb=rep.AnnotatorRegistry.get_annotator("rgb");rgb.attach([product])
        views={};a.out.mkdir(parents=True,exist_ok=True)
        for name,v in lenses(site,np).items():
            for fitting in eye_level_fittings:
                if name=="square":fitting.MakeInvisible()
                else:fitting.MakeVisible()
            matrix=Gf.Matrix4d().SetLookAt(Gf.Vec3d(*v["eye_m"]),Gf.Vec3d(*v["aim_m"]),Gf.Vec3d(0,0,1)).GetInverse()
            op.Set(matrix);cam.CreateFocalLengthAttr(v["focal_mm"])
            frustum=cam.GetCamera(Usd.TimeCode.Default()).frustum;proj=np.asarray(frustum.ComputeViewMatrix())@np.asarray(frustum.ComputeProjectionMatrix())
            x0,x1,y0,y1=site["bounds_xy_m"];pts=np.array([[*p,1.] for p in itertools.product((x0,x1),(y0,y1),(-.55,4.60))])
            clip=pts@proj;uv=.5+(clip[:,:2]/clip[:,3,None])*[.5,-.5];bounds=[uv.min(0).tolist(),uv.max(0).tolist()]
            if name=="square":require(uv.min()>.035 and uv.max()<.965,"Factory outline cropped")
            for _ in range(8):app.update()
            start=time.perf_counter();rep.orchestrator.step(rt_subframes=spp//8,delta_time=0,wait_for_render=True)
            elapsed=time.perf_counter()-start;px=np.ascontiguousarray(rgb.get_data()[:,:,:3]);sample=px[::8,::8].astype("float32")
            require(px.shape==(dim[1],dim[0],3) and not clock.is_playing() and 15<sample.mean()<225 and sample.std()>16,
                    "Invalid native image")
            photo=a.out/(name+".jpg");Image.fromarray(px).save(photo,quality=95,subsampling=0)
            views[name]=dict(file=photo.name,sha256=sha(photo),camera=v,matrix=np.asarray(matrix).tolist(),
                             dimensions=list(dim),registered_bounds_uv=bounds,render_wall_s=round(elapsed,4))
            if "equipment" in v:
                info=m["equipment"][v["equipment"]]
                corners=np.array([[*p,1.] for p in itertools.product(*zip(*info["bounds"]))])@proj
                crop=.5+(corners[:,:2]/corners[:,3,None])*[.5,-.5]
                views[name].update(equipment=v["equipment"],placement_state=info["state"],source=info["source"],
                    equipment_bounds_uv=[crop.min(0).tolist(),crop.max(0).tolist()])
            print("Wrote",photo,dim,round(elapsed,2),"s",flush=True)
        output=dict(schema="loadwise-square-factory-photography/1",mode="REGISTERED LAYOUT",optical_physics_steps=0,
                    dimensions=dim,settings=settings,views=views,models=stage_info["instances"],triangles=stage_info["triangles"],
                    source_page_sha256=m["source_page_sha256"],scene_sha256=sha(a.scene),texture_sha256=stage_info["texture_sha256"],
                    machine_texture_sha256=originals,
                    source_sha256_lf={s:sha(ROOT/s,True) for s in SOURCES},
                    gpu=subprocess.check_output(["nvidia-smi","--id=0","--query-gpu=name,driver_version,memory.total",
                                                  "--format=csv,noheader"],text=True).strip())
        output.update({k:m[k] for k in ("equipment","portal_rays","registration","site_sha256","inventory_sha256")})
        (a.out/"camera.json").write_text(json.dumps(output,indent=2,allow_nan=False)+"\n",encoding="utf8",newline="\n")
        rgb.detach([product]);product.destroy()
    except BaseException:
        traceback.print_exc();raise
    finally:app.close()

def verify(folder):
    r=read(folder/"camera.json");registration(r)
    require(r["dimensions"]==[3840,2160] and r["settings"]["pathtracing/totalSpp"]==256 and
            r["optical_physics_steps"]==0 and r["mode"]=="REGISTERED LAYOUT" and
            r["source_page_sha256"]==sha(ROOT/"submission/Factory-Square.html"),"Different square page or capture settings")
    require({s:sha(ROOT/s,True) for s in SOURCES}==r["source_sha256_lf"] and
            all(sha(ROOT/s)==h for s,h in r["texture_sha256"].items()),"Source or texture digest mismatch")
    original=ROOT/"results/endurance-v2/mixed-floor/poses.json.gz"
    journal=read(original)
    optical=ROOT/"results/endurance-review/mixed-floor/orbit/scene.json.gz"
    images=read(optical)["images"];maps=r["machine_texture_sha256"]
    require(len(maps)==5 and all(hashlib.sha256(base64.b64decode(images[k])).hexdigest()==v
                                 for k,v in maps.items()),"Changed original machine finishes")
    require(set(r["views"])=={"square","court","scout"},"Expected three photographs")
    for name in ("square","court","scout"):
        view=r["views"][name];photo=folder/(name+".jpg")
        require(sha(photo)==view["sha256"] and jpeg_dimensions(photo)==tuple(view["dimensions"])==(3840,2160),"Changed "+name+" shutter")
        if name!="square":
            key={"court":"forklift_d","scout":"scout_c"}[name]
            require(view["equipment"]==key and view["placement_state"]=="Parked" and
                    view["source"]==r["equipment"][key]["source"],"Unregistered subject in "+name)
            source=view["source"]
            require(source["run_id"]==journal["run_id"] and source["poses_sha256"]==sha(original) and
                    source["optical_sha256"]==sha(optical) and
                    any(f["tick"]==source["tick"] and f["time_s"]==source["time_s"] for f in journal["frames"]),
                    "Machine photograph has no matching physical source")
            low,high=view["equipment_bounds_uv"]
            require(min(low)>.02 and max(high)<.98 and max(b-a for a,b in zip(low,high))>.45,"Machine framing in "+name)
    low,high=r["views"]["square"]["registered_bounds_uv"]
    require(min(low)>.035 and max(high)<.965,"Full site outside shutter")
    print("PASS 3 native 4K square factory views, forklift and Scout source poses, 8 registered machines and 162 clear portal rays")

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--scene",type=Path,default=ROOT/"build/square-rtx/final-model.json.gz")
    p.add_argument("--out",type=Path,default=ARCHIVE);g=p.add_mutually_exclusive_group();g.add_argument("--preview",action="store_true");g.add_argument("--check",action="store_true");a=p.parse_args()
    if a.preview and a.out==ARCHIVE:p.error("Use a separate build directory for preview shutters.")
    if a.check:verify(a.out)
    else:produce(a)
