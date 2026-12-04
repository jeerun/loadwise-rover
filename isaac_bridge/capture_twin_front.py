"""Render and audit two forward cameras on the same recorded forklift pickup."""
import argparse
import csv
from contextlib import ExitStack
import json
import math
from pathlib import Path
import subprocess
import tempfile
import time

from isaac_bridge import capture_twin_mobile_pick as pickup
from isaac_bridge import twin_front_finish
from isaac_bridge.mixed_floor_studio import read, set_poses, sha

ROOT = pickup.studio.ROOT
TRIAL = pickup.RAW / "native"
OUTPUT = pickup.OUT / "rtx-front"
RUN = "twin-mobile-5bf543319a7f46cd"
BAYS = ("a", "b")
FPS = 25
SIZE = (1920, 1080)
MOUNT = (.28, 0., .916)
TILT = math.radians(-12)
HFOV = 100.
SCHEMA = "loadwise-twin-rtx-front/1"
SETTINGS = {"rendermode": "RealTimePathTracing", "post/aa/op": 4, "post/tonemap/op": 4,
            "post/tonemap/filmIso": 200., "post/tonemap/whitepoint": 6300.,
            "post/dof/enabled": False, "post/motionblur/enabled": False}
SHUTTERS = range(0, 1465, 4)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def rotate(q, v):
    # Unit quaternion in recorded Gazebo [x,y,z,w] order.
    x, y, z, w = q
    require(abs(sum(t*t for t in q)-1) < 1e-7, "Non-unit base orientation")
    a, b, c = v
    i, j, k = 2*(y*c-z*b), 2*(z*a-x*c), 2*(x*b-y*a)
    return [a+w*i+y*k-z*j, b+w*j+z*i-x*k, c+w*k+x*j-y*i]


def sources():
    trial, native, report = (read(TRIAL / name) for name in ("trial.json", "native.json", "../report.json"))
    journal, wire = (read(TRIAL / name) for name in ("poses.json.gz", "wire.json.gz"))
    with (TRIAL / "trace.csv").open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    hashes = {name: sha(TRIAL/name) for name in ("world.sdf", "poses.json.gz", "trace.csv",
              "wire.json.gz", "native.json", "trial.json", "../report.json")}
    require(all(hashes[k] == v for k,v in trial["files"].items() if k in hashes), "Trial file hash mismatch")
    require(all(doc["run_id"] == RUN for doc in (trial,native,journal,report["cases"]["native"]))
            and native["mode"] == "QNX" and native["guest_elf_sha256"] == report["cases"]["native"]["controller_sha256"]
            and native["world_sha256"] == hashes["world.sdf"], "Native run or model mismatch")
    shutters = []
    for i in SHUTTERS:
        frame, row, exchange = journal["frames"][i], rows[i], wire[i]
        seq, stamp = i+1, frame["time_s"]
        packet, request = exchange["command"].split(), exchange["request"].split()
        require(frame["seq"] == exchange["seq"] == int(row["seq"]) == seq
                and stamp == float(row["time_s"]) and abs(stamp-seq*.01)<1e-12
                and request[:4] == ["LWTM1", RUN, hashes["world.sdf"], str(seq)] and float(request[4]) == stamp
                and packet[:4] == ["LWTM1","C",RUN,str(seq)] and len(packet) == 14, "Wrong shutter or QNX exchange")
        shutter = dict(seq=seq,time_s=stamp,native_reply=exchange["command"],pose_sha256=pickup.digest(frame["poses"]))
        for n,bay in enumerate(BAYS):
            name = "forklift_" + bay
            base = frame["poses"][name][journal["link_order"][name].index("base")]
            eye = [x+y for x,y in zip(base[:3], rotate(base[3:],MOUNT))]
            axis = rotate(base[3:],(math.cos(TILT),0.,math.sin(TILT)))
            up = rotate(base[3:],(-math.sin(TILT),0.,math.cos(TILT)))
            phase, drive, mast = row[bay+"_phase"], float(row[bay+"_drive_n"]), float(row[bay+"_mast_n"])
            require(packet[4+5*n] == phase and abs(float(packet[7+5*n])-drive)<1e-6
                    and abs(float(packet[8+5*n])-mast)<1e-6, "QNX effort or phase mismatch")
            shutter[bay] = dict(phase=phase,drive_n=drive,mast_n=mast,measured_mps=float(row[bay+"_forward_mps"]),
                               bottom_m=float(row[bay+"_bottom_m"]),xy_m=base[:2],yaw_rad=float(row[bay+"_yaw_rad"]),
                               eye_m=eye,forward=axis,up=up)
        shutters.append(shutter)
    return journal, shutters, hashes, native


def encode_command(ffmpeg, dest):
    return [str(ffmpeg), "-v","error","-nostdin","-y","-f","rawvideo","-pix_fmt","rgb24","-s","1920x1080",
            "-r",str(FPS),"-i","pipe:0","-an","-c:v","libx264","-threads","4","-preset","fast","-crf","21",
            "-maxrate","3800k","-bufsize","5000k","-g","25","-pix_fmt","yuv420p","-movflags","+faststart",str(dest)]


def receiving_wall(stage):
    """Close the cutaway's camera-facing end, behind both measured lanes."""
    from pxr import Gf, UsdGeom, UsdLux, UsdShade
    from isaac_bridge.endurance_vehicle import stencil
    from isaac_bridge.finish import block
    wall = "/World/Bays/ReceivingWall"
    looks = "/World/IndustrialHall/Looks/"

    def panel(name, center, size, finish):
        block(stage,wall+"/"+name,center,size,UsdShade.Material.Get(stage,looks+finish))

    panel("Liner",(13.31,1.535,4.12),(.19,13.74,8.24),"Panel")
    panel("Plinth",(13.19,1.535,.36),(.09,13.7,.72),"Concrete")
    for n in range(17):
        panel("Joint"+str(n),(13.20,-5.11+n*.81,4.50),(.026,.023,7.44),"PanelEdge")
    # Fit the survey's insulated portals, glazing, bumpers and vents at the
    # far end with the door face directed toward the two cameras.
    vestibule=UsdGeom.Xform.Define(stage,wall+"/Portals")
    vestibule.GetPrim().GetReferences().AddInternalReference("/World/IndustrialHall/DockDoors")
    vestibule.AddTranslateOp().Set((-6.94,2.80,0.))
    vestibule.AddRotateZOp().Set(180.)
    for ordinal,cy in enumerate((-3.40,.68,4.92)):
        prefix="Door"+str(ordinal)
        panel(prefix+"Nameplate",(12.82,cy,4.55),(.05,1.20,.43),"RackSteel")
        stencil(stage,wall+"/"+prefix+"Number",("02","03","20")[ordinal],.28,
                lambda u,v,y=cy:(12.785,y+.23-u,4.41+v),UsdShade.Material.Get(stage,looks+"Label"))
        panel(prefix+"Header",(13.08,cy,6.59),(.095,3.67,1.06),"DarkIron")
        for i in range(4):
            panel(prefix+"Glass"+str(i),(13.021,cy+(i-1.5)*.87,6.59),(.031,.82,.86),"LightFace")
    for i,y in enumerate((-4.79,-.86,3.18,7.65)):
        panel("Column"+str(i),(13.03,y,3.98),(.22,.20,7.96),"Structure")
        panel("Guard"+str(i),(12.89,y,.37),(.32,.31,.74),"Hazard")
    beam=UsdLux.RectLight.Define(stage,wall+"/Bounce")
    beam.CreateWidthAttr(8.)
    beam.CreateHeightAttr(4.)
    beam.CreateIntensityAttr(620.)
    beam.CreateColorAttr((.84,.91,1.))
    pos=Gf.Vec3d(7.45,1.42,5.2)
    UsdGeom.Xformable(beam).AddTransformOp().Set(Gf.Matrix4d().SetLookAt(
        pos,Gf.Vec3d(13.1,1.45,2.8),Gf.Vec3d(0,0,1)).GetInverse())


def appearance_sources():
    code, assets = pickup.studio.authorship()
    for module in ("capture_twin_mobile_pick", "capture_twin_front", "twin_front_finish", "twin_rack_print"):
        filename = f"isaac_bridge/{module}.py"
        code[filename] = sha(ROOT/filename, True)
    for filename in (twin_front_finish.FONT, twin_front_finish.PLY,
                     twin_front_finish.CONCRETE, twin_front_finish.NORMAL):
        assets[filename] = sha(ROOT/filename)
    return code, assets


def capture(folder, ffmpeg):
    from isaacsim import SimulationApp
    journal, frames, hashes, native = sources()
    folder.mkdir(parents=True, exist_ok=True)
    require(not (folder/"camera.json").exists(), "Choose an unused output directory")
    started = time.monotonic()
    app = SimulationApp(dict(headless=True,width=640,height=360,disable_viewport_updates=True,
                             multi_gpu=False, renderer="RealTimePathTracing",fast_shutdown=False))
    try:
        import carb
        import numpy as np
        import omni.replicator.core as rep
        import omni.timeline
        import omni.usd
        from PIL import Image
        from pxr import Gf, Usd, UsdGeom
        ctx = omni.usd.get_context()
        ctx.new_stage()
        stage = ctx.get_stage()
        stage.SetDefaultPrim(UsdGeom.Xform.Define(stage,"/World").GetPrim())
        UsdGeom.SetStageMetersPerUnit(stage,1.)
        UsdGeom.SetStageUpAxis(stage,UsdGeom.Tokens.z)
        timeline = omni.timeline.get_timeline_interface()
        timeline.pause()
        timeline.commit()
        rep.orchestrator.set_capture_on_play(False)
        cfg = carb.settings.get_settings()
        for key,val in SETTINGS.items():
            cfg.set("/rtx/"+key,val)
        require(cfg.get("/rtx/rendermode") == "RealTimePathTracing","GPU optical mode rejected")
        with tempfile.TemporaryDirectory(dir=ROOT/"build",prefix="twin-front-",ignore_cleanup_errors=True) as tmp, ExitStack() as scope:
            cache=Path(tmp)
            pickup.studio.warehouse(stage,cache)
            receiving_wall(stage)
            paths=pickup.rig_paths(stage,cache,journal["link_order"])
            twin_front_finish.install(stage,cache,ROOT,TRIAL/"world.sdf",paths)
            optics={}
            views={}
            for bay in BAYS:
                cam=UsdGeom.Camera.Define(stage,"/World/Front_"+bay)
                cam.CreateHorizontalApertureAttr(36.)
                cam.CreateVerticalApertureAttr(20.25)
                cam.CreateFocalLengthAttr(18/math.tan(math.radians(HFOV/2)))
                cam.CreateClippingRangeAttr((.025,120.))
                op=cam.AddTransformOp()
                product=rep.create.render_product(str(cam.GetPath()),SIZE)
                rgb=rep.AnnotatorRegistry.get_annotator("rgb")
                rgb.attach([product])
                scope.callback(product.destroy)
                scope.callback(rgb.detach,[product])
                dest=folder/("front-"+bay+".mp4")
                proc=scope.enter_context(subprocess.Popen(encode_command(ffmpeg,dest),stdin=subprocess.PIPE))
                scope.callback(proc.stdin.close)
                optics[bay]=(cam,op,rgb,proc)
                views[bay]=dict(file=dest.name,poster="front-"+bay+".jpg",grids=[],minimum_std=255.,maximum_transform_error=0.)
            for index,record in zip(SHUTTERS,frames,strict=True):
                pose=journal["frames"][index]["poses"]
                for bay in BAYS:
                    _,error=set_poses(stage,paths[bay],{"poses":{"rover":pose["forklift_"+bay],"pallet":pose["pallet_"+bay]}})
                    views[bay]["maximum_transform_error"]=max(error,views[bay]["maximum_transform_error"])
                    lens=record[bay]
                    eye=Gf.Vec3d(*lens["eye_m"])
                    forward=Gf.Vec3d(*lens["forward"])
                    up=Gf.Vec3d(*lens["up"])
                    cam,op,_,_=optics[bay]
                    op.Set(Gf.Matrix4d().SetLookAt(eye,eye+forward,up).GetInverse())
                    frustum=cam.GetCamera(Usd.TimeCode.Default()).frustum
                    for actual,expected in ((frustum.position,eye),(frustum.ComputeViewDirection(),forward),(frustum.ComputeUpVector(),up)):
                        require((actual-expected).GetLength()<1e-7,"USD optical axis differs from Gazebo-mounted lens")
                if index==0:
                    for _ in range(24):
                        app.update()
                rep.orchestrator.step(rt_subframes=4,delta_time=0,wait_for_render=True)
                require(not timeline.is_playing(),"Optical replay advanced simulation")
                for bay in BAYS:
                    _,_,rgb,proc=optics[bay]
                    px=np.ascontiguousarray(rgb.get_data()[:,:,:3])
                    sample=px[::12,::12]
                    require(px.shape==(1080,1920,3) and 15<sample.mean()<227 and sample.std()>18,"Unusable optical shutter "+bay)
                    image=Image.fromarray(px)
                    views[bay]["minimum_std"]=min(views[bay]["minimum_std"],float(sample.std()))
                    views[bay]["grids"].append(image.resize((16,9),Image.Resampling.BOX).tobytes().hex())
                    if index==0:
                        image.save(folder/views[bay]["poster"],quality=84,optimize=True)
                    proc.stdin.write(px.tobytes())
                if index%100==0:
                    print("TWIN FRONT",index//4+1,"/",len(frames),round(time.monotonic()-started,1),"s",flush=True)
            for bay in BAYS:
                proc=optics[bay][-1]
                proc.stdin.close()
                require(proc.wait()==0,"H.264 encoder failed")
                view=views[bay]
                view.update(sha256=sha(folder/view["file"]),poster_sha256=sha(folder/view["poster"]),
                            bytes=(folder/view["file"]).stat().st_size)
        code,assets=appearance_sources()
        metadata=dict(schema=SCHEMA,run_id=RUN,case="native",sources=hashes,source_code_sha256_lf=code,assets=assets,
            renderer="Isaac Sim 6.2 RTX",gpu=subprocess.check_output(["nvidia-smi","--id=0","--query-gpu=name,driver_version",
            "--format=csv,noheader"],text=True).strip(),settings=SETTINGS,wall_s=round(time.monotonic()-started,2),
            optical_physics_steps=0,rt_subframes=4,guest=native["guest_identity"],elf_sha256=native["guest_elf_sha256"],
            width=SIZE[0],height=SIZE[1],fps=FPS,frame_count=len(frames),views=views,frames=frames,
            hfov_deg=HFOV,pitch_deg=-12,mount_m=MOUNT,encoder=subprocess.check_output([str(ffmpeg),"-version"],text=True).splitlines()[0])
        (folder/"camera.json").write_bytes((json.dumps(metadata,ensure_ascii=False,separators=(",",":"),allow_nan=False)+"\n").encode())
        print("CAPTURED",folder,flush=True)
    finally:
        app.close()


def verify(folder,ffmpeg):
    _, frames, hashes, native=sources()
    report=read(folder/"camera.json")
    require(report["schema"]==SCHEMA and report["run_id"]==RUN and report["sources"]==hashes and report["frames"]==frames
            and report["elf_sha256"]==native["guest_elf_sha256"] and report["settings"]==SETTINGS and report["optical_physics_steps"]==0
            and (report["width"],report["height"],report["fps"],report["frame_count"])==(*SIZE,FPS,len(frames))
            and set(report["views"])==set(BAYS) and report["mount_m"]==list(MOUNT) and report["hfov_deg"]==HFOV,
            "Camera archive differs from the registered trial or lens")
    code,assets=appearance_sources()
    require((report["source_code_sha256_lf"],report["assets"])==(code,assets),"Optical source or material differs")
    for bay in BAYS:
        v=report["views"][bay]
        video,poster=folder/("front-"+bay+".mp4"),folder/("front-"+bay+".jpg")
        require(v["sha256"]==sha(video) and v["poster_sha256"]==sha(poster) and v["file"]==video.name and v["poster"]==poster.name
                and v["bytes"]==video.stat().st_size and v["maximum_transform_error"]<1e-7 and v["minimum_std"]>18
                and len(v["grids"])==len(frames) and all(len(g)==864 for g in v["grids"])
                and pickup.jpeg_dimensions(poster)==SIZE,"Mismatched media")
        if ffmpeg:
            ffprobe=ffmpeg.with_name("ffprobe"+ffmpeg.suffix)
            info=json.loads(subprocess.check_output([str(ffprobe),"-v","error","-select_streams","v:0",
                "-count_frames","-show_frames","-show_entries","frame=best_effort_timestamp_time:stream=codec_name,width,height,avg_frame_rate,nb_read_frames",
                "-of","json",str(video)]))
            expected={"codec_name":"h264","width":1920,"height":1080,"avg_frame_rate":"25/1","nb_read_frames":str(len(frames))}
            require(info["streams"]==[expected] and all(abs(float(a["best_effort_timestamp_time"])-i/FPS)<1e-5 for i,a in enumerate(info["frames"])), "Encoded timing mismatch")
            decoded=subprocess.check_output([str(ffmpeg),"-v","error","-i",str(video),"-vf","scale=16:9:flags=area","-f","rawvideo","-pix_fmt","rgb24","-"])
            n=16*9*3
            require(len(decoded)==len(frames)*n,"Incomplete decode")
            worst=max(sum(abs(a-b) for a,b in zip(bytes.fromhex(grid),decoded[i*n:(i+1)*n],strict=True))/n
                      for i,grid in enumerate(v["grids"]))
            require(worst<6.,"Decoded frame mismatch")
            print(f"{bay.upper()}: {len(frames)} decoded and matched shutters, worst 16×9 mean RGB error {worst:.2f}/255")
    require(report["views"]["a"]["sha256"]!=report["views"]["b"]["sha256"],"Lenses unexpectedly share media")
    print(f"PASS {RUN}: {len(frames)} registered pose/command pairs, two optical axes")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path,default=OUTPUT)
    parser.add_argument("--ffmpeg",type=Path)
    parser.add_argument("--check",action="store_true")
    args=parser.parse_args()
    if not args.check:
        if not args.ffmpeg or not args.ffmpeg.is_file():
            parser.error("Capture requires an installed FFmpeg binary")
        capture(args.out.resolve(),args.ffmpeg.resolve())
    verify(args.out,args.ffmpeg)
