"""Photograph the unloaded industrial Scout on the upper level of its measured floor course."""
import argparse
import gzip
import hashlib
import json
import math
from pathlib import Path
import sys
import tempfile
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from isaac_bridge.capture_scout_grip import ASSETS, CODE, assemble, digest, jpeg_dimensions
from isaac_bridge.capture_scout_pivot import REQUIRED

SOURCE=ROOT/"results/industrial-floor-course/1ms"
DIRECTORY=ROOT/"results/scout-industrial-grip"
CAMERA=dict(eye_m=(3.08,-2.67,1.16),target_m=(2.17,.03,.29),focal_length_mm=27.)
SIZE=(3840,2160)
RIG=REQUIRED-{"source","specimen"}


def data(detail=False):
    receipt=json.loads((SOURCE/"receipt.json").read_bytes())
    assert receipt["mode"]=="HOST REFERENCE" and receipt["payload_kg"]==0 and receipt["step_s"]==.001
    for key,expected in receipt["recorded_sha256"].items():assert digest(SOURCE/key)==expected,key
    src=json.loads((SOURCE/"geometry.json").read_bytes());links={l["name"]:l["visuals"] for l in src["links"]}
    pickup=json.loads((DIRECTORY/"native/motion/geometry.json").read_bytes())
    for original in pickup["links"]:
        if original["name"] in RIG:assert links[original["name"]]==original["visuals"]
    rows=[json.loads(line) for line in gzip.decompress((SOURCE/"frames.ndjson.gz").read_bytes()).splitlines()]
    contact=json.loads(gzip.decompress((SOURCE/"contact-times.json.gz").read_bytes()))
    surface="cover_up" if detail else "crown"
    if detail:
        first=max(min(v for p,ts in contact.items() if "::"+n+"::tire" in p and surface in p for v in ts)
                  for n in ("left","right"))
        record=next(r for r in rows if r["time_s"]>=first-1e-9)
    else:record=min(rows,key=lambda f:abs(f["telemetry"]["axle_x_m"]-2.580))
    assert record["session_id"]==receipt["run_id"] and set(record["links"])==RIG|{"floor","course"}
    t=record["time_s"];contacts={}
    for n in ("left","right"):
        hits=[v for p,ts in contact.items() if "::"+n+"::tire" in p and surface in p for v in ts if t-.0400001<v<=t+1e-8]
        assert hits
        contacts[n]=max(hits)
    return receipt,links["course"],record,contacts


def finish_course(stage,drawings,transforms,tmp):
    import numpy as np
    from PIL import Image
    from pxr import Gf,Sdf,UsdGeom,UsdShade
    from isaac_bridge.finish import bind, block, material, shell
    from isaac_bridge.product_motion import rigid
    from isaac_bridge.factory_studio_finishes import texture_input
    root="/World/Crossing"
    anchor=UsdGeom.Xform.Define(stage,root)
    anchor.AddTransformOp().Set(Gf.Matrix4d(rigid(transforms).tolist()))
    rubber=material(stage,"ServiceCable",(.028,.032,.031),.76)
    yellow=material(stage,"SafetyCover",(.71,.44,.025),.57,.08)
    metal=material(stage,"TreadDeck",(.30,.34,.34),.42,.65)
    zinc=material(stage,"RailSteel",(.40,.43,.41),.35,.74)
    graphite=material(stage,"CabinetGraphite",(.062,.085,.091),.48,.34)
    green=material(stage,"CabinetFace",(.149,.242,.218),.44,.26)
    # Diamond relief changes roughness and normals on the plate, without
    # modifying the six measured collision upper faces.
    yy,xx=np.indices((256,256));h=np.zeros_like(xx,dtype=float)
    for j in range(-1,6):
        for i in range(-1,6):
            dx=xx-(64*i+32*(j%2));dy=yy-j*64
            s=1 if (i+j)%2==0 else -1
            u=(dx+s*dy)/1.414;v=(dy-s*dx)/1.414
            h=np.maximum(h,np.maximum(0.,1.-(u/24.)**2-(v/5.)**2))
    gy,gx=np.gradient(h);normal=np.stack((-gx*2.1,-gy*2.1,np.ones_like(h)),axis=-1)
    normal/=np.linalg.norm(normal,axis=2)[:,:,None]
    for key,array in (("normal",((normal*.5+.5)*255).astype("uint8")),("roughness",((.49-.17*h)*255).astype("uint8"))):
        path=tmp/("plate-"+key+".png");Image.fromarray(array).save(path)
        texture_input(stage,metal,UsdShade.Shader.Get(stage,metal.GetPath().AppendChild("Surface")),key,path)
    patches=[]
    for shape in drawings:
        name=shape["name"];path=root+"/"+name
        pose=UsdGeom.Xform.Define(stage,path)
        pose.AddTransformOp().Set(Gf.Matrix4d(rigid(shape["pose"]).tolist()))
        if shape["type"]=="cylinder":
            piece=UsdGeom.Cylinder.Define(stage,path+"/Cable");piece.CreateAxisAttr("Z")
            piece.CreateRadiusAttr(shape["radius"]);piece.CreateHeightAttr(shape["length"]);bind(piece.GetPrim(),rubber)
            continue
        dims=shape["size"];dx,dy,depth=dims;cover=name.startswith("cover_")
        block(stage,path+"/Plate",(0,0,0),dims,rubber if cover else graphite)
        top=UsdGeom.Mesh.Define(stage,path+"/Surface");a,b=dx/2,dy/2;z=depth/2+.00002
        points=[(-a,-b,z),(a,-b,z),(a,b,z),(-a,b,z)]
        top.CreatePointsAttr(points);top.CreateFaceVertexCountsAttr([4]);top.CreateFaceVertexIndicesAttr([0,1,2,3])
        top.CreateSubdivisionSchemeAttr("none")
        UsdGeom.PrimvarsAPI(top).CreatePrimvar("st",Sdf.ValueTypeNames.TexCoord2fArray,"vertex").Set([(x/.12,y/.12) for x,y,_ in points])
        bind(top.GetPrim(),yellow if cover else metal)
        if cover:
            for i in range(6):
                block(stage,path+"/AntiSlip"+str(i),(0,-.505+i*.202,z+.00003),(dx-.002,.078,.00006),rubber)
        else:
            for i,side in enumerate((-1,1)):
                block(stage,path+"/Edge"+str(i),(0,side*(b-.012),z+.00004),(dx-.002,.018,.00008),zinc)
        patches.append(name)
    # Both actual cable tails end at |y|=.86; the service cabinet provides a
    # destination for the dress continuation outside the tested wheel lane.
    curve=UsdGeom.BasisCurves.Define(stage,root+"/BehindGuardCable")
    curve.CreateTypeAttr("cubic");curve.CreateBasisAttr("catmullRom");curve.CreateWrapAttr("nonperiodic")
    pts=[(.8,.86,.005),(.8,.86,.005),(.80,1.02,.005),(.75,1.17,.005),(.60,1.32,.005),
         (.52,1.42,.008),(.51,1.52,.055),(.51,1.55,.152),(.51,1.55,.152)]
    curve.CreateCurveVertexCountsAttr([len(pts)]);curve.CreatePointsAttr(pts);curve.CreateWidthsAttr([.010])
    curve.SetWidthsInterpolation("constant");bind(curve.GetPrim(),rubber)
    for j,side in enumerate((-1,1)):
        # Tapered stringer webs land on the floor below the actual plate
        # underside. The visible edge support follows the recorded 80 mm rise.
        ys=[side*.546,side*.572]
        section=[(1.499,0.),(2.32,.055),(2.84,.055),(3.661,0.)]
        points=[(x,y,z) for y in ys for x,z in section]
        beam=UsdGeom.Mesh.Define(stage,root+"/Stringer"+str(j))
        beam.CreatePointsAttr(points);beam.CreateFaceVertexCountsAttr([4]*6)
        beam.CreateFaceVertexIndicesAttr([0,1,2,3,7,6,5,4,0,4,5,1,1,5,6,2,2,6,7,3,3,7,4,0])
        beam.CreateSubdivisionSchemeAttr("none");beam.CreateDoubleSidedAttr(True);bind(beam.GetPrim(),graphite)
        block(stage,root+"/StringerBase"+str(j),(2.58,side*.555,.002),(2.15,.065,.004),zinc)
    for i,(x,y) in enumerate(((.29,1.59),(.75,1.59),(.29,1.89),(.75,1.89))):
        shell(stage,root+"/EnclosureFoot"+str(i),(x,y,.060),(.062,.062,.120),.003,graphite)
    shell(stage,root+"/Enclosure",(.52,1.75,.59),(.59,.45,.94),.016,green)
    shell(stage,root+"/EnclosureGasket",(.52,1.516,.61),(.53,.019,.831),.006,graphite)
    shell(stage,root+"/EnclosureDoor",(.52,1.505,.61),(.519,.016,.818),.005,zinc)
    shell(stage,root+"/EnclosureLock",(.712,1.490,.616),(.032,.016,.098),.004,graphite)
    for i,ax in enumerate((2.38,2.78)):
        for j,ay in enumerate((-.559,.559)):
            block(stage,root+f"/CrestFoot{i}{j}",(ax,ay,.0275),(.090,.040,.055),graphite)
            block(stage,root+f"/CrestFlange{i}{j}",(ax,ay,.003),(.129,.075,.006),zinc)
            for k,sx in enumerate((-.048,.048)):
                bolt=UsdGeom.Cylinder.Define(stage,root+f"/FloorAnchor{i}{j}{k}");bolt.CreateRadiusAttr(.005)
                bolt.CreateHeightAttr(.006);bolt.AddTranslateOp().Set((ax+sx,ay,.009));bind(bolt.GetPrim(),graphite)
    return dict(physical_patches=patches,actual_cable_tail_ends_y_m=[-.86,.86],clear_lane_width_m=1.16,
                crest_anchor_bearing_z_m=[0.,.055],tread_top_visual_offset_m=.00002)


def render(out,detail):
    src,course,row,contacts=data(detail);out.mkdir(parents=True,exist_ok=False)
    model=json.loads(gzip.decompress((DIRECTORY/"mechanism.json.gz").read_bytes()))
    model["instances"]=[i for i in model["instances"] if i["link"] in RIG]
    codes={n:hashlib.sha256((ROOT/n).read_bytes().replace(b"\r\n",b"\n")).hexdigest()
           for n in (*CODE,"isaac_bridge/scout_factory_station.py","isaac_bridge/industrial_racks.py","isaac_bridge/capture_scout_pivot.py")}
    me=Path(__file__);codes[me.relative_to(ROOT).as_posix()]=hashlib.sha256(me.read_bytes().replace(b"\r\n",b"\n")).hexdigest()
    from isaacsim import SimulationApp
    app=SimulationApp(dict(headless=True,width=640,height=360,disable_viewport_updates=True,multi_gpu=False,fast_shutdown=False,renderer="PathTracing"))
    try:
        import carb,numpy as np,omni.usd,omni.timeline,omni.replicator.core as rep
        from PIL import Image
        from pxr import Gf,Usd,UsdGeom
        from isaac_bridge.product_motion import rigid
        from isaac_bridge.scout_factory_station import station
        ctx=omni.usd.get_context();ctx.new_stage();stage=ctx.get_stage();clock=omni.timeline.get_timeline_interface()
        clock.pause();clock.commit();rep.orchestrator.set_capture_on_play(False)
        cfg=carb.settings.get_settings()
        for k,v in {"rendermode":"PathTracing","pathtracing/spp":8,"pathtracing/totalSpp":320,
                    "pathtracing/maxBounces":6,"pathtracing/optixDenoiser/enabled":True,
                    "post/tonemap/op":4,"post/tonemap/filmIso":225.,"post/tonemap/whitepoint":6200.,
                    "post/aa/op":0,"post/motionblur/enabled":False,"post/dof/enabled":False}.items():cfg.set("/rtx/"+k,v)
        with tempfile.TemporaryDirectory(dir=ROOT/"build",ignore_cleanup_errors=True) as temp:
            camera=CAMERA
            if detail:
                axle=row["telemetry"]["axle_x_m"]
                camera=dict(eye_m=(axle+.77,-1.12,.240),target_m=(axle+.060,-.247,.093),focal_length_mm=48.)
            tmp=Path(temp);ops,_,scene=assemble(stage,model,tmp,RIG,camera);scene["optical_backdrop"]=station(stage,tmp)
            poses=dict(zip(row["links"],row["poses"],strict=True));pose_error=0
            for link,op in ops.items():
                expected=rigid(poses[link]);op.Set(Gf.Matrix4d(expected.tolist()))
                read=np.asarray(UsdGeom.Xformable(op.GetAttr().GetPrim()).ComputeLocalToWorldTransform(Usd.TimeCode.Default()))
                pose_error=max(pose_error,float(abs(read-expected).max()))
            assert pose_error<1.e-8
            scene["terrain_survey"]=finish_course(stage,course,poses["course"],tmp)
            prod=rep.create.render_product("/World/PickupCamera",SIZE);rgb=rep.AnnotatorRegistry.get_annotator("rgb");rgb.attach([prod])
            for _ in range(12):app.update()
            start=time.perf_counter();rep.orchestrator.step(rt_subframes=40,delta_time=0.,wait_for_render=True)
            px=np.asarray(rgb.get_data())[:,:,:3];wall=time.perf_counter()-start
            assert px.shape==(2160,3840,3) and px[::9,::9].std()>16 and not clock.is_playing()
            file=out/("cable-detail.jpg" if detail else "crossing.jpg");Image.fromarray(px).save(file,quality=97,subsampling=0)
            meta=dict(schema="loadwise-industrial-course-camera/1",file=file.name,sha256=digest(file),width=SIZE[0],height=SIZE[1],
                      time_s=row["time_s"],seq=row["seq"],run_id=src["run_id"],mode=src["mode"],source=SOURCE.relative_to(ROOT).as_posix(),
                      source_files_sha256=src["recorded_sha256"],world_sha256=src["recorded_sha256"]["world.sdf"],
                      pose_sha256=hashlib.sha256(json.dumps(row["poses"],separators=(",",":")).encode()).hexdigest(),
                      axle_xyz_m=[row["telemetry"]["axle_"+s+"_m"] for s in ("x","y","z")],
                      surface="cover_up" if detail else "crown",last_contact_s=contacts,payload_kg=0,pose_readback_error=pose_error,
                      mechanism_sha256=digest(DIRECTORY/"mechanism.json.gz"),scene=scene,render_wall_s=wall,
                      code_sha256_lf=codes,optical_assets_sha256={n:digest(ROOT/n) for n in ASSETS},spp_setting=320,
                      renderer="Isaac Sim 6.2 PathTracing",simulation_timeline="paused")
            (out/("cable-camera.json" if detail else "camera.json")).write_text(json.dumps(meta,indent=2,allow_nan=False)+"\n",encoding="utf8",newline="\n")
            rgb.detach([prod]);prod.destroy();ctx.close_stage()
    except Exception:
        import traceback
        traceback.print_exc()
        raise
    finally:app.close()


def verify(folder,detail):
    if not __debug__:raise RuntimeError("Assertions must be enabled")
    src,course,row,contacts=data(detail);meta=json.loads((folder/("cable-camera.json" if detail else "camera.json")).read_bytes())
    assert meta["seq"]==row["seq"] and meta["time_s"]==row["time_s"] and meta["run_id"]==src["run_id"]
    assert meta["mode"]=="HOST REFERENCE" and meta["last_contact_s"]==contacts and meta["source_files_sha256"]==src["recorded_sha256"]
    assert meta["pose_sha256"]==hashlib.sha256(json.dumps(row["poses"],separators=(",",":")).encode()).hexdigest()
    assert meta["world_sha256"]==digest(SOURCE/"world.sdf") and meta["mechanism_sha256"]==digest(DIRECTORY/"mechanism.json.gz")
    for k,v in meta["code_sha256_lf"].items():assert v==hashlib.sha256((ROOT/k).read_bytes().replace(b"\r\n",b"\n")).hexdigest()
    assert meta["optical_assets_sha256"]=={n:digest(ROOT/n) for n in ASSETS}
    assert meta["sha256"]==digest(folder/meta["file"]) and jpeg_dimensions(folder/meta["file"])==SIZE
    assert meta["scene"]["terrain_survey"]["physical_patches"]==[s["name"] for s in course if s["type"]=="box"]
    return dict(run_id=src["run_id"],physical_frame=row["seq"],sim_s=row["time_s"],surface=meta["surface"],contacts=contacts,mode=meta["mode"])


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);gr=p.add_mutually_exclusive_group(required=True)
    gr.add_argument("--output",type=Path);gr.add_argument("--verify",type=Path)
    p.add_argument("--cable",action="store_true");args=p.parse_args()
    if args.output:render(args.output,args.cable)
    else:print(json.dumps(verify(args.verify,args.cable),indent=2))
