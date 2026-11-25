"""Photograph two measured cargo carriers in a registered, optically dressed factory bay."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from isaac_bridge.capture_factory_pass import LINKS, SOURCES, barriers, load_pass, sha
from isaac_bridge.check_endurance_media import jpeg_dimensions

TRIAL = ROOT / "results/endurance-v2/traffic/rolling-pass"
ARCHIVE = ROOT / "results/endurance-review/passing-bay/media.json"
ASSETS = ROOT / "assets"
HDR = "assets/factory-optics/machine_shop_01_1k.hdr"
UHD = (3840,2160)
CAMERAS = {
    "hall": {"seq":273,"eye_m":[-3.85,-1.81,1.32],"target_m":[.95,.45,1.03],"focal_mm":24.},
    "carriers":{"seq":286,"eye_m":[-2.32,-1.72,.64],"target_m":[.18,-.76,.225],"focal_mm":38.},
}
PRODUCERS = (*SOURCES,"isaac_bridge/capture_factory_pass.py","isaac_bridge/product_motion.py",
             "isaac_bridge/scout_material_studio.py","isaac_bridge/factory_studio_finishes.py",
             "isaac_bridge/working_hall.py","isaac_bridge/working_hall_vehicles.py",
             "isaac_bridge/capture_working_hall.py")


def code_hashes():
    return {key:hashlib.sha256((ROOT/key).read_bytes().replace(b"\r\n",b"\n")).hexdigest() for key in PRODUCERS}


def witness(data, seq):
    trial, native, obs, frames, wire, _, _ = data
    frame = frames[seq-1]
    row = obs[seq-1]
    command = wire[seq-1]["reply"]
    tokens = command.split()
    poses = {name:frame["poses_"+name] for name in ("a","b")}
    if (frame["seq"] != seq or tokens[:4] != ["LWTRAFFIC1","C",trial["run_id"],str(seq)] or
        tokens[-1] != trial["model_sha256"] or tokens[11] != row["reason"] or
        not all(len(poses[n])==len(LINKS) for n in poses)):
        raise ValueError("Physical sample and native traffic command disagree")
    return dict(seq=seq,time_s=frame["time_s"],native_reply=command,reason=row["reason"],
                clearance_m=float(row["clearance_m"]),a_speed_mps=float(row["a_speed_mps"]),
                b_speed_mps=float(row["b_speed_mps"]),a_state=row["a_state"],b_state=row["b_state"],
                pose_sha256=hashlib.sha256(json.dumps(poses,separators=(",",":")).encode()).hexdigest())


def install_lights(stage):
    from pxr import Gf,Sdf,UsdLux
    from isaac_bridge.finish import block,material
    dome=UsdLux.DomeLight.Define(stage,"/World/PlantLighting/FactoryAmbience")
    dome.CreateTextureFileAttr(Sdf.AssetPath((ROOT/HDR).as_posix()))
    dome.CreateTextureFormatAttr("latlong")
    dome.CreateIntensityAttr(115.)
    # Overhead work-light panels and one near-side aisle source place highlights
    # on all eight tyres, the carrier lids, pallet racks and conveyor rollers.
    rows=[
        ("NorthClerestory",(.4,2.9,4.05),(-.1,-.65,.22),4.8,.95,6200.,(.81,.90,1.)),
        ("WestWindow",(-3.9,-3.1,3.10),(.28,-.65,.24),3.20,1.05,8100.,(1.,.91,.79)),
        ("ReceivingTasks",(4.9,1.80,3.54),(5.1,2.56,.43),1.84,1.10,9500.,(1.,.94,.85)),
        ("DriveFill",(1.63,-2.63,1.62),(.15,-.73,.21),1.35,1.05,2500.,(.80,.88,1.)),
    ]
    for name,eye,target,width,height,intensity,color in rows:
        light=UsdLux.RectLight.Define(stage,"/World/PlantLighting/"+name)
        light.CreateWidthAttr(width);light.CreateHeightAttr(height)
        light.CreateIntensityAttr(intensity);light.CreateColorAttr(color)
        light.GetPrim().CreateAttribute("visibleInPrimaryRay",Sdf.ValueTypeNames.Bool).Set(False)
        light.AddTransformOp().Set(Gf.Matrix4d().SetLookAt(Gf.Vec3d(*eye),Gf.Vec3d(*target),Gf.Vec3d(0,0,1)).GetInverse())
    # The open south clerestory admits a directional beam. Its frames and
    # transoms cast optically traced shadows onto the floor of the real lane.
    section="/World/PlantLighting/SouthClerestory"
    frames=material(stage,"SouthClerestorySteel",(.09,.118,.118),.48,.53)
    for i in range(15):
        block(stage,section+f"/Mullion{i}",(-9.1+i*1.3,-5.36,3.07),(.067,.089,3.64),frames)
    for i,z in enumerate((1.29,2.83,4.82)):
        block(stage,section+f"/Transom{i}",(0,-5.36,z),(18.31,.09,.071),frames)
    # Deck over the receiving door closes the distant eye line behind the
    # trusses. The clerestory and the open southern bays still admit side light.
    roof=material(stage,"RoofDeckUnderside",(.35,.38,.36),.61,.22)
    block(stage,"/World/PlantLighting/ReceivingRoof/Deck",(7.15,0.,5.66),(6.64,11.25,.055),roof)
    for i in range(23):
        block(stage,f"/World/PlantLighting/ReceivingRoof/StandingSeam{i}",(4.+i*.29,0.,5.619),(.028,11.25,.034),roof)
    eye=(-3.25,-5.36,4.0);target=(.3,-.18,0)
    sun=UsdLux.DistantLight.Define(stage,"/World/PlantLighting/LateDay")
    sun.CreateIntensityAttr(870.);sun.CreateAngleAttr(2.2);sun.CreateColorAttr((1.,.92,.80))
    sun.AddTransformOp().Set(Gf.Matrix4d().SetLookAt(Gf.Vec3d(*eye),Gf.Vec3d(*target),Gf.Vec3d(0,0,1)).GetInverse())
    return dict(environment=HDR,environment_intensity=115.,sun=dict(eye_m=eye,target_m=target,intensity=870.,angle_deg=2.2),rectangles=[
        dict(name=name,position_m=eye,target_m=target,width_m=w,height_m=h,intensity=i,color_rgb=c)
        for name,eye,target,w,h,i,c in rows])


def place(stage,rigs,frame):
    import numpy as np
    from pxr import Gf,UsdGeom,Usd
    from isaac_bridge.product_motion import rigid
    error=0.
    for name,links in rigs.items():
        for (loc,ori),pose in zip(links,frame["poses_"+name],strict=True):
            if not all(np.isfinite(pose)) or abs(sum(s*s for s in pose[3:])-1)>.00001:
                raise ValueError("Invalid recorded pose")
            loc.Set(Gf.Vec3d(*pose[:3]));ori.Set(Gf.Quatd(pose[6],Gf.Vec3d(*pose[3:6])))
            measured=UsdGeom.Xformable(loc.GetAttr().GetPrim()).ComputeLocalToWorldTransform(Usd.TimeCode.Default())
            error=max(error,float(np.max(abs(np.asarray(measured)-rigid(pose)))))
    if error>1.e-7:raise ValueError(f"Recorded link readback error {error}")
    return error


def finish_barriers(stage):
    """Seat the six measured guard beams and their joints inside the SDF boundaries."""
    from pxr import Gf,UsdShade
    from isaac_bridge.finish import material,shell
    from isaac_bridge.industrial_vehicle import cylinder
    world=TRIAL/"world.sdf";count=barriers(stage,world)
    paint=UsdShade.Shader.Get(stage,"/World/GuardianFinish/PassRail/Surface")
    paint.GetInput("diffuseColor").Set(Gf.Vec3f(.43,.231,.037));paint.GetInput("roughness").Set(.41)
    zinc=material(stage,"GuardFixingSteel",(.40,.45,.43),.34,.76)
    recess=material(stage,"GuardEdge",(.128,.137,.127),.53,.51)
    for node in ET.parse(world).findall("./world/model"):
        box=node.find("link[@name='barrier']/collision/geometry/box/size")
        if box is None:continue
        x,y,*_=map(float,node.findtext("pose").split());a,b,h=map(float,box.text.split())
        path="/World/ActualBarriers/"+node.get("name");along=a>=b;length=max(a,b);width=min(a,b)
        n=max(2,math.ceil(length/1.22)+1)
        for i in range(n):
            s=(length-.12)*(i/(n-1)-.5);cx=x+(s if along else 0);cy=y+(0 if along else s)
            # Water-shedding post shoes and tied top-rail sleeve run flush
            # along the measured fixed surface; fasteners sit inside its ends.
            shell(stage,path+f"/Shoe{i}",(cx,cy,.102),(.095,.095,.012),.003,zinc)
            for j,delta in enumerate((-.037,.037)):
                cylinder(stage,path+f"/ShoeBolt{i}_{j}",(cx+delta,cy-delta,.109),.006,.006,"Z",zinc)
            d=(.044,width-.001,.059) if along else (width-.001,.044,.059)
            shell(stage,path+f"/BeamSleeve{i}",(cx,cy,h-.036),d,.003,recess)
    return count


def capture(out,preview):
    from isaacsim import SimulationApp
    data=load_pass(TRIAL)
    trial,native,_,frames,_,_,_=data
    sources=code_hashes()
    out.mkdir(parents=True,exist_ok=False)
    app=SimulationApp(dict(headless=True,width=640,height=360,disable_viewport_updates=True,
                           fast_shutdown=False,multi_gpu=False,renderer="PathTracing"))
    try:
        import carb,numpy as np,omni.timeline,omni.usd,omni.replicator.core as rep
        from PIL import Image
        from pxr import Gf,UsdGeom,Usd,UsdShade
        from isaac_bridge.endurance_vehicle import stage_for_profile
        from isaac_bridge.working_hall import build
        from isaac_bridge.working_hall_vehicles import finish_carrier
        with tempfile.TemporaryDirectory(dir=ROOT/"build",prefix="finished-bay-",ignore_cleanup_errors=True) as tmp:
            stage_asset=stage_for_profile(trial["profile"])
            asset=Path(tmp)/"cargo.usdc";stage_asset.GetRootLayer().Export(str(asset))
            ctx=omni.usd.get_context();ctx.new_stage();stage=ctx.get_stage()
            world=UsdGeom.Xform.Define(stage,"/World");stage.SetDefaultPrim(world.GetPrim())
            UsdGeom.SetStageMetersPerUnit(stage,1.);UsdGeom.SetStageUpAxis(stage,UsdGeom.Tokens.z)
            hall=build(stage);lighting=install_lights(stage)
            nbarriers=finish_barriers(stage)
            rigs={};finish={}
            for label in ("a","b"):
                root="/World/Cell/Carrier_"+label
                node=UsdGeom.Xform.Define(stage,root)
                node.GetPrim().GetReferences().AddReference(str(asset),"/World")
                finish[label]=finish_carrier(stage,root,trial["profile"],label,ASSETS)
                if label=="b":
                    for key,rgb in (("Case",(.050,.270,.34)),("DarkOrange",(.017,.103,.134))):
                        shader=UsdShade.Shader.Get(stage,root+"/GuardianFinish/Endurance"+key+"/Surface")
                        shader.GetInput("diffuseColor").Set(Gf.Vec3f(*rgb))
                rigs[label]=[UsdGeom.Xformable(stage.GetPrimAtPath(root+"/Rover/"+link)).GetOrderedXformOps() for link in LINKS]
            clock=omni.timeline.get_timeline_interface();clock.pause();clock.commit()
            rep.orchestrator.set_capture_on_play(False)
            settings={"rendermode":"PathTracing","pathtracing/spp":8,"pathtracing/maxBounces":9,
                      "pathtracing/optixDenoiser/enabled":True,"post/tonemap/op":4,
                      "post/tonemap/filmIso":210.,"post/tonemap/whitepoint":6100.,
                      "post/dof/enabled":False,"post/motionblur/enabled":False,"post/aa/op":0}
            cfg=carb.settings.get_settings()
            for key,value in settings.items():cfg.set("/rtx/"+key,value)
            dim=(1600,900) if preview else UHD
            camera=UsdGeom.Camera.Define(stage,"/World/HallCamera")
            op=camera.AddTransformOp();camera.CreateHorizontalApertureAttr(36.);camera.CreateVerticalApertureAttr(20.25)
            camera.CreateClippingRangeAttr((.025,75))
            product=rep.create.render_product(str(camera.GetPath()),dim)
            annotator=rep.AnnotatorRegistry.get_annotator("rgb");annotator.attach([product])
            photos={}
            for name,view in CAMERAS.items():
                proof=witness(data,view["seq"])
                err=place(stage,rigs,frames[view["seq"]-1])
                look=Gf.Matrix4d().SetLookAt(Gf.Vec3d(*view["eye_m"]),Gf.Vec3d(*view["target_m"]),Gf.Vec3d(0,0,1)).GetInverse()
                op.Set(look);camera.CreateFocalLengthAttr(view["focal_mm"])
                frustum=camera.GetCamera(Usd.TimeCode.Default()).frustum
                proj=np.array(frustum.ComputeViewMatrix())@np.array(frustum.ComputeProjectionMatrix())
                screen={}
                for label in rigs:
                    cache=UsdGeom.BBoxCache(Usd.TimeCode.Default(),["render","default"])
                    rng=cache.ComputeWorldBound(stage.GetPrimAtPath("/World/Cell/Carrier_"+label+"/Rover")).ComputeAlignedRange()
                    p=np.array([list(rng.GetCorner(i))+[1.] for i in range(8)])@proj
                    q=p[:,:2]/p[:,3,None]*[.5,-.5]+.5
                    screen[label]=[q.min(axis=0).tolist(),q.max(axis=0).tolist()]
                    if q.min()<.005 or q.max()>.995:raise ValueError(f"{name} clips {label} at {screen[label]}")
                for _ in range(8):app.update()
                spp=64 if preview else (416 if name=="hall" else 512)
                cfg.set("/rtx/pathtracing/totalSpp",spp);app.update();start=time.perf_counter()
                rep.orchestrator.step(rt_subframes=spp//8,delta_time=0,wait_for_render=True)
                wall=time.perf_counter()-start
                image=np.ascontiguousarray(annotator.get_data()[:,:,:3]);sub=image[::8,::8]
                if image.shape!=(dim[1],dim[0],3) or image.dtype!=np.uint8 or clock.is_playing():
                    raise ValueError(f"Unexpected optical pixel buffer {image.shape} {image.dtype}")
                if not (22<sub.mean()<217 and sub.std()>22):
                    Image.fromarray(image).save(out/(name+"-exposure-diagnostic.jpg"))
                    raise ValueError(f"Photographic readback outside range: mean {sub.mean():.1f}, deviation {sub.std():.1f}")
                dest=out/(name+".jpg");Image.fromarray(image).save(dest,quality=97,subsampling=0)
                photos[name]=dict(**proof,file=dest.name,sha256=sha(dest),width=dim[0],height=dim[1],
                                  camera=dict(**view,world_matrix=np.array(look).tolist(),aperture_mm=36.),
                                  vehicle_screen_bounds=screen,worst_transform_error=err,applied_link_count=sum(map(len,rigs.values())),
                                  samples_setting=spp,render_wall_s=wall,mean_rgb=sub.mean(axis=(0,1)).tolist())
                print("Factory exposure",name,proof["time_s"],round(wall,2),flush=True)
            annotator.detach([product]);product.destroy()
            if not preview:
                paths={n:sha(TRIAL/n) for n in (*trial["files"],"trial.json","receipt.json","exchange.ndjson.gz")}
                assert sources==code_hashes()
                surfaces=set(hall["surface_assets"])|{HDR}
                receipt=dict(**photos,schema="loadwise-working-hall-studio/1",mode="RECORDED REPLAY",run_id=trial["run_id"],
                             model_id=trial["model_id"],model_sha256=trial["model_sha256"],source=TRIAL.relative_to(ROOT).as_posix(),
                             profile=trial["profile"],guest=native["guest_identity"],source_files_sha256=paths,
                             original_media_sha256=sha(ARCHIVE),code_sha256_lf=sources,renderer="Isaac Sim 6.2 PathTracing",
                             native_role="QNX selected lane reservations and speed caps. Gazebo applied steering and wheel effort.",
                             gpu=subprocess.check_output(["nvidia-smi","--id=0","--query-gpu=name,driver_version,memory.total","--format=csv,noheader"],text=True).strip(),
                             plant_optics=hall,carrier_optics=finish,lighting=lighting,settings=settings,barriers=nbarriers,
                             optical_assets_sha256={name:sha(ROOT/name) for name in sorted(surfaces)})
                (out/"camera.json").write_text(json.dumps(receipt,indent=2,allow_nan=False)+"\n",encoding="utf8",newline="\n")
            ctx.close_stage()
    except BaseException:
        import traceback
        traceback.print_exc()
        sys.stderr.flush()
        if "annotator" in locals():
            annotator.detach([product])
            product.destroy()
        if "ctx" in locals():
            ctx.close_stage()
        raise
    finally:app.close()


def verify(folder):
    if not __debug__:raise RuntimeError("Verification requires Python assertions")
    data=load_pass(TRIAL);trial,native,*_=data
    d=json.loads((folder/"camera.json").read_bytes())
    assert d["schema"]=="loadwise-working-hall-studio/1" and d["mode"]=="RECORDED REPLAY"
    assert (d["run_id"],d["model_id"],d["model_sha256"],d["guest"])==(trial["run_id"],trial["model_id"],trial["model_sha256"],native["guest_identity"])
    assert d["source"]==TRIAL.relative_to(ROOT).as_posix() and d["code_sha256_lf"]==code_hashes() and d["barriers"]==6
    assert d["original_media_sha256"]==sha(ARCHIVE) and all(sha(TRIAL/n)==v for n,v in d["source_files_sha256"].items())
    assert set(d["optical_assets_sha256"])==set(d["plant_optics"]["surface_assets"])|{HDR}
    assert all(sha(ROOT/n)==v for n,v in d["optical_assets_sha256"].items())
    surface=ASSETS/"factory-optics/rover-finish-v1/materials.json"
    maps=json.loads(surface.read_bytes())["finishes"]
    assert all(sha(surface.parent/finish[channel]["file"])==finish[channel]["sha256"]
               for finish in maps.values() for channel in ("normal","roughness"))
    for label in ("a","b"):
        rig=d["carrier_optics"][label]
        assert rig["identifier"]==label and rig["model_sha256"]==trial["model_sha256"]
        assert rig["finish_manifest_sha256"]==sha(surface) and rig["moving_links"]==list(LINKS)
        assert rig["tire_radius_m"]==.100 and rig["tire_width_m"]==.066 and rig["cargo_mass_kg"]==30.
    for name,view in CAMERAS.items():
        section=d[name]
        assert all(section[k]==v for k,v in witness(data,view["seq"]).items())
        assert all(section["camera"][k]==v for k,v in view.items())
        assert section["file"]==name+".jpg" and section["sha256"]==sha(folder/section["file"])
        assert (section["width"],section["height"])==jpeg_dimensions(folder/section["file"])==UHD
        assert section["worst_transform_error"]<1e-7 and section["applied_link_count"]==18
        assert all(min(lo)>.005 and max(hi)<.995 for lo,hi in section["vehicle_screen_bounds"].values())
    print(json.dumps(dict(run_id=d["run_id"],shots={n:d[n]["seq"] for n in CAMERAS},registered_links=18,guest=d["guest"],images=UHD)))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    action=parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--output",type=Path);action.add_argument("--verify",type=Path)
    parser.add_argument("--preview",action="store_true")
    args=parser.parse_args()
    if args.verify:verify(args.verify)
    else:capture(args.output,args.preview)
