"""Shoot the full stock inventory, selected truck poses and one continuous native delivery."""
import argparse
import csv
import gzip
import hashlib
import json
import os
import subprocess
import sys
import time
import uuid
from pathlib import Path
from xml.etree import ElementTree as ET

from isaac_bridge.capture_shipping_stock import BASE, STOCK, OUT as LEGACY
from isaac_bridge.capture_square_factory import read, require, sha
from isaac_bridge.check_endurance_media import jpeg_dimensions
from isaac_bridge.shipping_stock_picks import photographic_picks, verify_picks
from gazebo_bridge.shipping_matrix_world import world

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/"results/endurance-review/pallet-rack"
RAW=ROOT/"results/endurance-v2/shipping-pallet-matrix"
REFERENCE="F-N2-L3-B5"
CODE=("capture_pallet_rack.py","pallet_rack_optics.py","pallet_shipping_scene.py","capture_shipping_stock.py",
      "capture_mobile_battery.py","capture_square_factory.py","mixed_floor_studio.py","forklift_casting.py",
      "product_motion.py","shipping_stock_picks.py","finish.py","industrial_vehicle.py")


def sources():
    return {n:sha(ROOT/"isaac_bridge"/n,True) for n in CODE}


def write(path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(value,indent=2,allow_nan=False)+"\n",encoding="utf8",newline="\n")


def native(slot):
    folder=RAW/slot
    t=read(folder/"trial.json")
    poses=read(folder/"poses.json.gz")
    with (folder/"trace.csv").open(encoding="utf8",newline="") as stream:
        rows=list(csv.DictReader(stream))
    require(t["mode"]=="QNX" and poses["run_id"]==t["run_id"] and t["slot"]==slot and
            all(sha(folder/f)==t["files"][f] for f in ("world.sdf","poses.json.gz","trace.csv","wire.json.gz")),
            "Unregistered or incomplete native source "+slot)
    require(len(poses["frames"])==len(rows) and all(f["seq"]==int(r["seq"]) and
            abs(f["time_s"]-float(r["time_s"]))<1e-8 for f,r in zip(poses["frames"],rows)),
            "Pose and command clocks differ")
    return t,poses,rows


def exposures(rows):
    def choose(phases,fraction):
        candidates=[i for i in range(0,len(rows),2) if rows[i]["phase"] in phases]
        return candidates[round((len(candidates)-1)*fraction)] if candidates else len(rows[::2])*2-2
    return {"entry":choose(("APPROACH",),.98),"carry":choose(("RETRACT",),.78),
            "placed":choose(("PARKED",),.10)}


class Camera:
    def __init__(self,app,stage,rep,cfg):
        from pxr import UsdGeom
        self.app,self.rep,self.cfg=app,rep,cfg
        self.camera=UsdGeom.Camera.Define(stage,"/World/PickingCamera")
        self.op=self.camera.AddTransformOp()
        self.camera.CreateHorizontalApertureAttr(36.)
        self.camera.CreateVerticalApertureAttr(20.25)
        self.camera.CreateClippingRangeAttr((.04,180.))
        self.rp=None
        for k,v in {"rendermode":"PathTracing","post/tonemap/op":4,"post/tonemap/filmIso":200.,
                    "post/tonemap/whitepoint":6150.,"post/dof/enabled":False,"post/motionblur/enabled":False,
                    "post/aa/op":0,"pathtracing/maxBounces":7,"pathtracing/optixDenoiser/enabled":True}.items():
            cfg.set("/rtx/"+k,v)

    def look(self,eye,aim,focal):
        import numpy as np
        from pxr import Gf,Usd
        mat=Gf.Matrix4d().SetLookAt(Gf.Vec3d(*eye),Gf.Vec3d(*aim),Gf.Vec3d(0,0,1)).GetInverse()
        self.op.Set(mat)
        self.camera.CreateFocalLengthAttr(focal)
        fr=self.camera.GetCamera(Usd.TimeCode.Default()).frustum
        clip=np.asarray(fr.ComputeViewMatrix())@np.asarray(fr.ComputeProjectionMatrix())
        return dict(eye_m=eye,aim_m=aim,focal_mm=focal,camera_matrix_world=np.asarray(mat).tolist(),world_to_clip=clip.tolist())

    def setup(self,dim,spp,depth=False):
        self.close()
        self.dim,self.spp=dim,spp
        self.cfg.set("/rtx/pathtracing/totalSpp",spp)
        self.cfg.set("/rtx/pathtracing/spp",8)
        self.rp=self.rep.create.render_product(str(self.camera.GetPath()),dim)
        self.ann=self.rep.AnnotatorRegistry.get_annotator("rgb")
        self.ann.attach([self.rp])
        self.depth=None
        if depth:
            self.depth=self.rep.AnnotatorRegistry.get_annotator("distance_to_image_plane")
            self.depth.attach([self.rp])
        for _ in range(14):
            self.app.update()
        self.rep.orchestrator.step(rt_subframes=4,delta_time=0,wait_for_render=True)

    def frame(self):
        import numpy as np
        self.rep.orchestrator.step(rt_subframes=max(1,self.spp//8),delta_time=0,wait_for_render=True)
        return np.ascontiguousarray(self.ann.get_data()[:,:,:3])

    def photo(self,path):
        from PIL import Image
        px=self.frame()
        sample=px[::10,::10]
        require(px.shape==(self.dim[1],self.dim[0],3) and 20<sample.mean()<229 and sample.std()>17,"Bad exposure")
        path.parent.mkdir(parents=True,exist_ok=True)
        Image.fromarray(px).save(path,quality=94,subsampling=0)
        return dict(file=path.name,sha256=sha(path),dimensions=list(self.dim),spp=self.spp)

    def close(self):
        if self.rp:
            self.ann.detach([self.rp])
            if self.depth:
                self.depth.detach([self.rp])
            self.rp.destroy()
            self.rp=None


def overview(cam,slots,out,preview):
    import numpy as np
    wide=cam.look([48.25,-.79,2.37],[48.71,7.32,1.77],26.2)
    cam.setup((1280,720) if preview else (3840,2160),32 if preview else 160,True)
    wide.update(cam.photo(out/"rack.jpg"))
    mm=np.asarray(cam.depth.get_data()).reshape(cam.dim[1],cam.dim[0])
    dep=np.rint(np.where(np.isfinite(mm)&(mm>0)&(mm<65.534),mm,0.)*1000).astype("<u2")
    df=out/"rack-depth.u16.gz"
    df.write_bytes(gzip.compress(dep.tobytes(),compresslevel=6,mtime=0))
    q=photographic_picks(np,slots,np.array(wide["camera_matrix_world"]),np.array(wide["world_to_clip"]),
                         wide["focal_mm"],cam.dim,dep)
    q.update(depth_file=df.name,depth_sha256=sha(df),image_sha256=wide["sha256"])
    write(out/"picks.json",q)
    wide.update(picks_file="picks.json",picks_sha256=sha(out/"picks.json"))
    require(all(i["visible"] for i in q["items"]),"Reframe until all 30 cartons are visible")
    close=cam.look([44.65,3.73,.85],[46.56,7.29,.73],34.)
    close.update(cam.photo(out/"pocket-detail.jpg"))
    return dict(rack=wide,pockets=close)


def capture(args):
    started_ns=time.time_ns()
    import numpy as np
    from isaacsim import SimulationApp
    from isaac_bridge.pallet_rack_optics import assemble,location
    from isaac_bridge.product_motion import rigid
    historical=read(LEGACY/"camera.json")
    require(sha(BASE)==historical["base_scene_sha256"] and sha(STOCK)==historical["stock_export_sha256"],"Unknown optical base")
    require(not args.slots or len(args.slots)==1,"Each photographed bay needs its own Kit process")
    source=sources()
    slot=args.slots[0] if args.slots else REFERENCE
    geometry=world(.001,slot)
    sdf=ET.fromstring(geometry)
    order,initial=[],[]
    if args.slots:
        _,poses,_=native(slot)
        order=poses["link_order"]["rover"]
        initial=poses["frames"][0]["poses"]["rover"]
    args.out.mkdir(parents=True,exist_ok=True)
    cache=ROOT/"build/pallet-rack-textures"/hashlib.sha256((str(args.out.resolve())+slot+str(bool(args.slots))).encode()).hexdigest()[:16]
    app=SimulationApp(dict(headless=True,width=640,height=360,disable_viewport_updates=True,renderer="PathTracing",
                           multi_gpu=False,fast_shutdown=True))
    try:
        import carb,omni.replicator.core as rep,omni.timeline,omni.usd
        from pxr import Gf
        from isaacsim.core.version import get_version
        ctx=omni.usd.get_context()
        ctx.new_stage()
        stage=ctx.get_stage()
        stock=read(STOCK)
        slots,_,ops,receiver=assemble(stage,cache,read(BASE),stock,sdf,slot,order,initial)
        timeline=omni.timeline.get_timeline_interface()
        timeline.pause()
        timeline.commit()
        rep.orchestrator.set_capture_on_play(False)
        cam=Camera(app,stage,rep,carb.settings.get_settings())
        base=dict(renderer="PathTracing",isaac_version=list(get_version()),optical_physics_steps=0,
                  gpu=subprocess.check_output(["nvidia-smi","--id=0","--query-gpu=name,driver_version","--format=csv,noheader"],text=True).strip(),
                  source_sha256_lf=source,hall_sha256=sha(BASE),stock_sha256=sha(STOCK))
        if not args.slots:
            views=overview(cam,slots,args.out,args.preview)
            write(args.out/"camera.json",dict(base,schema="loadwise-palletized-rack-shutter/1",world_slot=slot,
                  world_sha256=hashlib.sha256(geometry).hexdigest(),slots=slots,views=views))
        else:
            def apply(key,values):
                for op,value in zip(ops[key],values,strict=True):
                    op.Set(Gf.Matrix4d(*rigid(value).ravel()))
            for address in args.slots:
                t,poses,rows=native(address)
                run_sdf=ET.parse(RAW/address/"world.sdf").getroot()
                require((RAW/address/"world.sdf").read_bytes()==world(.001,address),"Different installation")
                key=next(f"sku{i:02d}" for i,s in enumerate(slots) if s["id"]==address)
                receiver.Set(Gf.Vec3d(*location(run_sdf,"receiver")))
                folder=args.out/"slots"/address
                frames=poses["frames"]
                x=t["registration"]["start_xy_m"][0]
                # Frame the full 3.14 m mast at both end stops and the wheel contact patch.
                # A low camera beside the aisle keeps the retraction leg readable in profile.
                side=1 if x<48.7 else -1
                eye=[x+side*5.66,2.40,2.04]
                aim=[x,5.49,1.60]
                focal=25.
                lens=cam.look(eye,aim,focal)
                from pxr import UsdLux,Sdf
                light=UsdLux.RectLight.Define(stage,"/World/WorkcellBounce")
                light.CreateWidthAttr(3.2)
                light.CreateHeightAttr(2.6)
                light.CreateIntensityAttr(1900.)
                light.CreateColorAttr((.90,.95,1.))
                light.GetPrim().CreateAttribute("visibleInPrimaryRay",Sdf.ValueTypeNames.Bool).Set(False)
                light.MakeMatrixXform().Set(Gf.Matrix4d().SetLookAt(Gf.Vec3d(x+side*2.8,3.62,4.1),
                                            Gf.Vec3d(*aim),Gf.Vec3d(0,0,1)).GetInverse())
                def move(index):
                    vals=frames[index]["poses"]
                    apply("rover",vals["rover"])
                    apply(key,[vals["selected_carton"][0],vals["pallet"][0]])
                from pxr import Usd,UsdGeom
                units=stage.GetPrimAtPath("/World/Units")
                addresses={s["id"]:f"sku{i:02d}" for i,s in enumerate(slots)}
                def centers():
                    result={}
                    for stock_id,group in addresses.items():
                        bodies={}
                        for link,label in (("box","carton"),("pallet","pallet")):
                            xf=UsdGeom.Xformable(units.GetChild(group).GetChild(link))
                            position=xf.ComputeLocalToWorldTransform(Usd.TimeCode.Default()).ExtractTranslation()
                            bodies[label+"_world_xyz_m"]=list(position)
                        result[stock_id]=bodies
                    return result
                isolate=dict(slot=address,slots_in_process=[address],process_pid=os.getpid(),process_start_utc_ns=started_ns,
                             process_instance=uuid.uuid4().hex,stock_positions={},
                             carton_link_count=sum(bool(p.GetChild("box")) for p in units.GetChildren()),
                             pallet_link_count=sum(bool(p.GetChild("pallet")) for p in units.GetChildren()),
                             receiver_world_xyz_m=list(receiver.Get()))
                photos={}
                cam.setup((1600,900),56,True)
                for label,index in exposures(rows).items():
                    move(index)
                    item=cam.photo(folder/(label+".jpg"))
                    mm=np.asarray(cam.depth.get_data()).reshape(cam.dim[1],cam.dim[0])
                    depth=np.rint(np.where(np.isfinite(mm)&(mm>0)&(mm<65.534),mm,0.)*1000).astype("<u2")
                    df=folder/(label+"-depth.u16.gz")
                    df.write_bytes(gzip.compress(depth.tobytes(),compresslevel=6,mtime=0))
                    item.update(depth_file=df.name,depth_sha256=sha(df))
                    isolate["stock_positions"][label]=centers()
                    photos[label]=dict(item,seq=frames[index]["seq"],time_s=frames[index]["time_s"],phase=rows[index]["phase"])
                record=dict(base,schema="loadwise-pallet-rack-slot-camera/2",slot=address,run_id=t["run_id"],
                            world_sha256=t["world_sha256"],poses_sha256=t["files"]["poses.json.gz"],
                            eye_m=eye,aim_m=aim,focal_mm=focal,lens=lens,photos=photos,stage_isolation=isolate)
                if args.movie==address:
                    require(args.ffmpeg and args.ffmpeg.is_file(),"FFmpeg required")
                    cam.setup((1920,1080),16)
                    end=next((i for i,r in enumerate(rows) if r["phase"]=="PARKED"),len(rows)-1)
                    indices=list(range(0,min(end+121,len(rows)),8))
                    path=folder/"reach.mp4"
                    cmd=[str(args.ffmpeg),"-y","-v","error","-f","rawvideo","-pix_fmt","rgb24","-s","1920x1080","-r","25",
                         "-i","pipe:0","-an","-c:v","libx264","-preset","veryfast","-crf","19","-threads","4","-pix_fmt","yuv420p",
                         "-movflags","+faststart",str(path)]
                    with subprocess.Popen(cmd,stdin=subprocess.PIPE) as encoder:
                        for j in indices:
                            move(j)
                            encoder.stdin.write(cam.frame().tobytes())
                        encoder.stdin.close()
                        require(encoder.wait()==0,"Film encoding failed")
                    record["film"]=dict(file=path.name,sha256=sha(path),fps=25,playback_rate=4,
                                        seq=[frames[i]["seq"] for i in indices],seconds=len(indices)/25)
                elif address==REFERENCE and (folder/"film-camera-v1.json").is_file():
                    receipt=folder/"film-camera-v1.json"
                    prior=read(receipt)
                    require(sha(receipt)=="e367fbb7f71f062cca2eec78917fb5461d5603236bd005e6ccd7d1e1309d8d52"
                            and prior["run_id"]==record["run_id"] and prior["world_sha256"]==record["world_sha256"]
                            and prior["poses_sha256"]==record["poses_sha256"] and prior["eye_m"]==eye
                            and prior["aim_m"]==aim and prior["focal_mm"]==focal
                            and sha(folder/prior["film"]["file"])==prior["film"]["sha256"],"Changed original single-world film")
                    record["film"]=dict(prior["film"],original_receipt=receipt.name,original_receipt_sha256=sha(receipt),
                                        original_source_commit="1e3108e")
                require(not timeline.is_playing() and sources()==source,"Optical source changed")
                write(folder/"camera.json",record)
                print("SHUTTERS",address,t["run_id"],flush=True)
        cam.close()
    finally:
        app.close()


def verify(args):
    if not args.slots:
        rec=read(args.out/"camera.json")
        require(rec["schema"]=="loadwise-palletized-rack-shutter/1" and rec["source_sha256_lf"]==sources() and
                rec["world_sha256"]==hashlib.sha256(world(.001,rec["world_slot"])).hexdigest(),"Overview provenance changed")
        for v in rec["views"].values():
            file=args.out/v["file"]
            require(sha(file)==v["sha256"] and list(jpeg_dimensions(file))==v["dimensions"]==[3840,2160],"Wrong 4K view")
        verify_picks(args.out,rec["views"]["rack"],rec["slots"])
        return
    for s in args.slots:
        folder=args.out/"slots"/s
        rec=read(folder/"camera.json")
        t,pose,rows=native(s)
        require(rec["schema"]=="loadwise-pallet-rack-slot-camera/2" and rec["stage_isolation"]["slots_in_process"]==[s] and
                rec["run_id"]==t["run_id"] and rec["world_sha256"]==t["world_sha256"] and
                rec["source_sha256_lf"]==sources() and rec["poses_sha256"]==t["files"]["poses.json.gz"],"Mismatched slot receipt")
        for name,i in exposures(rows).items():
            p=rec["photos"][name]
            require(p["seq"]==pose["frames"][i]["seq"] and p["time_s"]==pose["frames"][i]["time_s"] and
                    p["sha256"]==sha(folder/p["file"]) and p["depth_sha256"]==sha(folder/p["depth_file"]) and
                    list(jpeg_dimensions(folder/p["file"]))==[1600,900],"Wrong slot exposure")
        if "film" in rec:
            require(rec["film"]["sha256"]==sha(folder/rec["film"]["file"]),"Wrong slot film")
        print("PASS",s,t["run_id"])


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,default=OUT)
    p.add_argument("--slots",nargs="+")
    p.add_argument("--movie")
    p.add_argument("--ffmpeg",type=Path)
    p.add_argument("--check",action="store_true")
    p.add_argument("--preview",action="store_true")
    a=p.parse_args()
    if a.check:
        verify(a)
    elif a.slots and len(a.slots)>1:
        require(len(set(a.slots))==len(a.slots),"Duplicate photographed bay")
        for slot in a.slots:
            cmd=[sys.executable,"-m","isaac_bridge.capture_pallet_rack","--out",str(a.out),"--slots",slot]
            if a.movie==slot:
                cmd+=["--movie",slot,"--ffmpeg",str(a.ffmpeg)]
            subprocess.run(cmd,check=True)
    else:
        capture(a)
