"""Render the four-second recorded Scout fall and recovery on the inspection stage."""
import argparse
import gzip
import hashlib
import json
import math
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from isaac_bridge.product_portraits import assembly,setup,sha
from isaac_bridge.studio_atlas import verify


def rigid(p):
    import numpy as np
    x,y,z,w=p[3:]
    # Row vectors, as used by USD and the baked studio world matrices.
    m=np.eye(4)
    m[:3,:3]=[[1-2*(y*y+z*z),2*(x*y+z*w),2*(x*z-y*w)],
              [2*(x*y-z*w),1-2*(x*x+z*z),2*(y*z+x*w)],
              [2*(x*z+y*w),2*(y*z-x*w),1-2*(x*x+y*y)]]
    m[3,:3]=p[:3]
    return m


def prepare(source,record):
    import numpy as np
    clean,_,_=assembly(source)
    by_link={}
    materials=source["materials"].copy()
    parts=[]
    for part in clean["instances"]:
        key=part["link"]+"__"+part["material"]
        parts.append(dict(part,material=key))
        materials[key]=materials[part["material"]]
        geometry=clean["geometry"][part["geometry"]]
        p=np.array(geometry["position"]).reshape(-1,3)
        m=np.array(part["matrix"]).reshape(4,4)
        by_link.setdefault(part["link"],[]).append(p@m[:3,:3]+m[3,:3])
    frame=min(record,key=lambda f:abs(source["time"]-f["time_s"]))
    inv={name:np.linalg.inv(rigid(frame["poses"][frame["links"].index(name)])) for name in by_link}
    boxes={}
    for link,arrays in by_link.items():
        vertices=np.concatenate(arrays)
        local=vertices@inv[link][:3,:3]+inv[link][3,:3]
        lo,hi=local.min(axis=0),local.max(axis=0)
        boxes[link]=np.array([[x,y,z] for x in (lo[0],hi[0]) for y in (lo[1],hi[1]) for z in (lo[2],hi[2])])
    movie=[f for f in record if 16.0<=f["time_s"]<20.]
    if len(movie)!=100 or any(abs(f["time_s"]-16-.04*i)>1e-6 for i,f in enumerate(movie)):
        raise ValueError("Source does not contain the required 25 Hz physical samples")
    extent=[]
    for f in movie:
        for link,c in boxes.items():
            m=rigid(f["poses"][f["links"].index(link)])
            extent.append(c@m[:3,:3]+m[3,:3])
    ext=np.concatenate(extent)
    return dict(clean,instances=parts,materials=materials),movie,inv,ext.min(axis=0),ext.max(axis=0)


def main():
    import numpy as np
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--ffmpeg",type=Path,required=True)
    args=p.parse_args()
    args.out.mkdir(parents=True,exist_ok=True)
    if any(args.out.iterdir()):p.error("Choose an empty result directory")
    source,_=verify(args.source)
    folder=ROOT/"results"/source["directory"]
    native=json.loads((folder.parent/"native.json").read_bytes())
    if source["caseIndex"]!=23 or native["session_id"]!=source["run"] or native["direction"]!="front":raise ValueError("Wrong source trial")
    raw=[json.loads(line) for line in gzip.decompress((folder/"frames.ndjson.gz").read_bytes()).splitlines()]
    evaluated,frames,inv,lo,hi=prepare(source,raw)
    from isaacsim import SimulationApp
    app=SimulationApp({"headless":True,"width":640,"height":360,"multi_gpu":False,"renderer":"RayTracedLighting"})
    try:
        import carb,omni.timeline,omni.usd
        import omni.replicator.core as rep
        from pxr import Gf,UsdGeom
        from isaac_bridge.industrial_gallery import textures
        from isaac_bridge.render_replay import properties
        key=carb.settings.get_settings();rep.orchestrator.set_capture_on_play(False)
        for name,v in {"/rtx/post/tonemap/op":4,"/rtx/post/tonemap/filmIso":150.,"/rtx/post/tonemap/whitepoint":6200.,
                       "/rtx/post/motionblur/enabled":False,"/rtx/post/dof/enabled":False,"/rtx/pathtracing/spp":4,
                       "/rtx/pathtracing/totalSpp":32,"/rtx/pathtracing/maxBounces":5,"/rtx/pathtracing/optixDenoiser/enabled":True}.items():key.set(name,v)
        context=omni.usd.get_context();context.new_stage();stage=context.get_stage()
        timeline=omni.timeline.get_timeline_interface();timeline.pause();timeline.commit()
        geometry=setup(stage,evaluated,textures(ROOT/"build/industrial-textures"),"scout-recovery")
        nodes={}
        for prim in stage.GetPrimAtPath("/World/Frame").GetChildren():
            link=prim.GetName().split("__")[0]
            if link not in inv:raise ValueError("Unparented movie mesh")
            nodes.setdefault(link,[]).append(UsdGeom.Xformable(prim).AddTransformOp())
        angle=np.array([.70,-1.2,.44]);angle/=np.linalg.norm(angle)
        aim=(lo+hi)/2;half=(hi-lo)/2
        right=np.cross([0,0,1],angle);right/=np.linalg.norm(right);up=np.cross(angle,right)
        corners=np.array([[x*half[0],y*half[1],z*half[2]] for x in [-1,1] for y in [-1,1] for z in [-1,1]])
        v=math.tan(math.radians(13));dist=max(q@angle+max(abs(q@up)/v,abs(q@right)/(v*16/9)) for q in corners)
        eye=aim+1.09*dist*angle
        UsdGeom.Xformable(stage.GetPrimAtPath("/World/ProductCamera")).GetOrderedXformOps()[0].Set(
            Gf.Matrix4d().SetLookAt(Gf.Vec3d(*eye),Gf.Vec3d(*aim),Gf.Vec3d(0,0,1)).GetInverse())
        product=rep.create.render_product("/World/ProductCamera",(1920,1080))
        color=rep.AnnotatorRegistry.get_annotator("rgb");color.attach([product])
        video=args.out/"Scout-Recovery.mp4"
        try:
            for _ in range(44):app.update()
            key.set("/rtx/rendermode","PathTracing");app.update()
            entries=[]
            with subprocess.Popen([str(args.ffmpeg),"-v","error","-f","rawvideo","-pix_fmt","rgb24","-s","1920x1080","-r","25",
                                   "-i","-","-an","-c:v","libx264","-preset","fast","-crf","16","-pix_fmt","yuv420p","-movflags","+faststart",str(video)],stdin=subprocess.PIPE) as encoder:
                try:
                    for i,f in enumerate(frames):
                        for link,ops in nodes.items():
                            pose=f["poses"][f["links"].index(link)]
                            m=Gf.Matrix4d((inv[link]@rigid(pose)).tolist())
                            for op in ops:op.Set(m)
                        app.update();rep.orchestrator.step(rt_subframes=12,delta_time=0.,wait_for_render=True)
                        rgb=np.ascontiguousarray(np.asarray(color.get_data())[:,:,:3])
                        if rgb.shape!=(1080,1920,3) or not 15<float(rgb.mean())<235 or timeline.is_playing():
                            raise ValueError("Invalid recorded frame")
                        encoder.stdin.write(rgb.tobytes())
                        if i in (0,36,84):
                            from PIL import Image
                            Image.fromarray(rgb).save(args.out/("sample-%03d.jpg"%i),quality=94,subsampling=0)
                        entries.append(dict(frame=i,time_sim_s=f["time_s"],source_seq=f["seq"],phase=f["phase"],
                                            poses_sha256=hashlib.sha256(json.dumps(f["poses"],separators=(",",":")).encode()).hexdigest()))
                finally:encoder.stdin.close()
                if encoder.wait():raise RuntimeError("Encoding failed")
            probe=args.ffmpeg.with_name("ffprobe"+args.ffmpeg.suffix)
            info=json.loads(subprocess.check_output([str(probe),"-v","error","-of","json","-show_entries",
                                                     "format=duration:stream=codec_name,width,height,nb_frames,r_frame_rate",str(video)]))
            stream=info["streams"][0]
            if (int(stream["nb_frames"]),stream["r_frame_rate"],float(info["format"]["duration"]))!=(100,"25/1",4.):raise ValueError("Invalid movie length")
            report=dict(schema="loadwise-product-motion/1",mode="RECORDED REPLAY",renderer="Isaac Sim 6.2.0",
                        gpu=properties(),render_mode=key.get("/rtx/rendermode"),file=video.name,sha256=sha(video),media=info,
                        directory=source["directory"],run=source["run"],inputs=source["inputs"],native_receipt_sha256=sha(folder.parent/"native.json"),
                        source_frame_sha256=sha(args.source),camera_eye_m=eye.tolist(),camera_target_m=aim.tolist(),geometry=geometry,
                        frames=entries,source_hashes={f:sha(ROOT/"isaac_bridge"/f) for f in ("product_motion.py","product_portraits.py")})
            (args.out/"motion.json").write_text(json.dumps(report,indent=2)+"\n",encoding="utf8",newline="\n");print("RECORDED",video,sha(video),flush=True)
        finally:color.detach([product]);product.destroy()
    finally:app.close()


if __name__=="__main__":
    main()
