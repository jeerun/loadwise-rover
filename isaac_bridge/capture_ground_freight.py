"""Photograph the registered low-lift pallet AGV in its actual E/F floor coordinates."""
import argparse
import base64
import gzip
import hashlib
import json
import math
from pathlib import Path
import subprocess
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from isaac_bridge import capture_square_factory as studio
from isaac_bridge.check_endurance_media import jpeg_dimensions

RAW=ROOT/"results/endurance-v2/ground-freight"
OUT=ROOT/"results/endurance-review/factory-square/ground-optics"
PLATES=ROOT/"results/endurance-review/factory-square/drive-plates"
REPORT=RAW/"report.json"
CASE="occupied"
VIEWS={"pickup":20,"approach":440,"hold":940,"delivery":-1}
CODE=["isaac_bridge/capture_ground_freight.py","isaac_bridge/export_ground_freight_stage.mjs",
      "isaac_bridge/capture_square_factory.py","isaac_bridge/capture_mobile_battery.py","operator_ui/static/ground_freight_mesh.js"]
sha,read,require=studio.sha,studio.read,studio.require


def sequence():
    source=read(REPORT)
    frames=source["cases"][CASE]["frames"]
    return source["run_id"],frames


def sample(row):
    return {k:row[k] for k in ("tick","seq","time_s","x_m","y_m","yaw_rad","reason","s_m","v_m_s","command_m_s",
           "occupied","load_accepted","release_permit","pallet_xyz_m","pallet_yaw_rad","pallet_onboard","fork_top_m")}


def lens(row,kind):
    x,y=row["x_m"],row["y_m"]
    if kind=="pickup":
        return {"eye_m":[25.93,.79,.89],"aim_m":[27.59,-1.20,.42],"focal_mm":34.0}
    if kind=="approach":
        return {"eye_m":[31.92,-1.62,.86],"aim_m":[x,y,.42],"focal_mm":36.5}
    if kind=="hold":
        return {"eye_m":[38.83,-.57,.99],"aim_m":[x+.04,y,.41],"focal_mm":33.5}
    if kind=="delivery":
        return {"eye_m":[49.15,1.35,1.07],"aim_m":[x,y,.38],"focal_mm":33.0}
    # Camera moves in the unoccupied service strip, then peers through the real
    # open shutter from its original side. Floor, load and tyre contact stay in frame.
    if x<30.3:
        return {"eye_m":[x-1.70,y+2.00,1.00],"aim_m":[x+.025,y,.405],"focal_mm":30.5}
    if x<43.60:
        return {"eye_m":[x-2.15,y-2.20,1.02],"aim_m":[x+.08,y,.44],"focal_mm":32.5}
    return {"eye_m":[x+1.85,y+2.30,1.03],"aim_m":[x,y,.39],"focal_mm":35.0}


def stage_content(stage,a,rig,np):
    """Reuse the signed factory stage while removing every old optical carrier instance."""
    from pxr import Gf,Sdf,UsdGeom,UsdShade,Vt
    from isaac_bridge.factory_studio_finishes import texture_input
    from isaac_bridge.capture_mobile_battery import world
    from isaac_bridge.scout_material_studio import normal_input
    from isaac_bridge.finish import LOOKS
    hall=read(a.hall);owners=read(a.owners);old=read(ROOT/"results/endurance-review/factory-square/isaac/camera.json")
    require(sha(a.hall)==owners["stage_sha256"]==old["scene_sha256"] and
            owners["poses"]==hall["shipping_poses"] and len(owners["remove"])==9,"Wrong registered warehouse")
    excluded={i for ls in owners["remove"].values() for i in ls}
    require(len(excluded)==201 and len(hall["instances"])==9663,"Historical carrier removal incomplete")
    hall["instances"]=[v for i,v in enumerate(hall["instances"]) if i not in excluded]
    site,_=studio.registration(hall)
    # Merge geometries before creating USD so each optical part gets a distinct
    # material. All transforms remain local until read from the captured journal.
    base_geo=len(hall["geometry"]);base_mat=len(hall["materials"]);groups=rig["group_order"]+["marks"]
    hall["geometry"]+=rig["geometry"]
    for mat in rig["materials"]:
        hall["materials"].append(dict(**mat,map=rig["textures"].get(mat["albedo"])))
    for link,geo,mat,matrix in rig["instances"]:
        hall["instances"].append(["ground/"+link,base_geo+geo,base_mat+mat,matrix])
    studio.decode(hall,np)
    cache=a.scene.resolve().parent/"textures"
    details=world(stage,cache,hall,{"ground":groups},{"poses":{"ground":[[0,0,0,0,0,0,1]]*len(groups)}})
    studio.survey_finishes(stage,cache,hall,np);studio.workshop_materials(stage,cache,hall,np)
    studio.lighting(stage,site)
    def actor_texture(key):
        data=base64.b64decode(rig["textures"][key]);p=cache/(hashlib.sha256(data).hexdigest()+".png");p.write_bytes(data);return p
    for j,desc in enumerate(rig["materials"]):
        if not any(desc.get(k) for k in ("normal","albedo","roughness_map")):continue
        mat=UsdShade.Material.Get(stage,f"{LOOKS}/M{j+base_mat:03d}");shader=UsdShade.Shader.Get(stage,mat.GetPath().AppendChild("Surface"))
        if desc["normal"]:
            normal_input(mat,stage,shader,actor_texture(desc["normal"]))
            node=UsdShade.Shader.Get(stage,mat.GetPath().AppendChild("MappedSurfaceNormal"));u,v=desc["normal_scale"]
            node.GetInput("scale").Set(Gf.Vec4f(2*u,2*v,2,1));node.GetInput("bias").Set(Gf.Vec4f(-u,-v,-1,0))
        if desc.get("roughness_map"):
            texture_input(stage,mat,shader,"roughness",actor_texture(desc["roughness_map"]))
            node=UsdShade.Shader.Get(stage,mat.GetPath().AppendChild("Image_roughness"))
            node.CreateInput("scale",Sdf.ValueTypeNames.Float4).Set(Gf.Vec4f(*([desc["rough"]]*3),1))
        if desc["albedo"]:
            node=UsdShade.Shader.Get(stage,mat.GetPath().AppendChild("Image_diffuseColor"))
            node.CreateInput("scale",Sdf.ValueTypeNames.Float4).Set(Gf.Vec4f(*desc["color"],1))
        for group in groups:
            coords=[np.asarray(hall["geometry"][gi+base_geo]["uv"],dtype="float32").reshape(-1,2)
                    for g,gi,mi,_ in rig["instances"] if g==group and mi==j]
            if not coords:continue
            mesh=UsdGeom.Mesh.Get(stage,f"/World/Units/ground/{group}/Material_{base_mat+j:03d}")
            uv=np.concatenate(coords);require(len(uv)==len(mesh.GetPointsAttr().Get()),"Ground vehicle UV mismatch")
            UsdGeom.PrimvarsAPI(mesh).GetPrimvar("st").Set(Vt.Vec2fArray.FromNumpy(uv))
    # Local floor sources: broad work lights, daylight fill and a narrow
    # grazing strip that resolves the mast rollers, tines and sealed container.
    from pxr import UsdLux
    for key,eye,aim,w,h,level,color in (
        ("OutboundApron",(26.4,1.6,2.9),(28.,-.9,.5),3.2,1.5,5900.,(.89,.95,1.)),
        ("OutboundBench",(30.7,-2.4,3.),(28.6,-.7,.45),2.4,1.2,5100.,(1.,.89,.74)),
        ("GatePractical",(39.3,-1.6,3.),(40.2,1.5,.5),3.1,1.4,5800.,(.93,.97,1.)),
        ("GateClerestory",(39.8,4.1,3.35),(40.7,1.15,.5),3.4,1.7,4900.,(1.,.90,.78)),
        ("Staging",(51.3,1.7,3.15),(50.8,-1.12,.40),3.35,1.5,5900.,(1.,.94,.83)),
        ("StagingReturn",(49.8,-4.1,2.50),(50.80,-1.1,.42),2.8,1.25,5700.,(.86,.94,1.))):
        light=UsdLux.RectLight.Define(stage,"/World/GroundLighting/"+key)
        light.CreateWidthAttr(w);light.CreateHeightAttr(h);light.CreateIntensityAttr(level);light.CreateColorAttr(color)
        light.GetPrim().CreateAttribute("visibleInPrimaryRay",Sdf.ValueTypeNames.Bool).Set(False)
        light.AddTransformOp().Set(Gf.Matrix4d().SetLookAt(Gf.Vec3d(*eye),Gf.Vec3d(*aim),Gf.Vec3d(0,0,1)).GetInverse())
    return {"triangles":details["triangles"],"hall_original_sha256":sha(a.hall),"rover_groups_removed":list(owners["remove"]),
            "historic_instances_removed":len(excluded),"registered_agv_instances":len(rig["instances"]),
            "registered_agv_groups":rig["group_order"],"moving_actors":["ground AGV","120 kg pallet"],
            "ground_materials":[m["name"] for m in rig["materials"]],
            "actor_textures":{m["name"] or f"printed_{i}":{k:hashlib.sha256(base64.b64decode(rig["textures"][m[k]])).hexdigest()
                          for k in ("albedo","normal","roughness_map") if m.get(k)}
                          for i,m in enumerate(rig["materials"]) if any(m.get(k) for k in ("albedo","normal","roughness_map"))}}


def produce(a):
    import numpy as np
    from isaacsim import SimulationApp
    run,frames=sequence();rig=read(a.scene);by_tick={f["tick"]:f for f in rig["poses"]}
    require(rig["run_id"]==run and rig["report_sha256"]==sha(REPORT) and
            (a.preview or rig["mesh_source_sha256_lf"]==sha(ROOT/CODE[-1],True)),"Registered AGV source changed")
    a.out.mkdir(parents=True,exist_ok=True)
    app=SimulationApp(dict(headless=True,width=640,height=360,disable_viewport_updates=True,multi_gpu=False,renderer="PathTracing",fast_shutdown=False))
    try:
        import carb,omni.replicator.core as rep,omni.usd,omni.timeline
        from PIL import Image
        from pxr import Gf,Usd,UsdGeom
        ctx=omni.usd.get_context();ctx.new_stage();st=ctx.get_stage()
        info=stage_content(st,a,rig,np)
        timeline=omni.timeline.get_timeline_interface();timeline.pause();timeline.commit();rep.orchestrator.set_capture_on_play(False)
        cfg=carb.settings.get_settings()
        spp=24 if a.preview else 192
        settings={"rendermode":"PathTracing","post/tonemap/op":4,"post/tonemap/filmIso":200.,
                  "post/tonemap/whitepoint":6000.,"post/dof/enabled":False,"post/motionblur/enabled":False,"post/aa/op":0,
                  "pathtracing/totalSpp":spp,"pathtracing/spp":8,"pathtracing/maxBounces":7,"pathtracing/optixDenoiser/enabled":True}
        for key,value in settings.items():cfg.set("/rtx/"+key,value)
        cam=UsdGeom.Camera.Define(st,"/World/GroundCamera");camera_op=cam.AddTransformOp()
        cam.CreateHorizontalApertureAttr(36.);cam.CreateVerticalApertureAttr(20.25);cam.CreateClippingRangeAttr((.035,350.))
        nodes=[UsdGeom.Xformable(st.GetPrimAtPath("/World/Units/ground/"+g)).GetOrderedXformOps()[0] for g in rig["group_order"]]
        def position(row,key):
            obs=by_tick[row["tick"]];require(obs["seq"]==row["seq"],"Command and transform mismatch")
            for op,matrix in zip(nodes,obs["transforms"],strict=True):op.Set(Gf.Matrix4d(*matrix))
            v=lens(row,key);cm=Gf.Matrix4d().SetLookAt(Gf.Vec3d(*v["eye_m"]),Gf.Vec3d(*v["aim_m"]),Gf.Vec3d(0,0,1)).GetInverse()
            camera_op.Set(cm);cam.GetFocalLengthAttr().Set(v["focal_mm"])
            return v
        dim=(1280,720) if a.preview else (3840,2160)
        def sensor(size):
            rp=rep.create.render_product(str(cam.GetPath()),size);ann=rep.AnnotatorRegistry.get_annotator("rgb");ann.attach([rp]);return rp,ann
        product,rgb=sensor(dim)
        views={}
        for name,tick in VIEWS.items():
            row=frames[tick];v=position(row,name)
            for _ in range(6):app.update()
            rep.orchestrator.step(rt_subframes=spp//8,delta_time=0,wait_for_render=True)
            img=np.ascontiguousarray(rgb.get_data()[:,:,:3]);sub=img[::8,::8].astype(float)
            require(img.shape==(dim[1],dim[0],3) and 20<sub.mean()<235 and sub.std()>15,"Incomplete photo "+name)
            photo=a.out/(name+".jpg");Image.fromarray(img).save(photo,quality=95,subsampling=0)
            views[name]=dict(**sample(row),file=photo.name,sha256=sha(photo),dimensions=dim,camera=v,
                             channel_mean=sub.mean(axis=(0,1)).tolist(),standard_deviation=float(sub.std()))
            print("PHOTO",name,photo,"tick",row["tick"],"mean",sub.mean(),flush=True)
        rgb.detach([product]);product.destroy()
        out=dict(schema="loadwise-ground-freight-optics/1",run_id=run,case=CASE,executor="Isaac Sim 6.2 · paused replay",
                 report_sha256=sha(REPORT),native_sha256=sha(RAW/"native.json"),wire_sha256=sha(RAW/"wire.jsonl.gz"),site_sha256=sha(RAW/"site.json"),
                 geometry_source_sha256=rig["mesh_source_sha256_lf"],stage_export_sha256=sha(a.scene),source_page_at_capture=rig["source_page_sha256"],
                 sources_sha256_lf={s:sha(ROOT/s,True) for s in CODE},views=views,settings=settings,scene=info,optical_physics_steps=0,
                 gpu=subprocess.check_output(["nvidia-smi","--id=0","--query-gpu=name,driver_version,memory.total","--format=csv,noheader"],text=True).strip())
        if not a.preview:
            require(a.ffmpeg and a.ffmpeg.is_file(),"FFmpeg binary required for the registered film")
            out["movie"]=movie(a,app,rep,cfg,position,sensor,frames,np)
        require(not timeline.is_playing(),"Optical clock advanced independently")
        (a.out/"camera.json").write_bytes((json.dumps(out,indent=2,allow_nan=False)+"\n").encode())
        print("COMPLETE",a.out,flush=True)
    finally:app.close()


def movie(a,app,rep,cfg,position,sensor,frames,np):
    dim=(1920,1080);fps=25
    cfg.set("/rtx/rendermode","RealTimePathTracing");cfg.set("/rtx/post/aa/op",4)
    for _ in range(12):app.update()
    require(cfg.get("/rtx/rendermode")=="RealTimePathTracing","Expected native RT2")
    product,rgb=sensor(dim)
    selected=frames[::2]
    dest=a.out/"passage.mp4"
    proc=subprocess.Popen([str(a.ffmpeg),"-hide_banner","-loglevel","error","-y","-f","rawvideo","-pix_fmt","rgb24",
                           "-s","1920x1080","-r",str(fps),"-i","-","-an","-c:v","libx264","-preset","veryfast",
                           "-crf","18","-pix_fmt","yuv420p","-movflags","+faststart",str(dest)],stdin=subprocess.PIPE)
    history=[]
    try:
        for i,row in enumerate(selected):
            v=position(row,"movie")
            if i==0 or any(selected[i-1]["x_m"]<cut<=row["x_m"] for cut in (30.3,43.60)):
                for _ in range(8):app.update()
            rep.orchestrator.step(rt_subframes=2,delta_time=0,wait_for_render=True)
            px=np.ascontiguousarray(rgb.get_data()[:,:,:3]);require(px.shape==(1080,1920,3),"Incomplete film shutter")
            proc.stdin.write(px.tobytes())
            history.append(dict(**sample(row),camera=v))
            if i%50==0:print("FILM",i+1,"/",len(selected),row["time_s"],flush=True)
    finally:
        proc.stdin.close();code=proc.wait();rgb.detach([product]);product.destroy()
    require(code==0,"Encoder failed")
    return dict(file=dest.name,sha256=sha(dest),dimensions=dim,fps=fps,frames=history,mode="RealTimePathTracing",aa=4,
                start_s=selected[0]["time_s"],end_s=selected[-1]["time_s"],frame_count=len(history),bytes=dest.stat().st_size)


def verify(folder):
    r=read(folder/"camera.json");run,frames=sequence()
    require(r["run_id"]==run and r["case"]==CASE and r["report_sha256"]==sha(REPORT) and r["native_sha256"]==sha(RAW/"native.json")
            and r["wire_sha256"]==sha(RAW/"wire.jsonl.gz") and r["site_sha256"]==sha(RAW/"site.json"),"Wrong source registration")
    require(r["sources_sha256_lf"]=={s:sha(ROOT/s,True) for s in CODE} and r["geometry_source_sha256"]==sha(ROOT/CODE[-1],True)
            and r["optical_physics_steps"]==0 and r["settings"]["rendermode"]=="PathTracing" and "5080" in r["gpu"],"Wrong source or optics")
    require(len(r["scene"]["rover_groups_removed"])==9 and r["scene"]["historic_instances_removed"]==201 and set(r["views"])==set(VIEWS),"Wrong actor")
    for name,ix in VIEWS.items():
        row=frames[ix];view=r["views"][name];path=folder/view["file"]
        require(all(view[k]==v for k,v in sample(row).items()) and view["camera"]==lens(row,name) and
                sha(path)==view["sha256"] and jpeg_dimensions(path)==tuple(view["dimensions"])==(3840,2160),"Wrong exposure "+name)
    m=r["movie"];path=folder/m["file"];require(m["sha256"]==sha(path) and path.stat().st_size==m["bytes"] and
        m["dimensions"]==[1920,1080] and m["fps"]==25 and m["mode"]=="RealTimePathTracing" and m["frame_count"]==len(frames[::2]),"Wrong movie")
    for row,shot in zip(frames[::2],m["frames"],strict=True):
        require(all(shot[k]==v for k,v in sample(row).items()) and shot["camera"]==lens(row,"movie"),"Wrong film frame")
    print("PASS",run,"four native UHD path-traced photographs,",m["frame_count"],"registered native 1080p RT2 shutters")


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--scene",type=Path,default=ROOT/"build/ground-rtx/agv.json.gz")
    cli.add_argument("--hall",type=Path,default=ROOT/"build/square-documentary/final-model.json.gz")
    cli.add_argument("--owners",type=Path,default=ROOT/"build/square-drive/owners.json")
    cli.add_argument("--out",type=Path,default=OUT);cli.add_argument("--ffmpeg",type=Path)
    cli.add_argument("--preview",action="store_true");cli.add_argument("--check",action="store_true")
    args=cli.parse_args()
    if args.preview and args.out==OUT:cli.error("Choose a separate preview folder.")
    if args.check:verify(args.out)
    else:produce(args)
