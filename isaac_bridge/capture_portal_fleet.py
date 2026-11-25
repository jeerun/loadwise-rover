"""Photograph and film the four measured carriers in the annex using registered Gazebo poses."""
import argparse
import csv
import gzip
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from isaac_bridge.capture_packing_studio import OUT, ZONE, capture, sha, source

TRIAL=ROOT/"results/endurance-v2/portal-fleet"
ACTORS=("transfer","standby_1","standby_2","standby_3")
INPUTS=("trial.json","report.json","plan.json","layout.json","world.sdf","poses.json.gz","wire.json.gz","trace.csv","native.json")
HERO={"eye_m":[18.50,-4.15,1.72],"look_at_m":[15.8,.05,.33],"focal_mm":33.5}
FILM={"eye_m":[19.65,-4.9,2.14],"look_at_m":[15.22,.27,.58],"focal_mm":28.}
CODE=("isaac_bridge/capture_portal_fleet.py","isaac_bridge/capture_working_hall.py",
      "isaac_bridge/carrier_bodywork.py","isaac_bridge/working_hall_vehicles.py","isaac_bridge/endurance_vehicle.py",
      "isaac_bridge/industrial_vehicle.py","isaac_bridge/finish.py","isaac_bridge/product_motion.py")


def pose_digest(frame):
    return hashlib.sha256(json.dumps(frame["poses"],separators=(",",":"),allow_nan=False).encode()).hexdigest()


class Passage:
    def __init__(self):
        self.hashes={name:sha(TRIAL/name) for name in INPUTS}
        self.trial=json.loads((TRIAL/"trial.json").read_bytes())
        self.report=json.loads((TRIAL/"report.json").read_bytes())
        self.packet=json.loads(gzip.decompress((TRIAL/"poses.json.gz").read_bytes()))
        self.frames=self.packet["frames"]
        with (TRIAL/"trace.csv").open(encoding="utf-8",newline="") as f:self.rows=list(csv.DictReader(f))
        wire=json.loads(gzip.decompress((TRIAL/"wire.json.gz").read_bytes()))
        self.replies={int(line.split()[3]):line for kind,line,_ in wire if kind=="rx" and line.startswith("LW3 C ")}
        if (self.report["status"]!="PASS" or self.hashes["trial.json"]!=self.report["trial_sha256"]
                or any(self.hashes[name]!=value for name,value in self.trial["files"].items())
                or self.report["layout_sha256"]!=sha(ROOT/ZONE) or self.hashes["layout.json"]!=self.report["layout_sha256"]
                or self.report["run_id"]!=self.packet["run_id"] or self.trial["run_id"]!=self.packet["run_id"]
                or len(self.frames)!=len(self.rows) or set(self.packet["vehicles"])!=set(ACTORS)
                or self.report["guest_identity"]["system"]!="QNX" or self.report["verified_body_poses"]!=len(self.frames)*36):
            raise ValueError("Recorded fleet, registered map, QNX or physical audit mismatch")
        self.hero=min(range(len(self.frames)),key=lambda i:abs(self.frames[i]["poses"]["transfer"][0][0]-15.7))
        self.rigs={}

    def sample(self,i):
        row=self.rows[i];frame=self.frames[i];seq=int(row["command_seq"]);src=int(row["source_seq"]);t=float(row["time_s"])
        reply=self.replies.get(seq)
        if (t!=frame["time_s"] or int(row["tick"])!=frame["tick"] or list(frame["poses"])!=list(ACTORS)
                or any(len(v)!=9 for v in frame["poses"].values())):raise ValueError("Missing physical link pose")
        if seq:
            words=reply.split()
            if (words[:5]!=["LW3","C",self.trial["run_id"],str(seq),str(src)] or words[-1]!=self.trial["model_sha256"]
                    or words[9]!=row["reason"] or abs(float(words[8])-float(row["approved_mps"]))>1e-9):
                raise ValueError("Actuation sample and QNX decision disagree")
        elif row["reason"]!="HOST_EXPIRED":raise ValueError("Missing applied native command")
        return dict(tick=frame["tick"],seq=seq,source_seq=src,time_s=t,reason=row["reason"],approved_mps=float(row["approved_mps"]),
                    measured_mps=float(row["speed_mps"]),pose_sha256=pose_digest(frame),native_reply=reply)

    def proof(self):
        parts=self.frames[self.hero]["poses"]
        return dict(**self.sample(self.hero),run_id=self.trial["run_id"],model_id=self.trial["model_id"],model_sha256=self.trial["model_sha256"],
                    source=TRIAL.relative_to(ROOT).as_posix(),source_sha256=self.hashes,link_order=self.packet["link_order"],
                    vehicles={name:dict(**self.packet["vehicles"][name],base_xyz_m=poses[0][:3],links=9,
                                        mass_kg=self.report["per_vehicle_mass_kg"][name],payload_kg=self.report["payload_per_vehicle_kg"])
                              for name,poses in parts.items()},guest=self.report["guest_identity"],
                    optical_source_sha256_lf={p:sha(ROOT/p,True) for p in CODE})

    def place(self,stage,i):
        from isaac_bridge.capture_working_hall import place
        return place(stage,self.rigs,{"poses_"+k:v for k,v in self.frames[i]["poses"].items()})

    def assemble(self,stage,tmp):
        import numpy as np
        from pxr import Gf,Usd,UsdGeom,UsdShade
        from isaac_bridge.carrier_bodywork import fit_front_module
        from isaac_bridge.endurance_vehicle import LINKS, stage_for_profile,stencil
        from isaac_bridge.working_hall_vehicles import finish_carrier
        if list(LINKS)!=self.packet["link_order"]:raise ValueError("Mismatched nine-link vehicle")
        asset=(tmp/"vehicle.usdc").resolve()
        prototype=stage_for_profile("low_centered");prototype.GetRootLayer().Export(str(asset));looks={}
        for ordinal,name in enumerate(ACTORS):
            style="a" if ordinal==0 else "b";root="/World/Fleet/"+name+"/Carrier_"+style
            UsdGeom.Xform.Define(stage,root).GetPrim().GetReferences().AddReference(str(asset),"/World")
            looks[name]=dict(service=finish_carrier(stage,root,"low_centered",style,ROOT/"assets"),front=fit_front_module(stage,root))
            if ordinal:
                for key,color in (("Case",(.050,.270,.34)),("DarkOrange",(.017,.103,.134))):
                    UsdShade.Shader.Get(stage,root+"/GuardianFinish/Endurance"+key+"/Surface").GetInput("diffuseColor").Set(Gf.Vec3f(*color))
            label=("T / I","S / I","S / II","S / III")[ordinal]
            q=root+"/Rover/base/FactoryService"
            paint=UsdShade.Material.Get(stage,"/World/GuardianFinish/WorkingCarrier"+style.upper()+"White")
            if not paint:raise ValueError("Authored marking paint missing")
            for i,s in enumerate((-1,1)):
                UsdGeom.Imageable(stage.GetPrimAtPath(q+f"/FleetStencil{i}")).MakeInvisible()
                stencil(stage,q+f"/ServiceUnit{i}",label,.014,lambda u,v:(-.126+s*(.032-u),s*.225,.1515+v),paint)
            self.rigs[name]=[UsdGeom.Xformable(stage.GetPrimAtPath(root+"/Rover/"+link)).GetOrderedXformOps() for link in LINKS]
        err=self.place(stage,self.hero)
        view=Gf.Matrix4d().SetLookAt(Gf.Vec3d(*HERO["eye_m"]),Gf.Vec3d(*HERO["look_at_m"]),Gf.Vec3d(0,0,1))
        cache=UsdGeom.BBoxCache(Usd.TimeCode.Default(),["render","default"]);screen={}
        for name in self.rigs:
            link=self.rigs[name][0][0].GetAttr().GetPrim()
            bounds=cache.ComputeWorldBound(link.GetParent()).ComputeAlignedRange()
            eye=np.asarray([list(view.Transform(bounds.GetCorner(j))) for j in range(8)])
            uv=.5+eye[:,:2]/(-eye[:,2,None])*[HERO["focal_mm"]/36.,-HERO["focal_mm"]/20.25]
            screen[name]=[uv.min(axis=0).tolist(),uv.max(axis=0).tolist()]
            if (eye[:,2]>=0).any() or uv.min()<.006 or uv.max()>.994:raise ValueError(f"Frame clips {name}: {screen[name]}")
        return {"fleet":HERO},dict(**self.proof(),carrier_finish=looks,max_transform_error=err,vehicle_screen_bounds=screen)

    def film(self,stage,folder,app,cfg,cam,op,rep,clock,receipt):
        import numpy as np
        from pxr import Gf
        from PIL import Image
        width,height=1920,1080
        look=Gf.Matrix4d().SetLookAt(Gf.Vec3d(*FILM["eye_m"]),Gf.Vec3d(*FILM["look_at_m"]),Gf.Vec3d(0,0,1)).GetInverse()
        op.Set(look);cam.GetFocalLengthAttr().Set(FILM["focal_mm"])
        spp=16;cfg.set("/rtx/pathtracing/totalSpp",spp);cfg.set("/rtx/pathtracing/spp",8)
        product=rep.create.render_product(str(cam.GetPath()),(width,height));rgb=rep.AnnotatorRegistry.get_annotator("rgb");rgb.attach([product])
        self.place(stage,0)
        for _ in range(12):app.update()
        result=folder/"Passage.mp4"
        flags=["-v","error","-f","rawvideo","-pix_fmt","rgb24","-s",f"{width}x{height}","-r","25","-i","-","-an",
               "-c:v","libx264","-preset","fast","-crf","16","-pix_fmt","yuv420p","-movflags","+faststart"]
        samples=[];peak_error=0.
        with subprocess.Popen([str(self.ffmpeg),*flags,str(result)],stdin=subprocess.PIPE) as proc:
            try:
                for i in range(0,len(self.frames),2):
                    peak_error=max(peak_error,self.place(stage,i))
                    rep.orchestrator.step(rt_subframes=spp//8,delta_time=0,wait_for_render=True)
                    px=np.ascontiguousarray(rgb.get_data()[:,:,:3]);mini=px[::10,::10].astype(np.int16)
                    red,green,blue=mini[:,:,0],mini[:,:,1],mini[:,:,2]
                    if (px.shape!=(height,width,3) or clock.is_playing() or not 20<mini.mean()<220 or mini.std()<22 or
                        ((red>125)&(blue>125)&(red-green>45)&(blue-green>45)).mean()>.0005):raise ValueError("Invalid optical readback")
                    sample=self.sample(i)
                    # A compact RGB exposure grid binds every encoded frame to its live shutter readback.
                    sample["rgb_grid_16x9"]=Image.fromarray(px).resize((16,9),Image.Resampling.BOX).tobytes().hex()
                    samples.append(sample);proc.stdin.write(px.tobytes())
                    if i in (0,160,326,436):Image.fromarray(px).save(folder/("passage-inspect-%03d.jpg"%i),quality=92)
                    if i%50==0:print("Passage source frame",i,"of",len(self.frames),flush=True)
            finally:proc.stdin.close()
            if proc.wait()!=0:raise RuntimeError("FFmpeg failed")
        rgb.detach([product]);product.destroy()
        record=dict(schema="loadwise-packing-passage-film/1",file=result.name,sha256=sha(result),width=width,height=height,fps=25,
                    run_id=self.trial["run_id"],source=receipt["source"],source_sha256=self.hashes,renderer=receipt["renderer"],
                    gpu=receipt["gpu"],host=receipt["host"],mode=receipt["mode"],settings={**receipt["settings"],"pathtracing/totalSpp":spp},
                    optical_source_sha256_lf=receipt["optical_source_sha256_lf"],scene_sources=receipt["sources"],
                    camera={**FILM,"matrix_world":np.asarray(look).tolist(),"aperture_mm":[36.,20.25]},frames=samples,
                    frame_count=len(samples),max_transform_error=peak_error,actor_count=4,links_per_frame=36,
                    encoder_args=flags,encoder_version=subprocess.check_output([str(self.ffmpeg),"-version"],text=True).splitlines()[0])
        (folder/"passage-camera.json").write_text(json.dumps(record,indent=2)+"\n",encoding="utf-8")

    def verify(self,out,ffmpeg):
        from isaac_bridge.check_endurance_media import jpeg_dimensions
        r=json.loads((out/"fleet-camera.json").read_bytes());j=out/"fleet.jpg"
        if (any(r.get(k)!=v for k,v in self.proof().items()) or r["sources"]!=source()[2] or r["camera"]["eye_m"]!=HERO["eye_m"]
                or jpeg_dimensions(j)!=(3840,2160) or sha(j)!=r["sha256"] or r["max_transform_error"]>1e-7):
            raise ValueError("Incorrect photographic registration")
        if ffmpeg:
            m=json.loads((out/"passage-camera.json").read_bytes());file=out/m["file"]
            expected=[self.sample(i) for i in range(0,len(self.frames),2)]
            if ([{k:v for k,v in f.items() if k!="rgb_grid_16x9"} for f in m["frames"]]!=expected
                    or m["scene_sources"]!=r["sources"] or m["source_sha256"]!=self.hashes
                    or m["optical_source_sha256_lf"]!=r["optical_source_sha256_lf"] or m["sha256"]!=sha(file)
                    or m["max_transform_error"]>1e-7 or m["camera"]["eye_m"]!=FILM["eye_m"]):raise ValueError("Incorrect motion registration")
            probe=ffmpeg.with_name("ffprobe"+ffmpeg.suffix)
            info=json.loads(subprocess.check_output([str(probe),"-v","error","-count_frames","-select_streams","v:0",
                               "-show_entries","stream=codec_name,width,height,avg_frame_rate,nb_read_frames","-of","json",str(file)]))["streams"][0]
            if info!={"codec_name":"h264","width":1920,"height":1080,"avg_frame_rate":"25/1","nb_read_frames":str(len(expected))}:
                raise ValueError("Encoded stream differs from measured history")
            decoded=subprocess.check_output([str(ffmpeg),"-v","error","-i",str(file),"-vf","scale=16:9:flags=area",
                                              "-f","rawvideo","-pix_fmt","rgb24","-"])
            size=16*9*3
            if len(decoded)!=len(expected)*size:raise ValueError("Incomplete optical decode")
            worst=0.
            for i,f in enumerate(m["frames"]):
                reference=bytes.fromhex(f["rgb_grid_16x9"])
                error=sum(abs(a-b) for a,b in zip(reference,decoded[i*size:(i+1)*size],strict=True))/size
                worst=max(worst,error)
            if worst>6.:raise ValueError(f"Picture registration differs: mean RGB error {worst:.3f}/255")
            print(f"PASS {len(expected)} decoded and shutter-matched frames, worst mean RGB error {worst:.3f}/255")
        print("PASS matched physical cohort, real native commands and full-resolution optics")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("--output",type=Path,default=OUT)
    parser.add_argument("--check",action="store_true");parser.add_argument("--preview",action="store_true")
    parser.add_argument("--ffmpeg",type=Path,help="Also capture or verify the complete 25 fps film")
    args=parser.parse_args();subject=Passage();subject.ffmpeg=args.ffmpeg
    if args.check:subject.verify(args.output,args.ffmpeg)
    else:
        if args.preview and (args.output==OUT or args.ffmpeg):parser.error("Preview into a build directory without a film")
        capture(args.output,args.preview,subject.assemble,subject.film if args.ffmpeg else None)
