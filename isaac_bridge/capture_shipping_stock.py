"""Photograph the two surveyed Shipping F stock racks and their original printed carton faces."""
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
from isaac_bridge.capture_square_factory import decode, lighting, read, registration, require, sha, survey_finishes, workshop_materials
from isaac_bridge.check_endurance_media import jpeg_dimensions

OUT = ROOT / "results/endurance-review/factory-square/shipping-stock-optics"
SITE = ROOT / "sim/shipping_f.json"
BASE = ROOT / "build/square-drive/integrated4241f4.json.gz"
STOCK = ROOT / "build/shipping-stock-optics/stock.json.gz"
PAGE = ROOT / "submission/Factory-Square.html"
LENSES = {
    "rack": ([43.62,1.48,1.87],[47.77,7.18,1.76],25.2),
    "oblique": ([43.28,2.68,1.69],[47.20,7.27,1.68],25.0),
}
SOURCES = ("isaac_bridge/capture_shipping_stock.py","isaac_bridge/shipping_stock_picks.py","isaac_bridge/export_shipping_stock.mjs",
           "isaac_bridge/export_square_factory_stage.mjs","isaac_bridge/capture_square_factory.py",
           "isaac_bridge/capture_mobile_battery.py","operator_ui/shipping_rack_source.py",
           "operator_ui/static/fleet_rack_geometry.js","operator_ui/static/fleet_carton_finish.js",
           "operator_ui/static/shipping_f_optics.js")

def check_slots(slots):
    fixtures=[f for f in read(SITE)["fixtures"] if f["kind"]=="rack"]
    require(len(slots)==30,"Expected two full three-tier racks")
    for i,slot in enumerate(slots):
        r=i//15;level=i%15//5+1;bay=i%5+1;f=fixtures[r];z=(.341,1.511,2.711)[level-1];height=.49 if bay%2 else .59
        xyz=[f["center_xy_m"][0]+(bay-3)*.81,f["center_xy_m"][1]-.14,z+height/2]
        require(slot["id"]==f"F-N{r+1}-L{level}-B{bay}" and slot["rack_id"]==f["id"]
                and max(abs(a-b) for a,b in zip(xyz,slot["center_xyz_m"]))<.00001
                and max(abs(a-b) for a,b in zip([.68,.79,height],slot["size_m"]))<.00001
                and [p["material"] for p in slot["parts"]]==["kraft","timber","label"],"Misregistered carton")

def add_prints(m,stock,np):
    for p in stock["pieces"]:
        require(len(p["positions"])==len(p["normals"]) and len(p["positions"])*2==len(p["uv"])*3,"Print UVs changed")
        g=len(m["geometry"]);mat=len(m["materials"])
        m["geometry"].append(dict(p=np.asarray(p["positions"]),n=np.asarray(p["normals"]),uv=p["uv"],i=None))
        m["materials"].append(dict(name=p["name"],color=[1,1,1],rough=p["roughness"],metal=0,emission=[0,0,0],map=p["texture"]))
        m["instances"].append(["hall",g,mat,p["matrix"]])

def rack_finish(stage):
    from pxr import Gf,Sdf,UsdGeom,UsdLux
    from isaac_bridge.finish import bar,bind,block,material
    steel=material(stage,"StockGalvanized",(.24,.27,.28),.30,.76)
    # Side-frame diagonals and rear ties stay outside the open pick faces.
    for j,f in enumerate(f for f in read(SITE)["fixtures"] if f["kind"]=="rack"):
        x,y=f["center_xy_m"];w,d,h=f["size_m"]
        for u in (-1,1):
            xx=x+u*(w/2-.054)
            for t,z in enumerate((.240,1.410,2.610)):
                yy=y-d/2-.001
                suffix=f"{j}_{u+1}_{t}"
                block(stage,f"/World/StockBracing/Connector{suffix}",(xx,yy,z),(.102,.018,.156),steel)
                for side in (-1,1):
                    head=UsdGeom.Cylinder.Define(stage,f"/World/StockBracing/Bolt{suffix}_{side+1}")
                    head.CreateRadiusAttr(.012);head.CreateHeightAttr(.009);head.CreateAxisAttr("Y")
                    head.AddTranslateOp().Set(Gf.Vec3d(xx,yy-.012,z+side*.048));bind(head.GetPrim(),steel)
            for k in range(3):
                yy=y+(-1)**k*(d/2-.044)
                bar(stage,f"/World/StockBracing/Side{j}_{u+1}_{k}",(xx,yy,.19+k*1.10),(xx,2*y-yy,1.26+k*1.10),.038,.028,steel)
        for k in range(2):
            z=.23+k*1.68
            for u in (-1,1):
                bar(stage,f"/World/StockBracing/Back{j}_{k}_{u+1}",(x+u*(w/2-.06),y+d/2-.026,z),
                    (x,y+d/2-.026,z+1.55),.024,.023,steel)
    up=Gf.Vec3d(0,0,1)
    for name,eye,aim,w,h,level,color in (
            ("Clerestory",(44.2,4.0,4.82),(48.,7.4,1.28),3.80,1.50,3400,(1.,.92,.79)),
            ("LongFill",(49.9,2.0,2.91),(50.3,7.39,1.58),4.4,1.32,2000,(.78,.89,1.)),
            ("EastRim",(54.0,6.05,3.70),(51.,7.4,1.3),1.35,1.0,1750,(1.,.91,.78))):
        lamp=UsdLux.RectLight.Define(stage,"/World/StockLights/"+name)
        lamp.CreateIntensityAttr(level);lamp.CreateColorAttr(color);lamp.CreateWidthAttr(w);lamp.CreateHeightAttr(h)
        lamp.GetPrim().CreateAttribute("visibleInPrimaryRay",Sdf.ValueTypeNames.Bool).Set(False)
        lamp.AddTransformOp().Set(Gf.Matrix4d().SetLookAt(Gf.Vec3d(*eye),Gf.Vec3d(*aim),up).GetInverse())

def timber_finish(stage,cache,model,np):
    from PIL import Image
    from pxr import UsdGeom,UsdShade,Vt
    from isaac_bridge.finish import LOOKS
    from isaac_bridge.factory_studio_finishes import texture_input
    from isaac_bridge.scout_material_studio import normal_input
    photo=ROOT/"assets/factory-optics/plywood_diff_1k.jpg"
    grain=np.asarray(Image.open(photo).convert("L"),dtype="float32")/255
    centered=grain-grain.mean()
    response=np.stack([np.clip(k+centered*.65,0,1) for k in (.65,.51,.365)],axis=2)
    dx=(np.roll(grain,-1,axis=1)-np.roll(grain,1,axis=1))*.47
    dy=(np.roll(grain,-1,axis=0)-np.roll(grain,1,axis=0))*.47
    normal=np.stack((-dx,dy,np.ones_like(dx)),axis=2);normal/=np.linalg.norm(normal,axis=2)[:,:,None]
    for suffix,values in (("color",response),("rough",np.clip(.63-centered*.22,.44,.77)),("normal",normal*.5+.5)):
        Image.fromarray(np.round(values*255).astype("uint8")).save(cache/("stock-ply-"+suffix+".png"))
    matched=0
    for i,description in enumerate(model["materials"]):
        if description["name"]!="Shipping / timber":continue
        mat=UsdShade.Material.Get(stage,f"{LOOKS}/M{i:03d}");shader=UsdShade.Shader.Get(stage,mat.GetPath().AppendChild("Surface"))
        me=UsdGeom.Mesh.Get(stage,f"/World/Hall/Material_{i:03d}");p=np.asarray(me.GetPointsAttr().Get())
        n=np.asarray(me.GetNormalsAttr().Get());axes=np.argmax(np.abs(n),axis=1);uv=np.empty((len(p),2),dtype=np.float32)
        for axis,basis in enumerate(((1,2),(0,2),(0,1))):
            pick=axes==axis;uv[pick]=p[pick][:,basis]/[1.5,.92]
        UsdGeom.PrimvarsAPI(me).GetPrimvar("st").Set(Vt.Vec2fArray.FromNumpy(uv))
        texture_input(stage,mat,shader,"diffuseColor",cache/"stock-ply-color.png",True)
        texture_input(stage,mat,shader,"roughness",cache/"stock-ply-rough.png")
        normal_input(mat,stage,shader,cache/"stock-ply-normal.png");matched+=1
    require(matched>0,"Could not locate actual Shipping timber")
    return sha(photo)

def capture(a):
    from isaacsim import SimulationApp
    import numpy as np
    m=read(a.stage);stock=read(a.stock);site,_=registration(m)
    require(m["source_page_sha256"]==stock["source_page_sha256"]==sha(PAGE),"Different optical layout")
    require(stock["artwork_sha256_lf"]==sha(ROOT/"operator_ui/static/fleet_carton_finish.js",True),"Printed artwork changed since export")
    check_slots(stock["slots"]);decode(m,np);add_prints(m,stock,np)
    if a.out.exists():raise FileExistsError("Choose a new output directory")
    a.out.mkdir(parents=True)
    app=SimulationApp(dict(headless=True,width=640,height=360,disable_viewport_updates=True,renderer="PathTracing",multi_gpu=False,fast_shutdown=False))
    try:
        import carb,omni.replicator.core as rep,omni.timeline,omni.usd
        from pxr import Gf,Usd,UsdGeom
        from PIL import Image
        from isaacsim.core.version import get_version
        from isaac_bridge.capture_mobile_battery import world
        ctx=omni.usd.get_context();ctx.new_stage();stage=ctx.get_stage()
        cache=a.stock.resolve().parent/"stock-textures"
        built=world(stage,cache,m,{},{'poses':{}});survey_finishes(stage,cache,m,np);workshop_materials(stage,cache,m,np)
        timber=timber_finish(stage,cache,m,np);lighting(stage,site);rack_finish(stage)
        timeline=omni.timeline.get_timeline_interface();timeline.pause();timeline.commit();rep.orchestrator.set_capture_on_play(False)
        dim=(1280,720) if a.preview else (3840,2160);spp=32 if a.preview else 256
        settings={"rendermode":"PathTracing","post/tonemap/op":4,"post/tonemap/filmIso":200.,
            "post/tonemap/whitepoint":6150.,"post/dof/enabled":False,"post/motionblur/enabled":False,"post/aa/op":0,
            "pathtracing/totalSpp":spp,"pathtracing/spp":8,"pathtracing/maxBounces":7,"pathtracing/optixDenoiser/enabled":True}
        cfg=carb.settings.get_settings()
        for k,v in settings.items():cfg.set("/rtx/"+k,v)
        cam=UsdGeom.Camera.Define(stage,"/World/StockCamera");xf=cam.AddTransformOp()
        cam.CreateHorizontalApertureAttr(36.);cam.CreateVerticalApertureAttr(20.25);cam.CreateClippingRangeAttr((.04,180.))
        product=rep.create.render_product(str(cam.GetPath()),dim);rgb=rep.AnnotatorRegistry.get_annotator("rgb");rgb.attach([product])
        depth=rep.AnnotatorRegistry.get_annotator("distance_to_image_plane");depth.attach([product])
        views={}
        for key in (list(LENSES) if a.preview else [a.lens]):
            eye,aim,focal=LENSES[key];matrix=Gf.Matrix4d().SetLookAt(Gf.Vec3d(*eye),Gf.Vec3d(*aim),Gf.Vec3d(0,0,1)).GetInverse()
            xf.Set(matrix);cam.CreateFocalLengthAttr(focal)
            fr=cam.GetCamera(Usd.TimeCode.Default()).frustum
            projection=np.asarray(fr.ComputeViewMatrix())@np.asarray(fr.ComputeProjectionMatrix())
            projected={}
            for s in stock["slots"]:
                xyz=np.asarray(s["center_xyz_m"]);half=np.asarray(s["size_m"])/2
                c=np.array([[*p,1.] for p in itertools.product(*zip(xyz-half,xyz+half))])@projection
                uv=.5+(c[:,:2]/c[:,3,None])*[.5,-.5]
                projected[s["id"]]=[uv.min(0).round(6).tolist(),uv.max(0).round(6).tolist()]
            for _ in range(24):app.update()
            rep.orchestrator.step(rt_subframes=6,delta_time=0,wait_for_render=True)
            begin=time.perf_counter();rep.orchestrator.step(rt_subframes=spp//8,delta_time=0,wait_for_render=True)
            px=np.ascontiguousarray(rgb.get_data()[:,:,:3]);sample=px[::6,::6].astype("float32")
            require(px.shape==(dim[1],dim[0],3) and 20<sample.mean()<220 and sample.std()>18 and not timeline.is_playing(),"Invalid shutter")
            photo=a.out/(key+".jpg");Image.fromarray(px).save(photo,quality=96,subsampling=0)
            from isaac_bridge.shipping_stock_picks import photographic_picks
            measured=np.asarray(depth.get_data()).reshape(dim[1],dim[0])
            measured=np.where(np.isfinite(measured)&(measured>0)&(measured<65.534),measured,0.)
            packed=np.rint(measured*1000).astype("<u2");dep=a.out/(key+"-depth.u16.gz")
            dep.write_bytes(gzip.compress(packed.tobytes(),compresslevel=6,mtime=0))
            picks=photographic_picks(np,stock["slots"],np.asarray(matrix),projection,focal,dim,packed)
            picks.update(image_sha256=sha(photo),depth_file=dep.name,depth_sha256=sha(dep))
            pickfile=a.out/("picks.json" if key=="rack" else key+"-picks.json")
            pickfile.write_text(json.dumps(picks,indent=2,allow_nan=False)+"\n",encoding="utf8",newline="\n")
            views[key]=dict(file=photo.name,sha256=sha(photo),dimensions=list(dim),eye_m=eye,aim_m=aim,focal_mm=focal,aperture_mm=[36,20.25],
                camera_matrix_world=np.asarray(matrix).tolist(),world_to_clip=projection.tolist(),picks_file=pickfile.name,picks_sha256=sha(pickfile),
                slot_bounds_uv=projected,rgb_mean=sample.mean((0,1)).tolist(),
                rgb_std=float(sample.std()),render_wall_s=round(time.perf_counter()-begin,3))
            print("WROTE",photo,views[key]["rgb_mean"],flush=True)
        driver=subprocess.check_output(["nvidia-smi","--id=0","--query-gpu=name,driver_version,memory.total","--format=csv,noheader"],text=True).strip()
        result=dict(schema="loadwise-shipping-stock-photography/1",scope="Static Shipping F stock; the carton IDs describe browser inventory.",
            optical_physics_steps=0,renderer=cfg.get_as_string("/rtx/rendermode"),isaac_version=list(get_version()),device=driver,settings=settings,views=views,
            slots=stock["slots"],source_page_sha256=sha(PAGE),survey_sha256=sha(SITE),base_scene_sha256=sha(a.stage),stock_export_sha256=sha(a.stock),
            source_sha256_lf={p:sha(ROOT/p,True) for p in SOURCES},optical_instances=built["instances"],triangles=built["triangles"],
            original_asset_sha256=built["texture_sha256"],shipping_plywood_sha256=timber,print_atlases_sha256={p["name"]:hashlib.sha256(base64.b64decode(p["texture"])).hexdigest() for p in stock["pieces"]})
        (a.out/"camera.json").write_text(json.dumps(result,indent=2,allow_nan=False)+"\n",encoding="utf8",newline="\n")
        depth.detach([product]);rgb.detach([product]);product.destroy()
    except BaseException:
        traceback.print_exc();raise
    finally:app.close()

def verify(folder):
    r=read(folder/"camera.json");check_slots(r["slots"])
    require(r["schema"]=="loadwise-shipping-stock-photography/1" and r["source_page_sha256"]==sha(PAGE) and r["survey_sha256"]==sha(SITE)
            and r["source_sha256_lf"]=={p:sha(ROOT/p,True) for p in SOURCES} and r["settings"]["pathtracing/totalSpp"]==256
            and r["renderer"]==r["settings"]["rendermode"]=="PathTracing" and r["isaac_version"][0].startswith("6.2.")
            and "RTX" in r["device"] and r["optical_physics_steps"]==0,"Optical provenance differs")
    for k,v in r["views"].items():
        p=folder/v["file"];require(v["file"]==k+".jpg" and sha(p)==v["sha256"] and list(jpeg_dimensions(p))==v["dimensions"]==[3840,2160]
            and (v["eye_m"],v["aim_m"],v["focal_mm"])==LENSES[k] and len(v["slot_bounds_uv"])==30,"Shutter or projected stock identities differ")
        from isaac_bridge.shipping_stock_picks import verify_picks
        verify_picks(folder,v,r["slots"])
    print("PASS two registered racks / 30 stock cartons / four original print atlases / native 4K",r["device"])

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--stage",type=Path,default=BASE);p.add_argument("--stock",type=Path,default=STOCK)
    p.add_argument("--out",type=Path,default=OUT);p.add_argument("--lens",choices=list(LENSES),default="rack");p.add_argument("--preview",action="store_true");p.add_argument("--check",action="store_true")
    args=p.parse_args();verify(args.out) if args.check else capture(args)
