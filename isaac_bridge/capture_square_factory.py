"""Render the registered square factory layout and its static display inventory in Isaac Sim."""
import argparse
import base64
import csv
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
         "operator_ui/static/square_aisle_finish.js","operator_ui/static/square_carrier_finish.js",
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
    require(len(files)==5,"Expected the original pallet underside, freight label and three original Scout normal maps")
    return files

def workshop_materials(stage,cache,m,np):
    """Use a companion roughness and normal map from each actual display coating."""
    from PIL import Image
    from pxr import Gf,Sdf,UsdShade
    from isaac_bridge.finish import LOOKS
    from isaac_bridge.factory_studio_finishes import texture_input
    from isaac_bridge.scout_material_studio import normal_input
    import io
    concrete=ROOT/"assets/factory-optics/concrete_floor_02_diff_1k.jpg"
    concrete_normal=ROOT/"assets/factory-optics/concrete_floor_02_nor_gl_1k.jpg"
    grain=np.asarray(Image.open(concrete).convert("L"),dtype="float32")/255
    floor_rough=cache/"board-coat-roughness.png"
    response=np.clip(.54+(grain-grain.mean())*1.5,.27,.81)
    Image.fromarray((response*255).round().astype("uint8")).save(floor_rough)
    saved={};canvas_maps={}
    for i,description in enumerate(m["materials"]):
        mat=UsdShade.Material.Get(stage,f"{LOOKS}/M{i:03d}");shader=UsdShade.Shader.Get(stage,mat.GetPath().AppendChild("Surface"))
        if description.get("clearcoat",0)>.01:
            shader.CreateInput("clearcoat",Sdf.ValueTypeNames.Float).Set(description["clearcoat"])
            shader.CreateInput("clearcoatRoughness",Sdf.ValueTypeNames.Float).Set(description["clearcoat_roughness"])
        canvas=description.get("canvas_normal")
        if canvas:
            rgb=base64.b64decode(canvas);digest=hashlib.sha256(rgb).hexdigest()
            n=cache/(digest+".png");n.write_bytes(rgb)
            normal_input(mat,stage,shader,n)
            node=UsdShade.Shader.Get(stage,mat.GetPath().AppendChild("MappedSurfaceNormal"))
            sx,sy=description["normal_scale"]
            node.GetInput("scale").Set(Gf.Vec4f(2*sx,2*sy,2,1));node.GetInput("bias").Set(Gf.Vec4f(-sx,-sy,-1,0))
            diffuse=UsdShade.Shader.Get(stage,mat.GetPath().AppendChild("Image_diffuseColor"))
            diffuse.CreateInput("scale",Sdf.ValueTypeNames.Float4).Set(Gf.Vec4f(*description["color"],1.))
            canvas_maps[description["name"]]={"sha256":digest,"normal_scale":[sx,sy]}
        if description["name"].endswith("sealed workbay"):
            texture_input(stage,mat,shader,"roughness",floor_rough);normal_input(mat,stage,shader,concrete_normal)
            node=UsdShade.Shader.Get(stage,mat.GetPath().AppendChild("MappedSurfaceNormal"))
            node.GetInput("scale").Set(Gf.Vec4f(.58,.58,2,1));node.GetInput("bias").Set(Gf.Vec4f(-.29,-.29,-1,0))
        surface=description.get("workshop_surface")
        if not surface:continue
        data=base64.b64decode(description["map"])
        grey=np.asarray(Image.open(io.BytesIO(data)).convert("L"),dtype="float32")/255
        contrast=np.clip((grey-grey.mean())/max(.015,grey.std()),-3.,3.)
        rough=np.clip((.79 if surface=="timber" else .88)-contrast*.045,.56,.98)
        dx=(np.roll(grey,-1,axis=1)-np.roll(grey,1,axis=1))*(1.5 if surface=="timber" else .69)
        dy=(np.roll(grey,-1,axis=0)-np.roll(grey,1,axis=0))*(1.5 if surface=="timber" else .69)
        normals=np.stack((-dx,dy,np.ones_like(dx)),axis=2);normals/=np.linalg.norm(normals,axis=2)[:,:,None]
        r=cache/(surface+"-rough.png");n=cache/(surface+"-normal.png")
        Image.fromarray((rough*255).round().astype("uint8")).save(r)
        Image.fromarray(((normals*.5+.5)*255).round().astype("uint8")).save(n)
        texture_input(stage,mat,shader,"roughness",r);normal_input(mat,stage,shader,n)
        saved[surface]={"albedo_decoded_png_sha256":hashlib.sha256(data).hexdigest(),
                        "roughness_sha256":sha(r),"normal_sha256":sha(n)}
    require(set(saved)=={"timber","fibre"},"Actual pallet and case need independent finishes")
    require(len({(v["sha256"],*v["normal_scale"]) for v in canvas_maps.values()})>=3,
            "Expected separate carrier enamel, brushed metal and rubber normal responses")
    return saved,canvas_maps

def lighting(stage,site):
    from pxr import Gf,Sdf,UsdGeom,UsdLux
    from isaac_bridge.finish import block,bar,material
    for i in range(3):stage.RemovePrim(f"/World/Light_{i}")
    dome=UsdLux.DomeLight.Get(stage,"/World/Overhead");dome.CreateIntensityAttr(145.)
    base=material(stage,"ArchitecturalGround",(.017,.024,.031),.85,.02)
    block(stage,"/World/StudioGround",(40.8,12.45,-.565),(420,420,.035),base)
    sun=UsdLux.DistantLight.Define(stage,"/World/ClerestorySun");sun.CreateIntensityAttr(1080.)
    sun.CreateAngleAttr(2.3);sun.CreateColorAttr((1.,.87,.72))
    target=Gf.Vec3d(40.8,12.45,0.0);up=Gf.Vec3d(0,0,1)
    sun.AddTransformOp().Set(Gf.Matrix4d().SetLookAt(Gf.Vec3d(11.,2.,23.),target,up).GetInverse())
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
        # Opening roof-light bands beyond the lift and Scout gives the
        # directional daylight a real optical path through the monitor roof.
        if i in (1,2,9,10):
            for j in range(12):
                y=y0+(j+.5)*depth/12
                block(stage,f"{prefix}/GlazingBar{i}_{j}",(x,y,height+.17),((x1-x0)/18-.02,.062,.085),steel)
        else:block(stage,f"{prefix}/Roof{i}",(x,center,height+.17),((x1-x0)/18-.016,depth,.068),pan)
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
    # Compressors and shuttered dispatch bays form the distant yard visible
    # through the north and east windows. They are photographic scenery.
    for side in ("North","East"):
        for j in range(9):
            along=(x0 if side=="North" else y0)-2.0+j*4.5
            def yardpiece(key,u,offset,h,w,d,thick,mat):
                xyz=(u,y1+4.9+offset,h) if side=="North" else (x1+4.9+offset,u,h)
                size=(w,d,thick) if side=="North" else (d,w,thick)
                block(stage,f"{prefix}/{side}{key}{j}",xyz,size,mat)
            yardpiece("YardScreen",along,0,2.65,4.495,.18,5.30,pan)
            yardpiece("Bay",along,-.11,1.64,3.56,.068,3.02,steel)
            for k in range(16):
                yardpiece("ShutterCourse"+str(k),along,-.16,.23+k*.17,3.49,.025,.028,shadow)
            yardpiece("Glazing",along,-.11,3.77,3.54,.053,.67,glass)
            for k in (-1,0,1):yardpiece("Sash"+str(k+1),along+k*.87,-.16,3.77,.038,.048,.70,steel)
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
        ("DockKey",(51.7,12.1,3.7),(48.7,15.6,1.20),2.15,1.25,2800.,(.85,.94,1.)),
        ("PalletFaces",(47.8,17.55,3.45),(46.15,20.5,.52),1.65,1.0,2400.,(1.,.94,.85)),
        ("CourtWest",(42.9,12.8,3.56),(41.7,16.0,1.05),3.15,1.75,3900.,(.87,.95,1.)),
        ("ShelfRow",(49.35,21.90,3.7),(48.2,25.3,.7),3.65,1.52,3450.,(1.,.94,.81)),
        ("MastRim",(44.58,21.75,2.02),(46.25,20.40,.55),1.6,.39,7600.,(.77,.89,1.)),
        ("ScoutInspection",(29.05,18.7,2.6),(27.45,18.85,.45),1.55,1.0,4550.,(1.,.95,.84)),
        ("ScoutRim",(26.1,19.75,1.71),(27.45,18.85,.42),.46,1.15,8800.,(.68,.85,1.)),
        ("ScoutServiceSoftbox",(28.0,17.05,1.43),(27.49,18.8,.36),.85,.71,5800.,(1.,.85,.68)),
        ("ForkFill",(47.2,18.7,1.62),(46.35,20.5,.42),.96,.56,2100.,(.79,.89,1.)),
        ("PackingBoard",(44.80,24.35,1.94),(43.97,24.85,1.20),.58,.065,7200.,(1.,.83,.61)),
        ("PalletSideWindow",(43.94,18.55,1.58),(46.45,20.55,.45),1.55,1.11,8200.,(1.,.82,.60)),
        ("ScoutSideWindow",(29.28,20.0,1.74),(27.45,18.85,.40),1.22,.86,7400.,(.71,.84,1.)),
        ("CarrierDoorKey",(44.05,.80,1.48),(42.69,1.48,.43),1.72,.47,5200.,(1.,.90,.76)),
        ("CarrierDoorRim",(41.26,2.28,1.58),(42.54,1.50,.46),.47,1.13,8200.,(.71,.87,1.)),
        ("DoorApronBounce",(42.12,-.69,1.26),(42.68,1.52,.28),2.75,1.30,9400.,(.90,.95,1.)),
        ("ShippingHighWindow",(45.8,3.55,3.2),(40.1,3.6,1.08),2.60,1.5,10400.,(.93,.96,1.)),
        ("ShippingStockFill",(40.2,2.35,3.12),(39.72,5.15,1.34),2.55,1.20,6750.,(1.,.94,.83))):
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
            "shift":{"eye_m":[44.88,18.58,.60],"aim_m":[46.57,20.66,.515],"focal_mm":29.0,"equipment":"forklift_d"},
            "carrier":{"eye_m":[44.91,.29,.66],"aim_m":[42.57,1.51,.405],"focal_mm":39.5,"equipment":"carrier_f"},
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
        originals=survey_finishes(stage,cache,m,np);workshop,canvas_maps=workshop_materials(stage,cache,m,np)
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
                    machine_texture_sha256=originals,workshop_textures=workshop,carrier_canvas_normals=canvas_maps,
                    plywood_source_sha256=sha(ROOT/"assets/factory-optics/plywood_diff_1k.jpg"),
                    source_sha256_lf={s:sha(ROOT/s,True) for s in SOURCES},
                    gpu=subprocess.check_output(["nvidia-smi","--id=0","--query-gpu=name,driver_version,memory.total",
                                                  "--format=csv,noheader"],text=True).strip())
        output.update({k:m[k] for k in ("equipment","portal_rays","registration","site_sha256","inventory_sha256","shipping_poses")})
        (a.out/"camera.json").write_text(json.dumps(output,indent=2,allow_nan=False)+"\n",encoding="utf8",newline="\n")
        rgb.detach([product]);product.destroy()
    except BaseException:
        traceback.print_exc();raise
    finally:app.close()

def verify(folder):
    from isaac_bridge.square_optical_provenance import registered_page,source_matches
    r=read(folder/"camera.json");registration(r)
    require(r["dimensions"]==[3840,2160] and r["settings"]["pathtracing/totalSpp"]==256 and
            r["optical_physics_steps"]==0 and r["mode"]=="REGISTERED LAYOUT" and
            registered_page(folder/"camera.json",sha(ROOT/"submission/Factory-Square.html")),"Different square page or capture settings")
    require(set(SOURCES)==set(r["source_sha256_lf"]) and all(source_matches(s,r["source_sha256_lf"][s]) for s in SOURCES) and
            all(sha(ROOT/s)==h for s,h in r["texture_sha256"].items()),"Source or texture digest mismatch")
    original=ROOT/"results/endurance-v2/mixed-floor/poses.json.gz"
    journal=read(original)
    optical=ROOT/"results/endurance-review/mixed-floor/orbit/scene.json.gz"
    images=read(optical)["images"];maps=r["machine_texture_sha256"]
    require(len(maps)==5 and all(hashlib.sha256(base64.b64decode(images[k])).hexdigest()==v
                                 for k,v in maps.items()),"Changed original machine finishes")
    require(set(r["workshop_textures"])=={"timber","fibre"} and
            r["plywood_source_sha256"]==sha(ROOT/"assets/factory-optics/plywood_diff_1k.jpg"),"Pallet coating sources differ")
    require(len({(v["sha256"],*v["normal_scale"]) for v in r["carrier_canvas_normals"].values()})>=3,
            "Missing carrier material normal responses")
    shipping=ROOT/"results/endurance-v2/shipping-door/nominal"
    poses=read(shipping/"poses.json.gz");frame=next(v for v in poses["frames"] if v["tick"]==528)
    row=next(v for v in csv.DictReader((shipping/"trace.csv").read_text().splitlines()) if int(v["tick"])==528)
    require(row["phase"]=="CROSS" and float(row["leaf_bottom_m"])>float(row["vehicle_top_m"]),"Carrier outside the permitted passage")
    coords=r["shipping_poses"]
    require(set(coords)==set(poses["link_order"]["rover"]),"Incomplete carrier pose")
    for link,original_pose in zip(poses["link_order"]["rover"],frame["poses"]["rover"]):
        p=coords[link];q=original_pose
        require(max(abs(a-b) for a,b in zip(p[:3],q[:3]))<1e-8 and
                abs(1.-abs(sum(a*b for a,b in zip(p[3:],q[3:]))))<1e-8,"Carrier link moved: "+link)
    require(set(r["views"])=={"square","court","scout","shift","carrier"},"Expected five photographs")
    for name in ("square","court","scout","shift","carrier"):
        view=r["views"][name];photo=folder/(name+".jpg")
        require(sha(photo)==view["sha256"] and jpeg_dimensions(photo)==tuple(view["dimensions"])==(3840,2160),"Changed "+name+" shutter")
        if name!="square":
            key={"court":"forklift_d","scout":"scout_c","shift":"forklift_d","carrier":"carrier_f"}[name]
            require(view["equipment"]==key and view["placement_state"]==r["equipment"][key]["state"] and
                    view["source"]==r["equipment"][key]["source"],"Unregistered subject in "+name)
            source=view["source"]
            if name=="carrier":
                require(source=={"run_id":poses["run_id"],"tick":528,"time_s":frame["time_s"],"poses_sha256":sha(shipping/"poses.json.gz"),
                                 "native_sha256":sha(shipping/"native.json"),"wire_sha256":sha(shipping/"wire.json.gz")},"Invalid native shutter identity")
            else:
                require(source["run_id"]==journal["run_id"] and source["poses_sha256"]==sha(original) and
                        source["optical_sha256"]==sha(optical) and
                        any(f["tick"]==source["tick"] and f["time_s"]==source["time_s"] for f in journal["frames"]),
                        "Machine photograph has no matching physical source")
            low,high=view["equipment_bounds_uv"]
            require(min(low)>.02 and max(high)<.98 and max(b-a for a,b in zip(low,high))>.45,"Machine framing in "+name)
    low,high=r["views"]["square"]["registered_bounds_uv"]
    require(min(low)>.035 and max(high)<.965,"Full site outside shutter")
    print("PASS 5 native 4K studio photographs, 9 carrier pose joins at tick 528, mixed-floor machine source, 8 locations and 162 clear portal rays")

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--scene",type=Path,default=ROOT/"build/square-rtx/final-model.json.gz")
    p.add_argument("--out",type=Path,default=ARCHIVE);g=p.add_mutually_exclusive_group();g.add_argument("--preview",action="store_true");g.add_argument("--check",action="store_true");a=p.parse_args()
    if a.preview and a.out==ARCHIVE:p.error("Use a separate build directory for preview shutters.")
    if a.check:verify(a.out)
    else:produce(a)
