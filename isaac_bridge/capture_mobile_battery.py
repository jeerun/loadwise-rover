"""One original Isaac RTX still of the registered mobile-battery transfer."""
import argparse
import base64
from collections import defaultdict
import csv
import gzip
import hashlib
import json
from pathlib import Path
import platform
import subprocess
import sys
import time
import traceback

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
TRIAL=ROOT/"results/endurance-v2/mobile-battery/native"
ART=ROOT/"results/endurance-review/mobile-battery/isaac"
ASSETS=ROOT/"assets/factory-optics"
CAMERA={"eye_m":[32.28,-4.91,1.38],"aim_m":[30.732,-3.183,-.050],"focal_mm":41.5,"aperture_mm":[36,20.25]}
CODE=["isaac_bridge/capture_mobile_battery.py","isaac_bridge/export_mobile_stage.mjs","operator_ui/static/mobile_battery_optics.js",
      "operator_ui/static/outbound_hall.js","isaac_bridge/finish.py","isaac_bridge/factory_studio_finishes.py",
      "isaac_bridge/scout_material_studio.py","isaac_bridge/product_motion.py"]


def sha(p,lf=False):
    raw=Path(p).read_bytes()
    return hashlib.sha256(raw.replace(b"\r\n",b"\n") if lf else raw).hexdigest()


def source(tick):
    archive=json.load(gzip.open(TRIAL/"poses.json.gz"))
    sample=next(f for f in archive["frames"] if f["tick"]==tick)
    row=next(v for v in csv.DictReader((TRIAL/"trace.csv").read_text().splitlines()) if int(v["tick"])==tick)
    assert row["action"]=="INSERT" and float(row["time_s"])==sample["time_s"]
    assert json.loads((TRIAL.parent/"native-audit.json").read_bytes())["runs"]["native"]["outcome"]=="COMPLETE"
    return archive["run_id"],archive["link_order"],sample,{k:row[k] for k in ("action","reason","old_surface","new_surface","id_ok","approved_mps")}


def projected(model,order,frame):
    import numpy as np
    from isaac_bridge.product_motion import rigid
    eye=np.array(CAMERA["eye_m"]);forward=np.array(CAMERA["aim_m"])-eye;forward/=np.linalg.norm(forward)
    side=np.cross(forward,(0,0,1));side/=np.linalg.norm(side);up=np.cross(side,forward)
    extents=defaultdict(list)
    for link,geo,_,transform in model["instances"]:
        if link=="hall":continue
        name,bone=link.split("/")
        matrix=np.asarray(transform).reshape(4,4)@rigid(frame["poses"][name][order[name].index(bone)])
        p=np.asarray(model["geometry"][geo]["p"]).reshape(-1,3)@matrix[:3,:3]+matrix[3,:3]-eye
        depth=p@forward
        uv=np.column_stack([.5+(p@side)/depth*CAMERA["focal_mm"]/36,.5-(p@up)/depth*CAMERA["focal_mm"]/20.25])
        extents[name].extend((uv.min(axis=0),uv.max(axis=0)))
    bounds={k:[np.min(v,axis=0).tolist(),np.max(v,axis=0).tolist()] for k,v in extents.items()}
    assert all(min(a)>.025 and max(b)<.975 for a,b in bounds.values()),bounds
    return bounds


def world(stage,cache,model,order,sample):
    import numpy as np
    from PIL import Image
    from pxr import Gf,Sdf,Usd,UsdGeom,UsdLux,UsdShade,Vt
    from isaac_bridge.factory_studio_finishes import texture_input
    from isaac_bridge.finish import material,bind
    from isaac_bridge.product_motion import rigid
    from isaac_bridge.scout_material_studio import normal_input
    cache.mkdir(parents=True,exist_ok=True);stage.SetDefaultPrim(UsdGeom.Xform.Define(stage,"/World").GetPrim())
    UsdGeom.SetStageMetersPerUnit(stage,1.);UsdGeom.SetStageUpAxis(stage,UsdGeom.Tokens.z)
    # The optical donor geometry is local to each actual solver link.
    mats=[];kinds={};files=set();names=[];measure={}
    for i,v in enumerate(model["materials"]):
        name=v["name"].lower();img=v["map"];key=f"M{i:03d}"
        m=material(stage,key,tuple(v["color"]),v["rough"],v["metal"],tuple(v["emission"]))
        shader=UsdShade.Shader.Get(stage,m.GetPath().AppendChild("Surface"))
        if img=="concrete":
            domain=ASSETS/"concrete_floor_02_diff_1k.jpg";files.add(domain)
            original=np.array(Image.open(domain).convert("L"),dtype=np.float32)/255.
            rgb=np.stack([np.clip(t+(original-original.mean())*.17,0,1) for t in (.555,.565,.548)],axis=2)
            diff=cache/"sealed-floor.png";Image.fromarray((rgb*255).astype("uint8")).save(diff)
            texture_input(stage,m,shader,"diffuseColor",diff,True)
            normal=ASSETS/"concrete_floor_02_nor_gl_1k.jpg";files.add(normal);normal_input(m,stage,shader,normal)
        elif img:
            tex=cache/(key+".png");tex.write_bytes(base64.b64decode(img));texture_input(stage,m,shader,"diffuseColor",tex,True)
        elif name and not any(x in name for x in ("glass","indicator","light","lens","optic","brass")):
            kind="rubber" if any(x in name for x in ("tread","rubber","tyre","tire")) else "brushed" if v["metal"]>=.62 else "powder"
            finish=ASSETS/"rover-finish-v1";rr=finish/(kind+"-roughness.png");nn=finish/(kind+"-normal.png");files.update((rr,nn))
            texture_input(stage,m,shader,"roughness",rr);normal_input(m,stage,shader,nn);kinds[i]=kind
        mats.append(m);names.append(dict(name=v["name"],finish=kinds.get(i,"texture" if img else "uniform")))
    roots={"hall":"/World/Hall"};max_error=0.
    for k,nameset in order.items():
        for name,q in zip(nameset,sample["poses"][k],strict=True):
            path="/World/Units/"+k+"/"+name;roots[k+"/"+name]=path;matrix=rigid(q);xf=UsdGeom.Xform.Define(stage,path)
            xf.AddTransformOp().Set(Gf.Matrix4d(*matrix.ravel()))
            err=float(np.max(np.abs(np.asarray(xf.ComputeLocalToWorldTransform(Usd.TimeCode.Default()))-matrix)))
            max_error=max(max_error,err);measure[k+"/"+name]=q
    assert max_error<1e-9
    batches=defaultdict(list)
    for group,geo,mat,matrix in model["instances"]:batches[group,mat].append((geo,np.asarray(matrix).reshape(4,4).T))
    triangles=0
    for (group,mi),instances in batches.items():
        coords=[];norms=[];uvs=[];indices=[];offset=0
        for gi,M in instances:
            g=model["geometry"][gi];raw=np.asarray(g["p"]).reshape(-1,3)
            norm=np.asarray(g["n"]).reshape(-1,3)
            p=raw@M[:3,:3].T+M[:3,3]
            n=norm@np.linalg.inv(M[:3,:3]);n/=np.linalg.norm(n,axis=1,keepdims=True).clip(1e-12)
            ids=np.asarray(g["i"] if g["i"] is not None else np.arange(len(p)),dtype=np.int32)
            if mi in kinds:
                axis=np.argmax(np.abs(n),axis=1);uv=np.empty((len(p),2))
                for a,basis in enumerate(((1,2),(0,2),(0,1))):
                    mask=axis==a;uv[mask]=p[mask][:,basis]/.08
            else:uv=np.asarray(g["uv"]).reshape(-1,2) if g["uv"] else p[:,:2]
            coords.append(p);norms.append(n);indices.append(ids+offset);uvs.append(uv);offset+=len(p)
        mesh=UsdGeom.Mesh.Define(stage,roots[group]+f"/Material_{mi:03d}");idx=np.concatenate(indices)
        mesh.CreatePointsAttr(Vt.Vec3fArray.FromNumpy(np.concatenate(coords).astype("float32")))
        mesh.CreateNormalsAttr(Vt.Vec3fArray.FromNumpy(np.concatenate(norms).astype("float32")));mesh.SetNormalsInterpolation("vertex")
        mesh.CreateFaceVertexIndicesAttr(Vt.IntArray.FromNumpy(idx));mesh.CreateFaceVertexCountsAttr(Vt.IntArray.FromNumpy(np.full(len(idx)//3,3,dtype=np.int32)))
        mesh.CreateSubdivisionSchemeAttr("none");mesh.CreateDoubleSidedAttr(True)
        UsdGeom.PrimvarsAPI(mesh).CreatePrimvar("st",Sdf.ValueTypeNames.TexCoord2fArray,"vertex").Set(Vt.Vec2fArray.FromNumpy(np.concatenate(uvs).astype("float32")))
        bind(mesh.GetPrim(),mats[mi]);triangles+=len(idx)//3
    dome=UsdLux.DomeLight.Define(stage,"/World/Overhead");dom=ASSETS/"machine_shop_01_1k.hdr";files.add(dom)
    dome.CreateTextureFileAttr(Sdf.AssetPath(dom.as_posix()));dome.CreateIntensityAttr(240.)
    aim=(30.62,-3.03,.21)
    for i,(eye,w,h,level,color) in enumerate([((31.36,-4.60,3.60),2.3,1.5,2150.,(.96,.98,1.)),
             ((29.00,-1.18,2.65),1.9,1.35,2750.,(1.,.86,.68)),((32.92,-2.0,1.38),.53,1.52,1050.,(.78,.89,1.))]):
        lamp=UsdLux.RectLight.Define(stage,f"/World/Light_{i}");lamp.CreateWidthAttr(w);lamp.CreateHeightAttr(h);lamp.CreateIntensityAttr(level)
        lamp.CreateColorAttr(color);lamp.GetPrim().CreateAttribute("visibleInPrimaryRay",Sdf.ValueTypeNames.Bool).Set(False)
        lamp.AddTransformOp().Set(Gf.Matrix4d().SetLookAt(Gf.Vec3d(*eye),Gf.Vec3d(*aim),Gf.Vec3d(0,0,1)).GetInverse())
    return dict(triangles=triangles,instances=len(model["instances"]),materials=names,link_pose=measure,
                max_matrix_error=max_error,texture_sha256={p.relative_to(ROOT).as_posix():sha(p) for p in sorted(files)})


def capture(args):
    from isaacsim import SimulationApp
    app=SimulationApp(dict(headless=True,width=640,height=360,disable_viewport_updates=True,multi_gpu=False,renderer="PathTracing",fast_shutdown=False))
    try:
        import carb
        import numpy as np
        import omni.replicator.core as rep
        import omni.timeline,omni.usd
        from PIL import Image
        from pxr import Gf,UsdGeom
        src=json.load(gzip.open(args.scene));rid,order,sample,control=source(1496)
        assert src["source"]["run_id"]==rid and src["source"]["binds"]==sample["poses"]
        assert src["source_page_sha256"]==sha(ROOT/"submission/Mobile-Battery.html")
        ctx=omni.usd.get_context();ctx.new_stage();st=ctx.get_stage()
        bounds=projected(src,order,sample);witness=world(st,args.scene.parent/"textures",src,order,sample)
        timeline=omni.timeline.get_timeline_interface();timeline.pause();timeline.commit();rep.orchestrator.set_capture_on_play(False)
        spp=48 if args.preview else 256;dim=(1280,720) if args.preview else (3840,2160)
        settings={"rendermode":"PathTracing","post/tonemap/op":4,"post/tonemap/filmIso":195.,"post/tonemap/whitepoint":6200.,
                  "post/dof/enabled":False,"post/motionblur/enabled":False,"post/aa/op":0,
                  "pathtracing/totalSpp":spp,"pathtracing/spp":8,"pathtracing/maxBounces":7,"pathtracing/optixDenoiser/enabled":True}
        config=carb.settings.get_settings()
        for k,v in settings.items():config.set("/rtx/"+k,v)
        cam=UsdGeom.Camera.Define(st,"/World/Shutter")
        cm=Gf.Matrix4d().SetLookAt(Gf.Vec3d(*CAMERA["eye_m"]),Gf.Vec3d(*CAMERA["aim_m"]),Gf.Vec3d(0,0,1)).GetInverse()
        cam.AddTransformOp().Set(cm);cam.CreateHorizontalApertureAttr(36.);cam.CreateVerticalApertureAttr(20.25)
        cam.CreateFocalLengthAttr(CAMERA["focal_mm"]);cam.CreateClippingRangeAttr((.035,120.))
        rp=rep.create.render_product(str(cam.GetPath()),dim);rgb=rep.AnnotatorRegistry.get_annotator("rgb");rgb.attach([rp])
        for _ in range(8):app.update()
        start=time.perf_counter();rep.orchestrator.step(rt_subframes=spp//8,delta_time=0,wait_for_render=True)
        elapsed=time.perf_counter()-start;px=np.ascontiguousarray(rgb.get_data()[:,:,:3]);m=px[::8,::8].astype(np.int16)
        assert px.shape==(dim[1],dim[0],3) and not timeline.is_playing()
        assert 25<m.mean()<225 and m.std()>20 and ((m[:,:,0]-m[:,:,1]>48)&(m[:,:,2]-m[:,:,1]>48)).mean()<.0005
        args.out.mkdir(parents=True,exist_ok=True);photo=args.out/"insert.jpg";Image.fromarray(px).save(photo,quality=96,subsampling=0)
        proof=dict(schema="loadwise-mobile-battery-isaac/1",file=photo.name,sha256=sha(photo),source_page=src["source_page_sha256"],
             run_id=rid,tick=sample["tick"],time_s=sample["time_s"],control=control,world_sha256=sha(TRIAL/"world.sdf"),
             poses_sha256=sha(TRIAL/"poses.json.gz"),native_sha256=sha(TRIAL/"mobile-native.json"),export_scene_sha256=sha(args.scene),**witness,
             camera=dict(**CAMERA,matrix_world=np.asarray(cm).tolist()),projected_bounds_uv=bounds,dimensions=dim,settings=settings,spp=spp,
             host=platform.platform(),executor="Isaac Sim 6.2 PathTracing · paused optical replay",gpu=subprocess.check_output(
             ["nvidia-smi","--id=0","--query-gpu=name,driver_version,memory.total","--format=csv,noheader"],text=True).strip(),
             render_wall_s=elapsed,channel_mean=m.mean((0,1)).tolist(),code_sha256_lf={k:sha(ROOT/k,True) for k in CODE})
        (args.out/"camera.json").write_text(json.dumps(proof,indent=2,allow_nan=False)+"\n",encoding="utf8")
        print("Captured",photo,"at",sample["time_s"],"s",elapsed,"render seconds",flush=True);rgb.detach([rp]);rp.destroy()
    except BaseException:
        traceback.print_exc();raise
    finally:app.close()


def verify(folder):
    from isaac_bridge.check_endurance_media import jpeg_dimensions
    r=json.loads((folder/"camera.json").read_bytes());rid,order,frame,action=source(r["tick"])
    assert r["control"]==action and r["run_id"]==rid and r["time_s"]==frame["time_s"]
    assert r["link_pose"]=={k+"/"+n:p for k,names in order.items() for n,p in zip(names,frame["poses"][k],strict=True)}
    assert r["source_page"]==sha(ROOT/"submission/Mobile-Battery.html") and r["poses_sha256"]==sha(TRIAL/"poses.json.gz")
    assert r["world_sha256"]==sha(TRIAL/"world.sdf") and r["native_sha256"]==sha(TRIAL/"mobile-native.json")
    assert r["spp"]==256 and r["settings"]["rendermode"]=="PathTracing" and len(r["link_pose"])==14 and r["max_matrix_error"]<1e-9
    assert all(sha(ROOT/k,True)==v for k,v in r["code_sha256_lf"].items()) and all(sha(ROOT/k)==v for k,v in r["texture_sha256"].items())
    assert r["camera"]["eye_m"]==CAMERA["eye_m"] and sha(folder/r["file"])==r["sha256"] and jpeg_dimensions(folder/r["file"])==(3840,2160)
    print("PASS registered 4K Isaac RTX mobile battery shutter")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("--scene",type=Path,default=ROOT/"build/mobile-isaac-rtx/model.json.gz")
    parser.add_argument("--out",type=Path,default=ART);parser.add_argument("--preview",action="store_true");parser.add_argument("--check",action="store_true")
    a=parser.parse_args()
    if a.preview and a.out==ART:parser.error("Write previews under build/")
    if a.check:verify(a.out)
    else:capture(a)
