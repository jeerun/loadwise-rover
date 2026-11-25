"""Photograph the registered service arm assembly during a measured two-station transfer."""
import argparse
import gzip
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from isaac_bridge.capture_station_transfer import SOURCE, ORIGINAL, SHOTS, UHD, inputs, receiving_fixture, script_hashes, sha
from isaac_bridge.capture_scout_grip import ASSETS, assemble
from isaac_bridge.check_endurance_media import jpeg_dimensions

PACKAGE = SOURCE.parent / "service-finish"
MECHANISM = PACKAGE / "mechanism.json.gz"
FINISH = ROOT / "assets/factory-optics/rover-finish-v1/materials.json"
FLOOR_NORMAL = ROOT / "assets/factory-optics/concrete_floor_02_nor_gl_1k.jpg"
OLD = SOURCE.parent / "optics/camera.json"
WAREHOUSE = dict(eye_m=[1.56,-2.28,1.24],target_m=[-.40,0,.495],focal_length_mm=37.)
# A forward inspection view separates the left and right shoulder assemblies
# while the two context images keep the same fixed position beside the stands.
ASSEMBLY = dict(eye_m=[1.94,-.91,1.11],target_m=[-.51,.015,.476],focal_length_mm=45.)
VIEWS = {"carrying": ("carrying", WAREHOUSE), "delivered": ("delivered", WAREHOUSE),
         "assembly": ("carrying", ASSEMBLY)}
MASK_SIZE = (1280,720)
GROUPS = {side:{arm+"_"+side for arm in ("riser","upper","lower","wrist","pad")}
          for side in ("l","r")}
GROUPS["case"] = {"specimen"}


def sources():
    files = script_hashes()
    for path in ("isaac_bridge/capture_station_transfer.py","isaac_bridge/scout_material_studio.py",
                 "isaac_bridge/capture_scout_service_finish.py","isaac_bridge/industrial_vehicle.py"):
        files[path] = sha((ROOT/path).read_bytes().replace(b'\r\n',b'\n'))
    return files


def rig(layout):
    frames, rows, historical, world, proof = inputs()
    path = ORIGINAL/"mechanism.json.gz" if layout else MECHANISM
    model = json.loads(gzip.decompress(path.read_bytes()))
    names = {p["link"] for p in model["instances"]}
    assert names == set(frames[0]["links"]) - {"receiver","floor"}
    finishes = json.loads(FINISH.read_bytes())
    files = [FINISH, FLOOR_NORMAL, *(ROOT/n for n in ASSETS)]
    for family in finishes["finishes"].values():
        for channel in ("roughness","normal"):
            entry=family[channel]
            f=FINISH.parent/entry["file"]
            assert sha(f.read_bytes())==entry["sha256"]
            files.append(f)
    materials = {p.relative_to(ROOT).as_posix():sha(p.read_bytes()) for p in files}
    if not layout:
        assert model["run_id"] == proof["run_id"] and model["model_id"] == proof["model_id"]
        for k,f in (("world","world.sdf"),("geometry","geometry.json"),("poses","frames.ndjson.gz"),("receipt","receipt.json")):
            assert model["source_"+k+"_sha256"]==sha((SOURCE/f).read_bytes())
        assert all(sha((ROOT/path).read_bytes().replace(b'\r\n',b'\n'))==digest for path,digest in model["sources_sha256_lf"].items())
        assert model["registration"]["frames"]==len(frames) and model["registration"]["optical_groups"]==len(names)
        assert path.read_bytes() != (ORIGINAL/"mechanism.json.gz").read_bytes()
        finishes["bindings"]={"charcoal":"rubber","pivot5":"rubber","rim":"brushed","silver":"brushed",
                              "iron":"powder","powder":"powder",**model["material_families"]}
    else:
        finishes["bindings"]={m:family for m,family in {
            "service":"powder","ivory":"powder","arm_cast":"powder","powder":"powder",
            "rim":"brushed","silver":"brushed","charcoal":"rubber"}.items() if m in model["materials"]}
    assert set(finishes["bindings"])<=set(model["materials"]) and set(finishes["bindings"].values())==set(finishes["finishes"])
    proof.update(geometry_scope="Link-local service shells on the preserved Scout, case and source fixture; host transfer poses",
                 mesh_sha256=sha(path.read_bytes()),mesh=path.relative_to(ROOT).as_posix(),
                 previous_optics_sha256=sha(OLD.read_bytes()),previous_mesh_sha256=sha((ORIGINAL/"mechanism.json.gz").read_bytes()),
                 material_assets_sha256=materials,registration=model.get("registration"),geometry_producers_sha256_lf=model["sources_sha256_lf"])
    return frames,rows,model,world,proof,finishes


def point_camera(stage, config):
    from pxr import Gf,UsdGeom
    cam=UsdGeom.Camera.Get(stage,"/World/PickupCamera")
    transform=Gf.Matrix4d().SetLookAt(Gf.Vec3d(*config["eye_m"]),Gf.Vec3d(*config["target_m"]),Gf.Vec3d(0,0,1)).GetInverse()
    cam.GetOrderedXformOps()[0].Set(transform)
    cam.CreateFocalLengthAttr(config["focal_length_mm"])
    return cam


def place(stage, ops, frame, camera):
    import numpy as np
    from pxr import Gf,Usd,UsdGeom
    from isaac_bridge.product_motion import rigid
    frustum=camera.GetCamera(Usd.TimeCode.Default()).frustum
    vp=np.array(frustum.ComputeViewMatrix())@np.array(frustum.ComputeProjectionMatrix())
    boxes={}
    error=0.
    for key,op in ops.items():
        expected=rigid(frame["poses"][frame["links"].index(key)])
        op.Set(Gf.Matrix4d(expected.tolist()))
        node=op.GetAttr().GetPrim()
        actual=np.array(UsdGeom.Xformable(node).ComputeLocalToWorldTransform(Usd.TimeCode.Default()))
        error=max(error,float(np.max(abs(expected-actual))))
        if key in ("source","receiver"):continue
        uv=[]
        for child in node.GetChildren():
            if not child.IsA(UsdGeom.Mesh):continue
            points=np.array(UsdGeom.Mesh(child).GetPointsAttr().Get())
            screen=np.c_[points,np.ones(len(points))]@actual@vp
            assert np.all(screen[:,3]>0)
            uv.append((screen[:,:2]/screen[:,3,None])*[.5,-.5]+.5)
        verts=np.concatenate(uv)
        boxes[key]=[verts.min(axis=0).tolist(),verts.max(axis=0).tolist()]
    assert error<1e-8 and set(ops)|{"floor"}==set(frame["links"])
    return boxes,error


def tag_arms(stage, ops):
    from pxr import UsdGeom
    from isaac_bridge.finish import bind,material
    for (group,names),tint in zip(GROUPS.items(),((2.2,.002,.002),(.002,2.2,.002),(.002,.002,2.2)),strict=True):
        probe=material(stage,"DebugArmGroup"+group,(.003,.003,.003),.9,0.,tint)
        for key in names:
            for prim in ops[key].GetAttr().GetPrim().GetChildren():
                if prim.IsA(UsdGeom.Mesh):bind(prim,probe)


def visibility(marked, beauty, boxes):
    import numpy as np
    rgb=marked.astype(np.int16)
    base=beauty.astype(np.int16)
    result={}
    for channel,(key,names) in enumerate(GROUPS.items()):
        other=[c for c in range(3) if c!=channel]
        difference=rgb[:,:,channel]-np.max(rgb[:,:,other],axis=2)
        previous=base[:,:,channel]-np.max(base[:,:,other],axis=2)
        mask=(difference>45)&(difference-previous>40)
        roi=np.zeros(mask.shape,dtype=bool)
        for n in names:
            lo=np.clip(np.floor(np.array(boxes[n][0])*MASK_SIZE).astype(int)-1,0,MASK_SIZE)
            hi=np.clip(np.ceil(np.array(boxes[n][1])*MASK_SIZE).astype(int)+1,0,MASK_SIZE)
            roi[lo[1]:hi[1],lo[0]:hi[0]]=True
        result[key]=int((mask&roi).sum())
    if result["l"]<350 or result["r"]<350 or result["case"]<45:
        raise ValueError("Measured physical arm or case is occluded at this camera: "+str(result))
    return result


def shoot(folder, preview, layout):
    frames,witness,model,world,proof,finishes=rig(layout)
    producer=sources()
    from isaacsim import SimulationApp
    folder.mkdir(parents=True,exist_ok=False)
    app=SimulationApp(dict(headless=True,width=640,height=360,disable_viewport_updates=True,
                           renderer="PathTracing",fast_shutdown=False,multi_gpu=False))
    ctx=None
    try:
        import carb,numpy as np,omni.replicator.core as rep,omni.timeline,omni.usd
        from PIL import Image
        from pxr import Gf,UsdGeom
        from isaac_bridge.scout_factory_station import station
        from isaac_bridge.scout_material_studio import bind_finish,production_light
        ctx=omni.usd.get_context()
        ctx.new_stage()
        stage=ctx.get_stage()
        clock=omni.timeline.get_timeline_interface()
        clock.pause()
        clock.commit()
        rep.orchestrator.set_capture_on_play(False)
        dimensions=MASK_SIZE if preview else UHD
        spp=48 if preview else 384
        settings={"rendermode":"PathTracing","pathtracing/spp":8,"pathtracing/maxBounces":8,
                  "pathtracing/optixDenoiser/enabled":True,"post/tonemap/op":4,"post/tonemap/whitepoint":6100.,
                  "post/tonemap/filmIso":225.,"post/aa/op":0,"post/dof/enabled":False,"post/motionblur/enabled":False}
        for key,value in settings.items():carb.settings.get_settings().set("/rtx/"+key,value)
        with tempfile.TemporaryDirectory(dir=ROOT/"build",ignore_cleanup_errors=True) as tmp:
            names=set(frames[0]["links"])-{"receiver","floor"}
            ops,_,_=assemble(stage,model,Path(tmp),names,WAREHOUSE)
            station(stage,Path(tmp))
            lighting=production_light(stage)
            # Keep the workshop tool fully assembled in an adjacent bay, clear
            # of the outline of the two physically separate shoulder castings.
            lighting["spindle_translation_m"]=[-.48,.85,0.]
            UsdGeom.Xformable(stage.GetPrimAtPath("/World/AssemblySpindle")).AddTranslateOp().Set(
                Gf.Vec3d(*lighting["spindle_translation_m"]))
            materials=bind_finish(stage,model,finishes,FINISH.parent,ROOT)
            receiving_fixture(stage,world,ops)
            def sensor(size):
                product=rep.create.render_product("/World/PickupCamera",size)
                color=rep.AnnotatorRegistry.get_annotator("rgb")
                color.attach([product])
                for _ in range(5):app.update()
                return product,color
            def expose(color,size,samples):
                carb.settings.get_settings().set("/rtx/pathtracing/totalSpp",samples)
                app.update()
                start=time.perf_counter()
                rep.orchestrator.step(rt_subframes=samples//8,delta_time=0.,wait_for_render=True)
                px=np.ascontiguousarray(color.get_data()[:,:,:3])
                assert px.shape==(size[1],size[0],3) and px[::8,::8].std()>22 and not clock.is_playing()
                return px,time.perf_counter()-start
            product,color=sensor(dimensions)
            photos={}
            small={}
            for name,(phase,config) in VIEWS.items():
                row=witness[phase]
                frame=frames[row["seq"]-1]
                boxes,error=place(stage,ops,frame,point_camera(stage,config))
                for key,box in boxes.items():
                    if min(box[0])<.012 or max(box[1])>.988:raise ValueError(f"{name}: {key} exceeds the framed subject {box}")
                pixels,elapsed=expose(color,dimensions,spp)
                image=Image.fromarray(pixels)
                path=folder/(name+".jpg")
                image.save(path,quality=97,subsampling=0)
                small[name]=np.asarray(image.resize(MASK_SIZE,Image.Resampling.BOX),dtype=np.uint8)
                photos[name]=dict(**row,file=path.name,sha256=sha(path.read_bytes()),width=dimensions[0],height=dimensions[1],
                                  camera=config,worst_transform_error=error,registered_links=sorted(ops),
                                  projected_bounds_uv=boxes,render_wall_s=elapsed)
                print("Photographed",name,phase,row["time_s"],flush=True)
            color.detach([product])
            product.destroy()
            # All three delivered RGB files are already closed on disk. Only this
            # separate post-exposure diagnostic uses emissive identification colours.
            tag_arms(stage,ops)
            product,color=sensor(MASK_SIZE)
            for name,(phase,config) in VIEWS.items():
                row=photos[name]
                boxes,_=place(stage,ops,frames[row["seq"]-1],point_camera(stage,config))
                marked,_=expose(color,MASK_SIZE,48)
                row["visible_pixels_1280x720"]=visibility(marked,small[name],boxes)
            color.detach([product])
            product.destroy()
            assert sources()==producer
            if not layout:
                assert sha(MECHANISM.read_bytes())==proof["mesh_sha256"]
                record=dict(**proof,schema="loadwise-scout-service-transfer-optics/1",shots={n:photos[n] for n in SHOTS},
                            assembly=photos["assembly"],settings={**settings,"pathtracing/totalSpp":spp},
                            renderer="Isaac Sim 6.2 PathTracing", lighting=lighting,material_bindings=materials,
                            diagnostic="Isolated red, green and blue link markers after every production exposure",
                            gpu=subprocess.check_output(["nvidia-smi","--id=0","--query-gpu=name,driver_version,memory.total",
                                                         "--format=csv,noheader"],text=True).strip(),code_sha256_lf=producer)
                (folder/"camera.json").write_text(json.dumps(record,indent=2,allow_nan=False)+"\n",encoding="utf8",newline="\n")
        ctx.close_stage()
        ctx=None
    except BaseException:
        import traceback
        traceback.print_exc()
        sys.stderr.flush()
        if ctx is not None:ctx.close_stage()
        raise
    finally:app.close()


def verify(folder):
    if not __debug__:raise RuntimeError("Run with assertions enabled")
    frames,witness,_,_,proof,_=rig(False)
    d=json.loads((folder/"camera.json").read_bytes())
    assert all(d[k]==v for k,v in proof.items())
    assert d["code_sha256_lf"]==sources() and d["settings"]["pathtracing/totalSpp"]==384
    assert d["schema"]=="loadwise-scout-service-transfer-optics/1" and len(d["material_bindings"])>=3
    for name,(phase,camera) in VIEWS.items():
        row=d["assembly"] if name=="assembly" else d["shots"][name]
        assert row["camera"]==camera and all(row[k]==v for k,v in witness[phase].items())
        assert set(row["registered_links"])|{"floor"}==set(frames[row["seq"]-1]["links"]) and row["worst_transform_error"]<1e-8
        assert all(min(box[0])>=.012 and max(box[1])<=.988 for box in row["projected_bounds_uv"].values())
        visible=row["visible_pixels_1280x720"]
        assert visible["l"]>=350 and visible["r"]>=350 and visible["case"]>=45
        file=folder/row["file"]
        assert sha(file.read_bytes())==row["sha256"] and jpeg_dimensions(file)==(row["width"],row["height"])==UHD
        print(name,row["time_s"],row["sha256"],visible)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    group=parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--output",type=Path)
    group.add_argument("--verify",type=Path)
    parser.add_argument("--preview",action="store_true")
    parser.add_argument("--layout-test",action="store_true",help="Scout the cameras with the historical shell at preview resolution")
    args=parser.parse_args()
    if args.verify:verify(args.verify)
    else:shoot(args.output,args.preview or args.layout_test,args.layout_test)
