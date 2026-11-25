"""Replay the industrial Scout's free fall, strut push and wheel catch at measured speed."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from isaac_bridge.capture_recovery_contact import ASSET, ASSETS, SCRIPTS, TRIAL, rig, source
from isaac_bridge.capture_scout_grip import assemble, digest

CAMERA={"eye_m":[-1.04,-2.94,.97],"target_m":[-.02,0,.31],"focal_length_mm":37.}
CODE=(*SCRIPTS,"isaac_bridge/capture_self_right.py")
FPS=25
COUNT=190
SIZE=(1920,1080)
FILM="self-right.mp4"


def sources():
    receipt,_,geometry=source()
    rows=[json.loads(line) for line in gzip.decompress((TRIAL/"frames.ndjson.gz").read_bytes()).splitlines()][:COUNT]
    if (len(rows)!=COUNT or any(r["seq"]!=i or abs(r["time_s"]-i/FPS)>1e-9 or
            r["session_id"]!=receipt["run_id"] for i,r in enumerate(rows,1))):
        raise ValueError("A source pose or fixed replay interval is missing")
    return receipt,geometry,rows


def provenance(receipt,rows):
    contacts=json.loads(gzip.decompress((TRIAL/"contact-times.json.gz").read_bytes()))
    floor="ground::floor::ground"
    collider_names=("left_lever::foot","right_lever::foot","left::tire","right::tire")
    contacts_at=[]
    for name in collider_names:
        full="balance_scout::"+name
        times=next(ts for pair,ts in contacts.items() if set(pair.split(" | "))=={floor,full})
        contacts_at.append({round(t/receipt["step_s"]) for t in times})
    def sample(r):
        telemetry=r["telemetry"]
        tick=round(r["time_s"]/receipt["step_s"])
        return {"seq":r["seq"],"time_s":r["time_s"],"phase":telemetry["phase"],"pitch_deg":telemetry["pitch_deg"],
                "floor_contact_bits":sum((1<<i) for i,steps in enumerate(contacts_at) if tick in steps),
                "poses_sha256":hashlib.sha256(json.dumps(r["poses"],separators=(",",":")).encode()).hexdigest()}
    return dict(schema="loadwise-self-right-motion/1",run_id=receipt["run_id"],model=receipt["model"],
                mode=receipt["mode"],physics=receipt["engine"],step_s=receipt["step_s"],source=TRIAL.relative_to(ROOT).as_posix(),
                source_files_sha256=receipt["recorded_sha256"],receipt_sha256=digest(TRIAL/"receipt.json"),
                mechanism_sha256=digest(ASSET),asset_files_sha256={key:digest(ROOT/key) for key in ASSETS},
                source_code_sha256_lf={k:hashlib.sha256((ROOT/k).read_bytes().replace(b"\r\n",b"\n")).hexdigest() for k in CODE},
                camera=CAMERA,events_s={k:receipt["summary"][k] for k in ("impact_s","first_settled_fall_s","first_wheel_catch_s",
                "continuous_qualified_upright_from_s")},links=[k for k in rows[0]["links"] if k!="floor"],
                frames=[sample(row) for row in rows],frame_count=len(rows),fps=FPS,width=SIZE[0],height=SIZE[1],file=FILM)


def optical_bounds(asset,rows):
    """Project conservative link-local bounds throughout the entire physical sequence."""
    import itertools
    import numpy as np
    from isaac_bridge.product_motion import rigid
    local={}
    for part in asset["instances"]:
        points=np.asarray(asset["geometry"][part["geometry"]]["positions"]).reshape(-1,3)
        transform=np.asarray(part["matrix"]).reshape(4,4)
        p=points@transform[:3,:3]+transform[3,:3]
        local.setdefault(part["link"],[]).extend((p.min(axis=0),p.max(axis=0)))
    boxes={name:np.asarray(list(itertools.product(*zip(np.min(p,axis=0),np.max(p,axis=0)))))
           for name,p in local.items()}
    eye=np.asarray(CAMERA["eye_m"])
    f=np.asarray(CAMERA["target_m"])-eye; f/=np.linalg.norm(f)
    right=np.cross(f,[0,0,1.]);right/=np.linalg.norm(right);up=np.cross(right,f)
    extent=[]
    for row in rows:
        for name,pose in zip(row["links"],row["poses"],strict=True):
            if name not in boxes:continue
            transform=rigid(pose)
            p=boxes[name]@transform[:3,:3]+transform[3,:3]-eye
            depth=p@f
            if depth.min()<=0:raise ValueError("Camera crosses a moving link")
            norm=np.stack((p@right/36.,-p@up/20.25),axis=1)*CAMERA["focal_length_mm"]/depth[:,None]+.5
            extent.extend((norm.min(axis=0).tolist(),norm.max(axis=0).tolist()))
    bounds=[np.min(extent,axis=0).tolist(),np.max(extent,axis=0).tolist()]
    if min(bounds[0])<.015 or max(bounds[1])>.985:raise ValueError(f"Unframed measured link {bounds}")
    return bounds


def capture(folder,encoder):
    receipt,geometry,rows=sources()
    optical=rig(geometry)
    report=provenance(receipt,rows)
    report["moving_link_union_uv"]=optical_bounds(optical,rows)
    folder.mkdir(exist_ok=False,parents=True)
    from isaacsim import SimulationApp
    app=SimulationApp(dict(headless=True,width=640,height=360,disable_viewport_updates=True,multi_gpu=False,
                           renderer="PathTracing",fast_shutdown=False))
    try:
        import carb,numpy as np,omni.replicator.core as rep,omni.timeline,omni.usd
        from pxr import Gf,UsdGeom,Usd
        from isaac_bridge.product_motion import rigid
        from isaac_bridge.finish import material,shell
        from isaac_bridge.scout_factory_station import station
        ctx=omni.usd.get_context();ctx.new_stage();stage=ctx.get_stage()
        timeline=omni.timeline.get_timeline_interface()
        timeline.pause();timeline.commit();rep.orchestrator.set_capture_on_play(False)
        settings=carb.settings.get_settings()
        config={"rendermode":"PathTracing","pathtracing/spp":8,"pathtracing/totalSpp":32,"pathtracing/maxBounces":6,
                "pathtracing/optixDenoiser/enabled":True,"post/tonemap/op":4,"post/tonemap/filmIso":225.,
                "post/tonemap/whitepoint":6200.,"post/dof/enabled":False,"post/motionblur/enabled":False,"post/aa/op":0}
        for key,value in config.items():settings.set("/rtx/"+key,value)
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            ops,_,scene=assemble(stage,optical,Path(tmp),set(report["links"]),CAMERA)
            workcell=station(stage,Path(tmp))
            rail=material(stage,"ImpactGuide",(.25,.31,.32),.36,.68)
            for i,y in enumerate((-.132,.132)):
                shell(stage,"/World/ImpactRail"+str(i),(.70,y,.285),(1.20,.046,.058),.004,rail)
                for j,x in enumerate((.26,1.14)):
                    shell(stage,f"/World/ImpactLeg{i}{j}",(x,y,.13),(.054,.046,.258),.004,rail)
            production=rep.create.render_product("/World/PickupCamera",SIZE)
            rgb=rep.AnnotatorRegistry.get_annotator("rgb");rgb.attach([production])
            for _ in range(9):app.update()
            args=[str(encoder),"-v","error","-n","-f","rawvideo","-pix_fmt","rgb24","-s","1920x1080","-r",str(FPS),
                  "-i","pipe:0","-an","-c:v","libx264","-crf","16","-preset","fast","-pix_fmt","yuv420p",
                  "-g",str(FPS),"-movflags","+faststart",str(folder/FILM)]
            maximum=0.
            with subprocess.Popen(args,stdin=subprocess.PIPE) as proc:
                try:
                    for row in rows:
                        for name,pose in zip(row["links"],row["poses"],strict=True):
                            if name not in ops:continue
                            matrix=rigid(pose);op=ops[name]
                            op.Set(Gf.Matrix4d(matrix.tolist()))
                            actual=np.asarray(UsdGeom.Xformable(op.GetAttr().GetPrim()).ComputeLocalToWorldTransform(Usd.TimeCode.Default()))
                            maximum=max(maximum,float(np.max(np.abs(matrix-actual))))
                        if maximum>1e-8:raise ValueError("Decorative scene altered a recorded motion")
                        app.update()
                        rep.orchestrator.step(rt_subframes=4,delta_time=0.,wait_for_render=True)
                        image=np.ascontiguousarray(np.asarray(rgb.get_data())[:,:,:3])
                        if timeline.is_playing() or image.shape!=(1080,1920,3) or image[::8,::8].std()<15:
                            raise ValueError("Invalid paused-camera readback")
                        proc.stdin.write(memoryview(image))
                        if row["seq"]%25==0:print("Encoded measured pose",row["seq"],flush=True)
                    proc.stdin.close()
                    if proc.wait()!=0:raise ValueError("FFmpeg rejected optical stream")
                finally:
                    if proc.poll() is None:proc.kill();proc.wait()
            rgb.detach([production]);production.destroy()
            report.update(sha256=digest(folder/FILM),maximum_link_matrix_error=maximum,renderer="Isaac Sim 6.2 PathTracing",
                          settings=config,camera_stage=scene,workcell=workcell)
            (folder/"camera.json").write_text(json.dumps(report,indent=2)+"\n",encoding="utf8",newline="\n")
            ctx.close_stage()
    finally:app.close()


def verify(folder,encoder=None):
    receipt,_,rows=sources()
    d=json.loads((folder/"camera.json").read_bytes())
    if any(d.get(k)!=v for k,v in provenance(receipt,rows).items()) or d["sha256"]!=digest(folder/FILM):
        raise ValueError("Self-righting movie and true physical source differ")
    if not 0<=d["maximum_link_matrix_error"]<1e-8 or not all(d["camera_stage"][k]==v for k,v in CAMERA.items()):
        raise ValueError("Unregistered link or camera")
    if encoder:
        info=json.loads(subprocess.check_output([str(encoder.with_name("ffprobe"+encoder.suffix)),"-v","error",
            "-count_frames","-select_streams","v:0","-show_entries","stream=width,height,r_frame_rate,nb_read_frames","-of","json",str(folder/FILM)]))["streams"][0]
        if (info["width"],info["height"],info["r_frame_rate"],int(info["nb_read_frames"]))!=(*SIZE,"25/1",COUNT):
            raise ValueError("Encoded movie clock or dimensions differ")
        raw=subprocess.check_output([str(encoder),"-v","error","-i",str(folder/FILM),"-vf","scale=96:54","-f","rawvideo","-pix_fmt","rgb24","pipe:1"])
        import numpy as np
        frames=np.frombuffer(raw,np.uint8).reshape((COUNT,54,96,3)).astype(np.int16)
        if ((frames[:,:,:,0]>165)&(frames[:,:,:,2]>165)&(frames[:,:,:,1]<70)).sum()>COUNT:
            raise ValueError("Unexpected broken magenta diagnostic materials")
        motion=np.abs(frames[1:]-frames[:-1]).mean(axis=(1,2,3))
        if np.max(motion[32:76])<.8:raise ValueError("No observed image motion during fall and strut push")
    return d


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    command=parser.add_mutually_exclusive_group(required=True)
    command.add_argument("--output",type=Path);command.add_argument("--verify",type=Path)
    parser.add_argument("--ffmpeg",type=Path,required=True)
    args=parser.parse_args()
    if args.output:capture(args.output,args.ffmpeg)
    else:
        proof=verify(args.verify,args.ffmpeg)
        print(proof["run_id"],proof["frame_count"],"verified poses; stable upright at",
              proof["events_s"]["continuous_qualified_upright_from_s"],"s")
