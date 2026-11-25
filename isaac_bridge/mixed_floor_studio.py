"""Compose the three industrial machines at one measured factory time in a portable USD stage."""
import base64
import gzip
import hashlib
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
TRIAL=ROOT/"results/endurance-v2/mixed-floor"
OPTICS=ROOT/"results/endurance-review/mixed-floor"
FORK="results/lift-height-review/fork-skin-07.json.gz"
SCOUT="results/shoulder-transfer/service-finish/mechanism.json.gz"
NAMES={"rover":"forklift","pallet":"pallet","carrier":"endurance","balance_scout":"scout"}
PATHS={"rover":"/World/Machines/Forklift/Links","pallet":"/World/Machines/Pallet/Links",
       "carrier":"/World/Machines/Endurance/Carrier_a/Rover","balance_scout":"/World/Machines/Scout/Rig"}
CODE=("isaac_bridge/mixed_floor_studio.py","isaac_bridge/forklift_casting.py","isaac_bridge/capture_mixed_floor.py",
      "isaac_bridge/studio_atlas.py","isaac_bridge/capture_scout_grip.py","isaac_bridge/scout_material_studio.py",
      "isaac_bridge/endurance_vehicle.py","isaac_bridge/carrier_bodywork.py","isaac_bridge/working_hall_vehicles.py",
      "isaac_bridge/product_motion.py","isaac_bridge/factory_survey_mesh.py","isaac_bridge/industrial_vehicle.py","isaac_bridge/finish.py")


def sha(p,lf=False):
    b=Path(p).read_bytes()
    return hashlib.sha256(b.replace(b"\r\n",b"\n") if lf else b).hexdigest()


def read(p):
    return json.loads(gzip.decompress(p.read_bytes()) if p.suffix==".gz" else p.read_bytes())


def link_paths(order):
    return {model:{n:prefix+"/"+n for n in order[model]} for model,prefix in PATHS.items()}


def read_trial(trial=TRIAL):
    trial=Path(trial);poses=read(trial/"poses.json.gz");mission=read(trial/"trial.json");audit=read(trial/"report.json")
    if len({poses["run_id"],mission["run_id"],audit["run_id"]})!=1 or audit.get("status")!="PASS":
        raise ValueError("Require the independently accepted three-vehicle physical trial")
    if (set(poses["link_order"])!=set(PATHS) or sum(map(len,poses["link_order"].values()))!=34
            or audit["world_poses"]!=34*len(poses["frames"]) or sha(trial/"trial.json")!=audit["trial_sha256"]):
        raise ValueError("Unexpected machine cohort")
    names=sorted(set(mission["files"])|{"plan.json","report.json","trial.json","native-session/native.json","native-session/interactions.jsonl.gz"})
    files={name:sha(trial/name) for name in names}
    if any(files[n]!=v for n,v in mission["files"].items()):raise ValueError("Physical archive hashes differ")
    return poses,mission,audit,files


def set_poses(stage,paths,frame):
    import numpy as np
    from pxr import Gf,Usd,UsdGeom
    from isaac_bridge.product_motion import rigid
    worst=0.;summary={}
    for model,links in paths.items():
        raw=frame["poses"][model]
        for (name,p),pose in zip(links.items(),raw,strict=True):
            q=np.asarray(pose[3:]);length=np.linalg.norm(q)
            if not np.isfinite(pose).all() or abs(length-1)>1e-5:raise ValueError("Invalid physical pose")
            xf=UsdGeom.Xformable(stage.GetPrimAtPath(p));ops=xf.GetOrderedXformOps()
            op=(ops[0] if len(ops)==1 and ops[0].GetOpName()=="xformOp:transform:sample" else None)
            if op is None:xf.ClearXformOpOrder();op=xf.AddTransformOp(opSuffix="sample")
            op.Set(Gf.Matrix4d(*rigid([*pose[:3],*(q/length)]).ravel().tolist()))
            actual=np.asarray(xf.ComputeLocalToWorldTransform(Usd.TimeCode.Default()))
            worst=max(worst,float(np.max(abs(actual-rigid(pose)))))
        primary={"rover":"base","carrier":"base","balance_scout":"body","pallet":"load"}[model]
        base=raw[list(links).index(primary)]
        summary[NAMES[model]]={"model":model,"base_link":primary,"base_xyz_m":base[:3],"link_count":len(links)}
    if worst>1e-7:raise ValueError("Recorded world transform changed")
    return summary,worst


def forklift(stage,tmp,paths):
    import numpy as np
    from pxr import Sdf,UsdGeom
    from isaac_bridge.studio_atlas import make_meshes,presentation_hash
    from isaac_bridge.product_motion import rigid
    from isaac_bridge.forklift_casting import dress
    skin=read(ROOT/FORK);atlas=read(ROOT/"results/vehicle-atlas/atlas.json")
    archive=next(i for i in atlas["shots"] if i["index"]==7)
    if presentation_hash(skin)!=archive["presentation_sha256"]:raise ValueError("Unrecognised forklift mesh")
    original=read(ROOT/"results"/skin["directory"]/"poses.json.gz")
    origin=min(original["frames"],key=lambda f:abs(f["time_s"]-skin["time"]))
    library=read(ROOT/"operator_ui/static/studio-assets.json.gz")
    for k in ("epoxy-srgb","epoxy-normal","epoxy-roughness","plate","consignment"):
        (tmp/(k+".png")).write_bytes(base64.b64decode(library["textures"][k].split(",",1)[1]))
    for p in [*paths["rover"].values(),*paths["pallet"].values()]:UsdGeom.Xform.Define(stage,p)
    old=[]
    for n,p in zip(original["link_order"],origin["poses"],strict=True):
        root=paths["pallet" if n=="load" else "rover"][n]
        inv=np.linalg.inv(rigid(p));items=[{**i,"matrix":(np.asarray(i["matrix"]).reshape(4,4)@inv).ravel().tolist()}
                                          for i in skin["instances"] if i.get("link")==n]
        make_meshes(stage,{**skin,"instances":items},tmp)
        target=root+("/Heritage" if n in ("base","fork") else "/Product")
        edit=Sdf.BatchNamespaceEdit();edit.Add("/World/Frame",target)
        if not stage.GetRootLayer().Apply(edit):raise ValueError("Cannot mount archived forklift "+n)
        UsdGeom.Xform.Define(stage,target)
        if n in ("base","fork"):old.append(target)
    looks=dress(stage,paths["rover"])
    new=[paths["rover"][k]+"/"+n for k,n in (("base","CounterbalancedDrive"),("mast_assembly","PrecisionMast"),("fork","Carriage"))]
    for tag in ("fl","fr","rl","rr"):
        new.extend([paths["rover"]["knuckle_"+tag]+"/CastSteering",paths["rover"]["wheel_"+tag]+"/Keeper"])
    for p in new:UsdGeom.Xform.Define(stage,p)
    record={"old":old,"new":new,"design":looks,"legacy_skin_sha256":sha(ROOT/FORK)}
    forklift_revision(stage,{"forklift":record},False)
    return record


def scout(stage,tmp,paths):
    from pxr import Usd,UsdGeom
    from isaac_bridge.capture_scout_grip import assemble
    from isaac_bridge.scout_material_studio import bind_finish
    asset=read(ROOT/SCOUT);physical=set(paths["balance_scout"])
    asset["instances"]=[o for o in asset["instances"] if o["link"] in physical]
    if {o["link"] for o in asset["instances"]}!=physical:raise ValueError("Incomplete industrial Scout rig")
    sub=Usd.Stage.CreateInMemory();assemble(sub,asset,tmp,physical,{"eye_m":[1.5,-1.,.9],"target_m":[0,0,.4],"focal_length_mm":38.})
    fs=ROOT/"assets/factory-optics/rover-finish-v1";recipe=read(fs/"materials.json")
    recipe["bindings"]={"charcoal":"rubber","pivot5":"rubber","rim":"brushed","silver":"brushed","iron":"powder",
                        "powder":"powder",**asset["material_families"]}
    bind_finish(sub,asset,recipe,fs,ROOT)
    for prim in list(sub.GetDefaultPrim().GetChildren()):
        if prim.GetName() not in ("Rig","GuardianFinish"):sub.RemovePrim(prim.GetPath())
    dest=tmp/"scout.usdc";sub.GetRootLayer().Export(str(dest))
    UsdGeom.Xform.Define(stage,"/World/Machines/Scout").GetPrim().GetReferences().AddReference(str(dest),"/World")
    return {"source":SCOUT,"sha256":sha(ROOT/SCOUT),"links":sorted(physical)}


def endurance(stage,tmp):
    from pxr import UsdGeom
    from isaac_bridge.endurance_vehicle import stage_for_profile
    from isaac_bridge.working_hall_vehicles import finish_carrier
    from isaac_bridge.carrier_bodywork import fit_front_module
    p=PATHS["carrier"].removesuffix("/Rover");sub=stage_for_profile("low_centered")
    asset=tmp/"endurance.usdc";sub.GetRootLayer().Export(str(asset))
    UsdGeom.Xform.Define(stage,p).GetPrim().GetReferences().AddReference(str(asset),"/World")
    return {"service":finish_carrier(stage,p,"low_centered","a",ROOT/"assets"),"front":fit_front_module(stage,p)}


def factory(stage,tmp):
    from pxr import Gf,UsdGeom,UsdLux
    from isaac_bridge.capture_packing_studio import source,hall
    from isaac_bridge.factory_survey_mesh import geometry_batches
    from isaac_bridge.factory_studio_finishes import machine_lights
    from isaac_bridge.finish import material,block
    model,zone,evidence=source();mats=hall.surface_finishes(stage,model,tmp)
    ivory=next(k for k,v in model["materials"].items() if v["name"]=="ivory")
    mats["annexconcrete::floor"]=mats[ivory+"::floor"]
    show,surfaces=geometry_batches(stage,model,mats);show("hall");hall.lighting(stage);machine_lights(stage,model)
    sweep=material(stage,"MixedRoomInfinity",(.30,.29,.254),.83,0.,(.12,.125,.11))
    block(stage,"/World/Studio/NorthSweep",(9.,37.,10.),(95.,.12,25.),sweep)
    block(stage,"/World/Studio/EastSweep",(48.,8.,10.),(.12,85.,25.),sweep)
    for i,(eye,aim,w,h,intensity,color) in enumerate((
            ((16.15,-2.80,4.9),(15.2,-.8,.5),3.45,1.65,2400.,(.91,.955,1.)),
            ((13.60,2.02,3.34),(15.00,-.63,.49),2.45,1.25,1750.,(1.,.89,.72)),
            ((20.2,4.8,5.6),(18.1,3.4,.55),4.5,1.6,1200.,(.93,.97,1.)))):
        lamp=UsdLux.RectLight.Define(stage,f"/World/Studio/MixedSoftbox{i}")
        lamp.CreateWidthAttr(w);lamp.CreateHeightAttr(h);lamp.CreateIntensityAttr(intensity);lamp.CreateColorAttr(color)
        lamp.AddTransformOp().Set(Gf.Matrix4d().SetLookAt(Gf.Vec3d(*eye),Gf.Vec3d(*aim),Gf.Vec3d(0,0,1)).GetInverse())
    return {"catalog":evidence,"geometry":surfaces}


def author_scene(stage,folder,sample=None,*,trial=TRIAL,construction=None):
    """Author a metre/Z-up USD stage; keep folder for referenced authored materials and prototypes.

    sample is an optional zero-based source frame index. The default uses the last physical
    10.00 s sample, after the raised fork settles. Construction can supply a commissioning recording.
    """
    from pxr import UsdGeom
    folder=Path(folder).resolve();folder.mkdir(parents=True,exist_ok=True)
    stage.SetDefaultPrim(UsdGeom.Xform.Define(stage,"/World").GetPrim())
    UsdGeom.SetStageMetersPerUnit(stage,1.);UsdGeom.SetStageUpAxis(stage,UsdGeom.Tokens.z)
    if construction is None:
        journal,mission,audit,files=read_trial(trial)
        frame=next(f for f in journal["frames"] if abs(f["time_s"]-10.)<1e-8) if sample is None else journal["frames"][sample]
        order=journal["link_order"];ident=mission["run_id"]
    else:order,frame=construction;ident=None;files={}
    paths=link_paths(order)
    environment=factory(stage,folder);fork=forklift(stage,folder,paths);cargo=endurance(stage,folder);robot=scout(stage,folder,paths)
    actors,error=set_poses(stage,paths,frame)
    return {"run_id":ident,"source":Path(trial).resolve().relative_to(ROOT).as_posix(),"tick":frame["tick"],"time_s":frame["time_s"],
            "pose_sha256":hashlib.sha256(json.dumps(frame["poses"],separators=(",",":"),allow_nan=False).encode()).hexdigest(),
            "source_sha256":files,"link_paths":paths,"actors":actors,"max_registration_error":error,"factory":environment,
            "forklift":fork,"endurance":cargo,"scout":robot,"model_source_sha256":{p:sha(ROOT/p) for p in (FORK,SCOUT)},
            "code_sha256_lf":{p:sha(ROOT/p,True) for p in CODE}}


def forklift_revision(stage,receipt,original):
    from pxr import Usd,UsdGeom
    for flag,paths in ((original,receipt["forklift"]["old"]),(not original,receipt["forklift"]["new"])):
        for p in paths:
            root=stage.GetPrimAtPath(p)
            for prim in Usd.PrimRange(root):
                if prim==root or prim.IsA(UsdGeom.Gprim):
                    node=UsdGeom.Imageable(prim)
                    if flag:node.MakeVisible()
                    else:node.MakeInvisible()
