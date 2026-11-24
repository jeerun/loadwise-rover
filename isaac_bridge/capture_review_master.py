"""Capture a bounded, native UHD master of measured onboard deck motion."""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import statistics
import subprocess
import sys
import threading
import time
import traceback

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from isaac_bridge.lift_height_film import platform_scene,recording

SIZE=(3840,2160)
BUDGET=500_000_000_000
MAX_PNG=26_000_000
MAX_EXR=54_000_000
FREE_RESERVE=200_000_000_000
COMPONENTS=("isaac_bridge/lift_height_film.py","isaac_bridge/lifting_hardware.py",
            "isaac_bridge/finish.py","isaac_bridge/industrial_gallery.py","isaac_bridge/industrial_vehicle.py",
            "isaac_bridge/industrial_racks.py","isaac_bridge/stage.py","isaac_bridge/render_replay.py",
            "isaac_bridge/replay_stage.py","operator_ui/export_studio_assets.py","sim/parameters.py",
            "sim/gazebo_world.py","sim/profiles.json")


def digest(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source,"sha256").hexdigest()


def record_file(out,path,**fields):
    return dict(file=path.relative_to(out).as_posix(),bytes=path.stat().st_size,sha256=digest(path),**fields)


def contents(root):
    return sum(p.stat().st_size for p in root.rglob("*") if p.is_file())


def ensure_room(workspace,amount):
    used=contents(workspace)
    if used+amount>BUDGET or shutil.disk_usage(workspace).free<amount+FREE_RESERVE:
        raise ValueError(f"Master workspace contains {used:,} bytes. Cannot reserve {amount:,} more.")
    return used


def sample_gpu(executable,log,stop):
    """Finite calls prevent an orphan GPU logger after a native renderer crash."""
    command=[executable,"--id=0","--query-gpu=memory.used,utilization.gpu","--format=csv,noheader,nounits"]
    while not stop.is_set():
        try:
            subprocess.run(command,stdout=log,stderr=subprocess.DEVNULL,timeout=4,check=True,
                           creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            log.flush()
        except (subprocess.SubprocessError,OSError):
            break
        stop.wait(.5)


def selected(rows,mission,shot,fps):
    turn=round(mission["turn"]["time_s"]*50)
    begin,end=(turn-37,turn+83) if shot=="turn" else (1,len(rows))
    out=[row for row in rows if begin<=row["tick"]+1<=end and (row["tick"]+1)%(50//fps)==0]
    if not out:
        raise ValueError("No recorded state in requested interval")
    return out


def camera_view(stage,pose,kind):
    if kind=="follow":
        return
    from pxr import Gf,UsdGeom
    from isaac_bridge.lift_height_film import transform
    base=transform(pose["base"])
    if kind=="linkage":
        target=base.Transform(Gf.Vec3d(0,-.07,.565))
        eye=base.Transform(Gf.Vec3d(.68,-1.20,.55))
        focal=.399
    else:
        center=base.ExtractTranslation()
        target=center+Gf.Vec3d(0,0,.37)
        eye=center+Gf.Vec3d(1.55,-2.40,1.85)
        focal=.37
    cam=UsdGeom.Camera(stage.GetPrimAtPath("/World/LiftCamera"))
    cam.GetOrderedXformOps()[0].Set(Gf.Matrix4d().SetLookAt(eye,target,Gf.Vec3d(0,0,1)).GetInverse())
    cam.GetFocalLengthAttr().Set(focal)


def pixel_sheet(reference,master,destination,profile):
    from PIL import Image,ImageDraw,ImageFont
    with Image.open(reference) as a,Image.open(master) as b:
        if a.size!=(1920,1080) or b.size!=SIZE:
            raise ValueError("Wrong matched camera pixel dimensions")
        boxes={"upper rocker and swivel pins":(840,384,1070,524),"wheel arch and service plate":(1024,789,1254,929)}
        if profile=="low":
            boxes={"folded lift and tray rollers":(791,656,1021,796),"wheel arch and hub":(1000,827,1230,967)}
        sheet=Image.new("RGB",(2*460+36,2*(280+40)+43),(20,24,25))
        draw=ImageDraw.Draw(sheet)
        try:
            font=ImageFont.truetype("arial.ttf",18)
        except OSError:
            font=ImageFont.load_default()
        for col,label in enumerate(("1920 x 1080  /  2x pixel view","3840 x 2160  /  1:1 pixel view")):
            draw.text((12+col*472,9),label,fill=(240,241,236),font=font)
        for row,(label,box) in enumerate(boxes.items()):
            y=42+row*320
            sheet.paste(a.crop(box).resize((460,280),resample=Image.Resampling.NEAREST),(12,y))
            sheet.paste(b.crop(tuple(2*n for n in box)),(484,y))
            draw.text((12,y+284),label,fill=(237,197,123),font=font)
        sheet.save(destination,compress_level=2)
    return boxes


def encode(exe,out,frames,fps,max_bytes,shot):
    video=out/f"cargo-{shot}-4k.mp4"
    subprocess.run([str(exe),"-nostdin","-loglevel","error","-n","-framerate",str(fps),"-i",
                    str(out/"frames/%06d.png"),"-frames:v",str(len(frames)),"-an","-c:v","libx264",
                    "-preset","fast","-crf","17","-maxrate","80M","-bufsize","80M","-g",str(fps),
                    "-threads","6","-pix_fmt","yuv420p","-movflags","+faststart","-fs",str(max_bytes),str(video)],check=True)
    probe=exe.with_name("ffprobe"+exe.suffix)
    stream=json.loads(subprocess.check_output([str(probe),"-v","error","-count_frames","-select_streams","v:0",
                 "-show_entries","stream=width,height,nb_read_frames,r_frame_rate,codec_name,pix_fmt,duration",
                 "-of","json",str(video)]))["streams"][0]
    if ([stream["width"],stream["height"]]!=list(SIZE) or int(stream["nb_read_frames"])!=len(frames)
            or stream["r_frame_rate"]!=f"{fps}/1" or stream["codec_name"]!="h264"
            or abs(float(stream["duration"])-len(frames)/fps)>.001):
        raise ValueError(f"Encoded master differs from the native render sequence: {stream}")
    return record_file(out,video,ffprobe=stream)


def store_hdr(out,path,pixels,source_tick,readback):
    """Preserve the renderer's RGBA16F color AOV as lossless RGB half OpenEXR."""
    import cv2
    import numpy as np
    rgba=np.asarray(pixels)
    if rgba.shape!=(2160,3840,4) or rgba.dtype!=np.float16:
        raise ValueError(f"Expected native RGBA16F at 3840 x 2160. Received {rgba.shape} {rgba.dtype}.")
    # OpenCV expects BGR float32 input. Widening and narrowing a finite binary16
    # is exact; OpenEXR stores HALF, with lossless ZIP scanline compression.
    bgr=np.ascontiguousarray(rgba[:,:,:3][:,:,::-1],dtype=np.float32)
    low,high=float(bgr.min()),float(bgr.max())
    if not math.isfinite(low) or not math.isfinite(high) or high<=low:
        raise ValueError("Invalid native HDR color range")
    if not cv2.imwrite(str(path),bgr,[cv2.IMWRITE_EXR_TYPE,cv2.IMWRITE_EXR_TYPE_HALF,
                        cv2.IMWRITE_EXR_COMPRESSION,cv2.IMWRITE_EXR_COMPRESSION_ZIP]):
        raise RuntimeError("OpenEXR encoder failed")
    if readback and not np.array_equal(bgr,cv2.imread(str(path),cv2.IMREAD_UNCHANGED)):
        raise ValueError("Decoded linear-sample values differ from the measured float AOV")
    if path.stat().st_size>MAX_EXR:
        raise ValueError("OpenEXR exceeded resource reservation")
    return record_file(out,path,aov="HdrColor",input_format="RGBA16F",stored_format="OpenEXR RGB HALF ZIP",
                       source_tick=source_tick,min_rgb=low,max_rgb=high,exact_full_pixel_readback=readback)


def capture(args,out,workspace,order,mission,rows,frames):
    from isaacsim import SimulationApp
    # The visible Kit widget otherwise allocates a second ray-tracing framebuffer.
    # The sole sensor below has its own native, full-size render product.
    app=SimulationApp({"headless":True,"width":640,"height":360,"multi_gpu":False,
                       "disable_viewport_updates":True,"renderer":"PathTracing","fast_shutdown":False})
    try:
        import carb
        import numpy as np
        import omni.replicator.core as rep
        import omni.timeline
        import omni.usd
        from PIL import Image
        cache=out/"stage"
        cache.mkdir()
        stage,place,rig=platform_scene(omni.usd.get_context(),cache)
        if args.shot=="full":
            from isaac_bridge.uhd_wheel_arch import refine_wheel_arches
            from isaac_bridge.master_guard_witness import export_guard_witness
            rig["uhd_wheel_arches"]=refine_wheel_arches(stage)
            rig["guard_meshes"]=export_guard_witness(stage,out)
        print("Recorded product skin and link rig ready",flush=True)
        timeline=omni.timeline.get_timeline_interface()
        timeline.pause()
        timeline.commit()
        rep.orchestrator.set_capture_on_play(False)
        product=rep.create.render_product("/World/LiftCamera",SIZE)
        rgb=rep.AnnotatorRegistry.get_annotator("rgb")
        rgb.attach([product])
        hdr=None
        if args.hdr!="off" and not args.direct_reference:
            hdr=rep.AnnotatorRegistry.get_annotator("HdrColor")
            hdr.attach([product])
        cfg=carb.settings.get_settings()
        for key,value in {"post/tonemap/op":4,"post/tonemap/filmIso":200.,"post/tonemap/whitepoint":6400.,
                          "post/motionblur/enabled":False,"post/dof/enabled":False,"post/aa/op":0,
                          "pathtracing/totalSpp":192,"pathtracing/spp":8,"pathtracing/maxBounces":6,
                          "pathtracing/optixDenoiser/enabled":True}.items():
            cfg.set("/rtx/"+key,value)
        for _ in range(4):
            app.update()
        cfg.set("/rtx/rendermode","PathTracing")

        def photograph(row,spp,path,kind,mode="PathTracing"):
            started=time.monotonic()
            want_hdr=hdr is not None and (args.hdr=="all" or path.parent==out)
            ensure_room(workspace,MAX_PNG+(MAX_EXR if want_hdr else 0))
            poses=dict(zip(order,row["poses"]))
            place(poses)
            camera_view(stage,poses,kind)
            is_path=mode=="PathTracing"
            if is_path:
                cfg.set("/rtx/pathtracing/totalSpp",spp)
            subframes=math.ceil(spp/8) if is_path else args.rtx_subframes
            if path.parent==out:
                print(f"Native sensor {path.name} at {row['time_s']:.2f}s, {spp} spp",flush=True)
            app.update()
            then=time.monotonic()
            rep.orchestrator.step(rt_subframes=subframes,delta_time=0,wait_for_render=True)
            raw=np.asarray(rgb.get_data())
            if raw.ndim!=3 or raw.shape[2]<3:
                raise ValueError(f"Native sensor missed tick {row['tick']}: {raw.shape} {raw.dtype}")
            data=np.ascontiguousarray(raw[:,:,:3])
            elapsed=time.monotonic()-then
            actual_mode=cfg.get("/rtx/rendermode")
            sample=data[::8,::8]
            if (data.shape!=(2160,3840,3) or data.dtype!=np.uint8 or timeline.is_playing()
                    or actual_mode!=mode or sample.std()<12 or not 12<sample.mean()<230):
                raise ValueError(f"Invalid frame at tick {row['tick']}: {data.shape} {data.dtype}, "
                                 f"mode {actual_mode!r} (requested {mode!r}), playing {timeline.is_playing()}, "
                                 f"pixel mean {sample.mean():.1f}, standard deviation {sample.std():.1f}")
            Image.fromarray(data).save(path,compress_level=2)
            if path.stat().st_size>MAX_PNG:
                raise ValueError("PNG exceeded worst-case resource estimate")
            item=record_file(out,path,source_tick=row["tick"],sim_time_s=row["time_s"],
                               render_mode=mode,samples_setting=spp if is_path else None,rt_subframes=subframes,
                               aa_mode_setting=cfg.get("/rtx/post/aa/op"),render_wall_s=round(elapsed,4),
                               frame_wall_s=round(time.monotonic()-started,4),camera=kind)
            if want_hdr:
                check=path.parent==out or path.name=="000000.png" or row is frames[-1]
                item["hdr"]=store_hdr(out,path.with_suffix(".exr"),hdr.get_data(),row["tick"],check)
                item["frame_wall_s"]=round(time.monotonic()-started,4)
            return item

        film_dir=out/"frames"
        film_dir.mkdir()
        turn=min(rows,key=lambda row:abs(row["time_s"]-mission["turn"]["time_s"]))
        prior=json.loads((ROOT/"results/lift-height-review/media.json").read_bytes())["clips"][
            "platform" if args.profile=="high" else "platform-low"]
        matched=min(rows,key=lambda row:abs(row["time_s"]-prior["poster_sim_time_s"]))
        compare_ref=ROOT/"results/lift-height-review"/prior["poster"]
        if digest(compare_ref)!=prior["poster_sha256"] or abs(matched["time_s"]-prior["poster_sim_time_s"])>1e-8:
            raise ValueError("Could not authenticate matched native pose and full-HD photograph")
        direct=None
        if args.direct_reference:
            direct=photograph(matched,192,out/"direct-reference-4k.png","follow")
            direct["attached_color_aovs"]=["LdrColor"]
            hdr=rep.AnnotatorRegistry.get_annotator("HdrColor")
            hdr.attach([product])
            for _ in range(4):
                app.update()
        hero=photograph(turn,192,out/"turn-4k.png",args.camera)
        paired=photograph(matched,192,out/"matched-4k.png","follow")
        sheet=out/"inspection-1to1.png"
        ensure_room(workspace,MAX_PNG)
        boxes=pixel_sheet(compare_ref,out/paired["file"],sheet,args.profile)
        comparison=record_file(out,sheet,source_1080p=compare_ref.relative_to(ROOT).as_posix(),
                   source_1080p_sha256=prior["poster_sha256"],source_2160p=paired["file"],crops_in_1080p_pixels=boxes,
                   source_tick=matched["tick"],sim_time_s=matched["time_s"])
        print(f"UHD hero {hero['sim_time_s']:.2f}s; matched photograph {paired['sim_time_s']:.2f}s",flush=True)
        mode="PathTracing" if args.movie_renderer=="path" else "RealTimePathTracing"
        aa=0
        if mode=="RealTimePathTracing":
            cfg.set("/rtx/rendermode",mode)
            # In the installed Isaac 6.2 RTX settings UI, AA op 4 is DLAA at
            # native pixel density. Op 3 selects lower-resolution DLSS Super Resolution.
            aa=4 if cfg.get("/rtx-transient/post/dlss/supported") else 0
            cfg.set("/rtx/post/aa/op",aa)
            place(dict(zip(order,frames[0]["poses"])))
            for _ in range(6):
                app.update()
            for _ in range(3):
                rep.orchestrator.step(rt_subframes=4,delta_time=0,wait_for_render=True)
            print(f"Native motion renderer {cfg.get('/rtx/rendermode')} and AA {cfg.get('/rtx/post/aa/op')} ready",flush=True)
        sequence=[]
        with (out/"capture-frames.jsonl").open("x",encoding="utf8",newline="\n") as journal:
            for i,row in enumerate(frames):
                sequence.append(photograph(row,args.samples,film_dir/f"{i:06d}.png",args.camera,mode))
                journal.write(json.dumps(sequence[-1],separators=(",",":"))+"\n")
                journal.flush()
                if i%25==0:
                    print(f"UHD {i+1}/{len(frames)}   {row['time_s']:.2f}s   {sequence[-1]['bytes']:,} bytes",flush=True)
        if hdr is not None:
            hdr.detach([product])
        rgb.detach([product])
        product.destroy()
        metadata=dict(hero=hero,matched_still=paired,comparison=comparison,direct_reference=direct,
                      scene=rig,renderer="Isaac Sim 6.2.0, native RGB8 render product",samples_per_step=8,
                      movie_render_mode=mode,portrait_render_mode="PathTracing",movie_aa_setting=aa,
                      movie_aa="DLAA at native resolution" if aa==4 else "Off",render_product_dimensions=list(SIZE),
                      journal=record_file(out,out/"capture-frames.jsonl"))
        checkpoint=out/"rendered-samples.json"
        checkpoint.write_text(json.dumps(dict(phase="GPU acquisition complete; encode pending",count=len(sequence),
                                   **metadata),indent=2,allow_nan=False)+"\n",encoding="utf8",newline="\n")
        return dict(**metadata,sequence=sequence,acquisition_checkpoint=record_file(out,checkpoint))
    except Exception:
        detail=traceback.format_exc()
        (out/"capture-error.txt").write_text(detail,encoding="utf8")
        print(detail,flush=True)
        raise
    finally:
        app.close()


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--workspace",type=Path,default=ROOT/"build/master-4k")
    p.add_argument("--name",default="cargo")
    p.add_argument("--profile",choices=("low","high"),default="high")
    p.add_argument("--shot",choices=("turn","full"),default="turn")
    p.add_argument("--camera",choices=("follow","aisle","linkage"),default="follow")
    p.add_argument("--fps",type=int,choices=(25,50),default=25)
    p.add_argument("--samples",type=int,choices=(24,48,64,96,128),default=48)
    p.add_argument("--movie-renderer",choices=("path","rtx"),default="path",
                   help="Path tracing throughout or native RTX motion with path-traced portraits.")
    p.add_argument("--rtx-subframes",type=int,choices=(2,4,6,8),default=4)
    p.add_argument("--hdr",choices=("off","stills","all"),default="off",
                   help="Save the actual RGBA16F HdrColor buffer as RGB half OpenEXR.")
    p.add_argument("--direct-reference",action="store_true",help="Capture the matched pose once using only the original LDR color buffer before attaching HDR.")
    p.add_argument("--ffmpeg",type=Path,default=shutil.which("ffmpeg"))
    args=p.parse_args()
    if args.direct_reference and args.hdr=="off":
        p.error("A direct LDR-only comparison requires HDR capture")
    if args.hdr!="off":
        os.environ.setdefault("OPENCV_IO_ENABLE_OPENEXR","1")
    if not re.fullmatch(r"[a-z][a-z0-9-]{0,48}",args.name):
        p.error("Choose a simple, unique package name")
    if not args.ffmpeg or not args.ffmpeg.is_file() or not args.ffmpeg.with_name("ffprobe"+args.ffmpeg.suffix).is_file():
        p.error("Pass an installed FFmpeg executable with ffprobe alongside it")
    workspace=args.workspace.resolve()
    workspace.mkdir(parents=True,exist_ok=True)
    out=workspace/args.name
    if out.exists():
        p.error("Choose an unused package name to preserve earlier master files")
    if not all((ROOT/"build/industrial-textures"/(k+".png")).is_file() for k in
               ("epoxy-srgb","epoxy-normal","epoxy-roughness","plate","consignment")):
        p.error("First run python -m isaac_bridge.prepare_lift_assets")
    folder=ROOT/"results/platform-lift"/("qnx-"+args.profile)
    native=folder/"native-session/native.json"
    mission,order,rows=recording(folder)
    evidence=json.loads(native.read_bytes())
    if (evidence["run_id"]!=mission["run_id"] or evidence["status"]!="passed"
            or not evidence["command_audit"]["matched_all"] or
            evidence["response_count"]!=2*len(rows) or
            evidence["physical_artifact_sha256"]!={**mission["artifact_sha256"],"mission.json":digest(folder/"mission.json")}):
        raise ValueError("Native response receipt and physical source disagree")
    frames=selected(rows,mission,args.shot,args.fps)
    video_cap=int(15_000_000*(len(frames)/args.fps+2))
    hdr_count=len(frames)+2 if args.hdr=="all" else 2 if args.hdr=="stills" else 0
    reserve=MAX_PNG*(len(frames)+3+int(args.direct_reference))+MAX_EXR*hdr_count+180_000_000+2*video_cap
    lock=workspace/".capture.lock"
    try:
        handle=lock.open("x",encoding="utf8")
    except FileExistsError:
        raise SystemExit(f"Master workspace is in use. Inspect the owner recorded in {lock}.")
    try:
        with handle:
            handle.write(f"pid={os.getpid()} package={args.name}\n")
        used_before=ensure_room(workspace,reserve)
        available=shutil.disk_usage(workspace).free
        out.mkdir()
        script=Path(__file__).read_bytes()
        snap=out/"capture-snapshot.py"
        snap.write_bytes(script)
        generator_digest=hashlib.sha256(script.replace(b"\r\n",b"\n")).hexdigest()
        component_paths=(*COMPONENTS,"isaac_bridge/uhd_wheel_arch.py","isaac_bridge/master_guard_witness.py") if args.shot=="full" else COMPONENTS
        components={name:hashlib.sha256((ROOT/name).read_bytes().replace(b"\r\n",b"\n")).hexdigest()
                    for name in component_paths}
        source_revision=subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip()
        invocation=[Path(sys.argv[0]).name,*sys.argv[1:]]
        then=time.monotonic()
        smi=shutil.which("nvidia-smi")
        device=None
        track=None
        stop_sampling=threading.Event()
        csv=out/"gpu.csv"
        with csv.open("w",encoding="utf8") as log:
            if smi:
                device=subprocess.check_output([smi,"--id=0","--query-gpu=name,driver_version,memory.total",
                                               "--format=csv,noheader,nounits"],text=True).strip()
                track=threading.Thread(target=sample_gpu,args=(smi,log,stop_sampling),daemon=True)
                track.start()
            try:
                report=capture(args,out,workspace,order,mission,rows,frames)
            finally:
                if track:
                    stop_sampling.set()
                    track.join()
        gpu_samples=[tuple(map(int,row.split(","))) for row in csv.read_text().splitlines()
                     if re.fullmatch(r"\s*\d+\s*,\s*\d+\s*",row)]
        ensure_room(workspace,2*video_cap+2_000_000)
        report["movie"]=encode(args.ffmpeg,out,frames,args.fps,video_cap,args.shot)
        times=[r["render_wall_s"] for r in report["sequence"]]
        report.update(schema="loadwise-review-master/1",mode="RECORDED REPLAY",dimensions=list(SIZE),
                      run_id=mission["run_id"],source_dir=folder.relative_to(ROOT).as_posix(),
                      pose_sha256=digest(folder/"poses.json.gz"),native_receipt_sha256=digest(native),
                      physical_source_sha256=mission["artifact_sha256"],profile=args.profile,shot=args.shot,
                      camera=args.camera,hdr=args.hdr,fps=args.fps,frames=len(frames),first_sim_time_s=frames[0]["time_s"],
                      last_sim_time_s=frames[-1]["time_s"],source_tick_stride=50//args.fps,
                      budget_bytes=BUDGET,shared_workspace_bytes_before=used_before,minimum_free_reserve_bytes=FREE_RESERVE,
                      disk_free_before_bytes=available,package_bytes_before_receipt=contents(out),
                      workspace_bytes_before_receipt=contents(workspace),device=device,gpu_samples=len(gpu_samples),
                      gpu_sample_method="finite nvidia-smi queries with 0.5 s between completions",
                      device_peak_used_mib=max((v[0] for v in gpu_samples),default=None),
                      device_peak_util_percent=max((v[1] for v in gpu_samples),default=None),
                      frame_render_wall_s_p50=statistics.median(times),
                      frame_render_wall_s_p95=sorted(times)[math.ceil(.95*len(times))-1],
                      total_wall_s=round(time.monotonic()-then,3),
                      source_revision=source_revision,source_script_sha256_lf=generator_digest,
                      source_snapshot=record_file(out,snap),component_sources_sha256_lf=components,
                      invocation=invocation,ffmpeg_version=subprocess.check_output([str(args.ffmpeg),"-version"],
                      text=True).splitlines()[0])
        (out/"master.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n",encoding="utf8",newline="\n")
        if contents(workspace)>BUDGET:
            raise RuntimeError("Unexpected concurrent write to the capture workspace")
        print(f"READY {out}   {contents(out):,} bytes   {len(frames)} decoded UHD frames",flush=True)
    finally:
        lock.unlink(missing_ok=True)


if __name__=="__main__":
    main()
