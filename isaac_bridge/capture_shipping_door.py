"""Photograph the measured QNX-authorized E-to-F carrier passage with Isaac RTX."""
import argparse
import csv
import gzip
import hashlib
import json
import math
from pathlib import Path
import subprocess
import sys
import time
import traceback

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from isaac_bridge.capture_mobile_battery import sha
from isaac_bridge.check_endurance_media import jpeg_dimensions

TRIAL=ROOT/"results/endurance-v2/shipping-door/nominal"
ARCHIVE=ROOT/"results/endurance-review/shipping-door/isaac"
SPEC=ROOT/"sim/shipping_f.json"
CAMERAS={
    "passage":dict(eye_m=[38.0,2.56,1.39],aim_m=[42.68,1.54,1.72],focal_mm=20.6),
    "carrier":dict(eye_m=[44.84,.32,.80],aim_m=[42.55,1.55,.38],focal_mm=31.5),
    "dispatch":dict(eye_m=[54.31,3.83,2.05],aim_m=[49.0,-1.50,1.28],focal_mm=20.0),
}
CODE=("isaac_bridge/capture_shipping_door.py","isaac_bridge/export_shipping_door_stage.mjs",
      "isaac_bridge/capture_mobile_battery.py","isaac_bridge/product_motion.py","isaac_bridge/factory_studio_finishes.py",
      "isaac_bridge/scout_material_studio.py","isaac_bridge/finish.py","operator_ui/static/shipping_f_optics.js",
      "operator_ui/static/shipping_f_van.js","operator_ui/static/factory_interior.js",
      "operator_ui/static/factory_annex.js","operator_ui/static/outbound_hall.js","isaac_bridge/stockroom_finish.py")
MODEL_ASSETS=("operator_ui/static/endurance-v2.json.gz","operator_ui/static/carrier-front.json.gz",
              "results/factory-studio/layout.json.gz","operator_ui/mixed_dispatch.json","operator_ui/factory_annex.json")


def check(condition,message):
    if not condition:raise ValueError(message)


def read(p):
    raw=p.read_bytes()
    if p.suffix==".gz":raw=gzip.decompress(raw)
    return json.loads(raw)


def sample(folder):
    """Select one shutter using physical position and the actual native CROSS reply."""
    p=read(folder/"poses.json.gz");trial=read(folder/"trial.json");wire=read(folder/"wire.json.gz")
    native=read(folder/"native.json")
    check(native["mode"]==trial["mode"]=="QNX" and native["guest_identity"]["system"]=="QNX"
          and native["guest_identity"]["release"]=="8.0.0" and native["run_id"]==trial["run_id"] and
          native["world_sha256"]==sha(folder/"world.sdf") and native["verified_elf_sha256"]==native["build"]["elf_sha256"]
          and native["build"]["site_sha256"]==sha(SPEC) and native["exit_code"]==0 and native["host_fallback"] is None,
          "A clean authenticated native Shipping F run is required")
    with (folder/"trace.csv").open(encoding="utf8",newline="") as f:
        rows={int(r["tick"]):r for r in csv.DictReader(f)}
    by_seq={int(w["command"].split()[3]):w for w in wire if w["command"]}
    gate=read(SPEC)["door"]
    idx=p["link_order"]["rover"].index("base")
    frames=[frame for frame in p["frames"] if rows[frame["tick"]]["phase"]=="CROSS"]
    check(frames and p["run_id"]==trial["run_id"],"Unregistered run or no native crossing frame")
    f=min(frames,key=lambda frame:abs(frame["poses"]["rover"][idx][0]-gate["center_xy_m"][0]))
    tick=f["tick"];r=rows[tick];words=by_seq[tick]["command"].split();x0=gate["center_xy_m"][0]
    check(by_seq[tick]["applied_source"]=="CONTROLLER" and words[:4]==["LWDOOR1","C",p["run_id"],str(tick)]
          and words[7]=="CROSS" and float(words[4])>0 and
          abs(float(r["x_m"])-x0)<.04 and float(r["vehicle_rear_m"])<x0<float(r["vehicle_front_m"]) and
          float(r["leaf_bottom_m"])>float(r["vehicle_top_m"]) and int(r["latch_engaged"])==1 and
          math.isclose(float(r["time_s"]),f["time_s"],abs_tol=1e-7),"Shutter lacks clear, locked, occupied and permitted doorway")
    facts={k:r[k] for k in ("phase","drive_target_mps","door_target_m","pin_target_m","leaf_bottom_m","vehicle_top_m",
          "vehicle_front_m","vehicle_rear_m","beam_occupied","latch_engaged","door_stroke_m","gate_x_m","x_m","y_m","speed_mps")}
    inputs={n:sha(folder/n) for n in ("world.sdf","site.json","trial.json","native.json","wire.json.gz","poses.json.gz","trace.csv","actuation.json.gz")}
    check(all(inputs[n]==trial["files"][n] for n in inputs if n!="trial.json"),"Source trial artifact changed")
    return p["run_id"],p["link_order"],f,dict(physical=facts,command=by_seq[tick]["command"],source_sha256=inputs,
                layout_sha256=sha(SPEC),pose_sha256=hashlib.sha256(json.dumps(f["poses"],sort_keys=True,separators=(",",":")).encode()).hexdigest())


def dress(stage,cache,model):
    """Light the existing hall geometry; add overhead roof fabric above the shared workcell."""
    from pxr import Gf,Sdf,UsdGeom,UsdLux,UsdShade
    from isaac_bridge.finish import block,bar,material,bind
    from isaac_bridge.factory_studio_finishes import texture_input
    from isaac_bridge.stockroom_finish import material_images,bay_label
    for i in range(3):stage.RemovePrim(f"/World/Light_{i}")
    dome=UsdLux.DomeLight.Get(stage,"/World/Overhead")
    dome.CreateIntensityAttr(185.)
    truss=material(stage,"ShippingRoofSteel",(.20,.24,.24),.55,.45)
    tile=material(stage,"ShippingCeiling",(.63,.66,.64),.63,.18)
    diffuser=material(stage,"ShippingDiffuse",(.80,.85,.84),.38,.05,(2.8,3.,3.1))
    z=4.66; west,east=12.6,54.58; south,north=-5.55,9.35
    for j in range(22):
        width=(east-west)/22;x=west+(j+.5)*width
        block(stage,f"/World/OpticalRoof/Panel{j}",(x,1.90,z+.13),(width-.012,14.90,.064),tile)
    for tag,y in (("South",south),("North",north)):
        h0=3.63 if tag=="South" else 4.00
        block(stage,f"/World/OpticalRoof/{tag}Fascia",((west+east)/2,y,(h0+z+.23)/2),
              (east-west,.095,z+.23-h0),tile)
        for j in range(24):
            x=west+(east-west)*j/23
            block(stage,f"/World/OpticalRoof/{tag}Mullion{j}",(x,y+(.059 if tag=="South" else -.059),(h0+z)/2),
                  (.043,.035,z-h0),truss)
    block(stage,"/World/OpticalRoof/WestFascia",(west,1.90,4.2),(.1,14.90,1.35),tile)
    block(stage,"/World/OpticalRoof/EastFascia",(east,1.90,4.2),(.1,14.90,1.35),tile)
    block(stage,"/World/OpticalRoof/PortalTransom",(42.6,1.90,4.23),(.09,14.90,1.18),tile)
    for i,x in enumerate((14.1,18.0,21.8,25.6,29.4,33.2,37.0,40.8,44.6,48.4,52.2)):
        for which,h in (("Upper",z+.055),("Lower",z-.275)):
            block(stage,f"/World/OpticalRoof/{which}{i}",(x,(north+south)/2,h),(.095,north-south,.085),truss)
        for j in range(21):
            y=south+j*(north-south)/21;dy=(north-south)/21
            bar(stage,f"/World/OpticalRoof/Diagonal{i}_{j}",(x,y,z+(.04 if j%2 else -.26)),
                (x,y+dy,z+(-.26 if j%2 else .04)),.030,.029,truss)
        for j,y in enumerate((-2.15,3.80,7.10)):
            block(stage,f"/World/OpticalRoof/Canopy{i}_{j}",(x,y,z-.335),(.21,1.20,.060),truss)
            block(stage,f"/World/OpticalRoof/Louver{i}_{j}",(x,y,z-.370),(.167,1.16,.010),diffuser)
    generated={}
    for i,v in enumerate(model["materials"]):
        key={"Shipping / kraft":"KraftA","Shipping / timber":"WoodB"}.get(v["name"])
        if key:
            m=UsdShade.Material.Get(stage,f"/World/GuardianFinish/M{i:03d}")
            shader=UsdShade.Shader.Get(stage,m.GetPath().AppendChild("Surface"))
            for field,image in material_images(cache,key,v["color"],v["rough"]).items():
                texture_input(stage,m,shader,field,image,field=="diffuseColor")
                generated[image.name]=sha(image)
    for i,entry in enumerate(v for v in read(SPEC)["fixtures"] if v["kind"]=="pallet"):
        x,y=entry["center_xy_m"];w,d,h=entry["size_m"];y+=d*(.235+.225)+.0022
        x+=w*.235;z=h-.20;hw,hh=.083,.039
        image=bay_label(cache,"F",i+1);generated[image.name]=sha(image)
        label=material(stage,f"FreightMark{i}",(1,1,1),.70)
        texture_input(stage,label,UsdShade.Shader.Get(stage,label.GetPath().AppendChild("Surface")),"diffuseColor",image,True)
        quad=UsdGeom.Mesh.Define(stage,f"/World/FreightPrinting/Label{i}")
        quad.CreatePointsAttr([(x+hw,y,z-hh),(x-hw,y,z-hh),(x-hw,y,z+hh),(x+hw,y,z+hh)])
        quad.CreateFaceVertexCountsAttr([4]);quad.CreateFaceVertexIndicesAttr([0,1,2,3])
        quad.CreateSubdivisionSchemeAttr("none")
        UsdGeom.PrimvarsAPI(quad).CreatePrimvar("st",Sdf.ValueTypeNames.TexCoord2fArray,"vertex").Set([(0,0),(1,0),(1,1),(0,1)])
        bind(quad.GetPrim(),label)
    lamps=(("PortalWest",(40.9,-1.85,3.75),(42.6,1.48,.58),2.6,1.5,3500.,(.99,.91,.80)),
           ("RaisedDoorFill",(39.65,3.60,3.55),(42.60,2.33,1.49),2.35,1.6,2900.,(.93,.96,1.)),
           ("CaseKey",(44.7,-.48,2.65),(42.64,1.50,.40),1.40,.80,1400.,(1.,.94,.84)),
           ("AisleFill",(46.1,3.32,3.4),(42.7,1.65,.72),2.6,1.55,2700.,(.81,.91,1.)),
           ("ReceivingClerestory",(49.,7.2,3.55),(46.,1.8,.45),3.4,1.2,3900.,(.88,.94,1.)),
           ("RearService",(53.35,-2.2,3.7),(50.0,-4.27,1.48),2.8,1.95,5700.,(1.,.95,.86)),
           ("LorrySide",(48.6,-2.4,3.7),(48.9,-4.22,1.34),3.3,1.05,3100.,(.83,.91,1.)),
           ("PrecedingAisle",(34.5,3.2,3.95),(33.6,1.4,.85),3.4,1.2,3900.,(.98,.94,.85)))
    for name,eye,aim,width,height,power,color in lamps:
        lamp=UsdLux.RectLight.Define(stage,"/World/ShippingLights/"+name)
        lamp.CreateIntensityAttr(power);lamp.CreateColorAttr(color);lamp.CreateWidthAttr(width);lamp.CreateHeightAttr(height)
        lamp.GetPrim().CreateAttribute("visibleInPrimaryRay",Sdf.ValueTypeNames.Bool).Set(False)
        lamp.AddTransformOp().Set(Gf.Matrix4d().SetLookAt(Gf.Vec3d(*eye),Gf.Vec3d(*aim),Gf.Vec3d(0,0,1)).GetInverse())
    return dict(roof_height_m=4.66,roof_bounds_xy_m=[west,east,south,north],sources=[l[0] for l in lamps],generated_print_sha256=generated)


def capture(a):
    from isaacsim import SimulationApp
    rid,order,frame,evidence=sample(TRIAL)
    model=read(a.scene)
    check(model["source"]["run_id"]==rid and model["source"]["tick"]==frame["tick"],"Optics refer to an unrelated shutter")
    for who in ("rover","gate"):
        check(model["source"]["binds"][who]==frame["poses"][who],"Physical and optical transforms differ for "+who)
    app=SimulationApp(dict(headless=True,width=640,height=360,disable_viewport_updates=True,multi_gpu=False,
                           renderer="PathTracing",fast_shutdown=False))
    try:
        import carb,numpy as np,omni.replicator.core as rep,omni.timeline,omni.usd
        from PIL import Image
        from pxr import Gf,Usd,UsdGeom
        from isaac_bridge.capture_mobile_battery import world
        ctx=omni.usd.get_context();ctx.new_stage();stage=ctx.get_stage()
        cache=a.scene.resolve().parent/"shipping-textures"
        witness=world(stage,cache,model,order,frame)
        lighting=dress(stage,cache,model)
        clock=omni.timeline.get_timeline_interface();clock.pause();clock.commit();rep.orchestrator.set_capture_on_play(False)
        dim=(1440,810) if a.preview else (3840,2160);spp=40 if a.preview else 256
        settings={"rendermode":"PathTracing","post/tonemap/op":4,"post/tonemap/filmIso":200.0,
                  "post/tonemap/whitepoint":6200.,"post/aa/op":0,"post/dof/enabled":False,"post/motionblur/enabled":False,
                  "pathtracing/totalSpp":spp,"pathtracing/spp":8,"pathtracing/maxBounces":7,"pathtracing/optixDenoiser/enabled":True}
        cfg=carb.settings.get_settings()
        for k,val in settings.items():cfg.set("/rtx/"+k,val)
        cam=UsdGeom.Camera.Define(stage,"/World/ShippingShutter");op=cam.AddTransformOp()
        cam.CreateHorizontalApertureAttr(36.);cam.CreateVerticalApertureAttr(20.25);cam.CreateClippingRangeAttr((.040,150.))
        rp=rep.create.render_product(str(cam.GetPath()),dim);rgb=rep.AnnotatorRegistry.get_annotator("rgb");rgb.attach([rp])
        shots={};a.out.mkdir(parents=True,exist_ok=True)
        for name,c in CAMERAS.items():
            eye=Gf.Vec3d(*c["eye_m"]);aim=Gf.Vec3d(*c["aim_m"])
            matrix=Gf.Matrix4d().SetLookAt(eye,aim,Gf.Vec3d(0,0,1)).GetInverse()
            op.Set(matrix);cam.CreateFocalLengthAttr(c["focal_mm"])
            fr=cam.GetCamera(Usd.TimeCode.Default()).frustum
            proj=np.asarray(fr.ComputeViewMatrix())@np.asarray(fr.ComputeProjectionMatrix())
            box=UsdGeom.BBoxCache(Usd.TimeCode.Default(),["default","render"])
            bounds={}
            for who in ("rover","gate"):
                points=[]
                for link in order[who]:
                    bound=box.ComputeWorldBound(stage.GetPrimAtPath(f"/World/Units/{who}/{link}")).ComputeAlignedRange()
                    if not bound.IsEmpty():points.extend([*bound.GetCorner(i),1.] for i in range(8))
                clip=np.array(points)@proj
                uv=(clip[:,:2]/clip[:,3,None])*[.5,-.5]+.5
                bounds[who]=[uv.min(axis=0).tolist(),uv.max(axis=0).tolist()]
            b0,b1=bounds["rover"]
            check(min(b0)>.015 and max(b1)<.985,"Vehicle silhouette outside frame: "+str(bounds))
            for _ in range(8):app.update()
            start=time.perf_counter();rep.orchestrator.step(rt_subframes=spp//8,delta_time=0,wait_for_render=True)
            elapsed=time.perf_counter()-start;px=np.ascontiguousarray(rgb.get_data()[:,:,:3])
            sample_px=px[::8,::8].astype(np.float64)
            check(px.shape==(dim[1],dim[0],3) and not clock.is_playing() and 15<sample_px.mean()<235 and
                  sample_px.std()>18,"Invalid native RGB shutter")
            photo=a.out/(name+".jpg");Image.fromarray(px).save(photo,quality=96,subsampling=0)
            shots[name]=dict(file=photo.name,sha256=sha(photo),camera=c,matrix=np.asarray(matrix).tolist(),
                          bounds_uv=bounds,render_wall_s=round(elapsed,4),channel_mean=sample_px.mean(axis=(0,1)).tolist())
            print("Wrote",photo,dim,"in",round(elapsed,2),"s",flush=True)
        receipt=dict(schema="loadwise-shipping-door-isaac/1",run_id=rid,tick=frame["tick"],time_s=frame["time_s"],
            mode="RECORDED REPLAY",optical_physics_steps=0,physical=evidence,geometry=sha(a.scene),light_rig=lighting,
            source_page_at_capture=model["source_page_sha256"],parked_van=model["parked_van"],settings=settings,dimensions=dim,views=shots,
            model_inputs_sha256={s:sha(ROOT/s) for s in MODEL_ASSETS},
            gpu=subprocess.check_output(["nvidia-smi","--id=0","--query-gpu=name,driver_version,memory.total","--format=csv,noheader"],text=True).strip(),
            source_sha256_lf={s:sha(ROOT/s,True) for s in CODE},**witness)
        (a.out/"camera.json").write_text(json.dumps(receipt,indent=2,allow_nan=False)+"\n",encoding="utf8",newline="\n")
        rgb.detach([rp]);rp.destroy()
    except BaseException:
        traceback.print_exc()
        raise
    finally:app.close()


def verify(folder):
    rid,order,f,expected=sample(TRIAL);r=read(folder/"camera.json")
    check(r["run_id"]==rid and r["tick"]==f["tick"] and r["time_s"]==f["time_s"] and r["physical"]==expected and
          r["mode"]=="RECORDED REPLAY" and r["optical_physics_steps"]==0,"Unregistered photographic claim")
    check(r["link_pose"]=={who+"/"+link:p for who,links in order.items() for link,p in zip(links,f["poses"][who],strict=True)}
          and r["max_matrix_error"]<1e-9 and r["dimensions"]==[3840,2160] and r["settings"]["rendermode"]=="PathTracing"
          and r["settings"]["pathtracing/totalSpp"]==256,"Missing native UHD link registration")
    check(r["source_sha256_lf"]=={s:sha(ROOT/s,True) for s in CODE} and
          r["model_inputs_sha256"]=={s:sha(ROOT/s) for s in MODEL_ASSETS} and
          all(sha(ROOT/s)==v for s,v in r["texture_sha256"].items()),"Appearance source changed")
    lo,hi=r["parked_van"]["bounds_xyz_m"];site=read(SPEC)
    check(r["parked_van"]["role"]=="Parked optical scenery" and r["parked_van"]["meshes"]>100 and
          site["bounds_xy_m"][0]<lo[0]<hi[0]<site["bounds_xy_m"][1] and
          site["bounds_xy_m"][2]<lo[1]<hi[1]<site["aisle_bounds_xy_m"][2] and
          abs(lo[2])<.001 and hi[2]>2.3,"Unregistered parked scenery")
    for name,c in CAMERAS.items():
        shot=r["views"][name];path=folder/(name+".jpg");b0,b1=shot["bounds_uv"]["rover"]
        check(shot["file"]==path.name and shot["camera"]==c and sha(path)==shot["sha256"] and
              jpeg_dimensions(path)==(3840,2160) and min(b0)>.015 and max(b1)<.985,"Changed or cropped native exposure")
    print("PASS",len(CAMERAS),"4K RTX shutters at native sample",r["tick"],r["time_s"],"s",rid)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scene",type=Path,default=ROOT/"build/shipping-isaac/model.json.gz")
    parser.add_argument("--out",type=Path,default=ARCHIVE)
    group=parser.add_mutually_exclusive_group();group.add_argument("--preview",action="store_true")
    group.add_argument("--check",action="store_true");group.add_argument("--tick",action="store_true")
    a=parser.parse_args()
    if a.preview and a.out==ARCHIVE:parser.error("Choose a separate build directory for previews")
    if a.check:verify(a.out)
    elif a.tick:print(sample(TRIAL)[2]["tick"])
    else:capture(a)
