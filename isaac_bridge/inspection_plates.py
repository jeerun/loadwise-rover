"""Photograph the two recorded machines for close mechanical inspection at 7680 x 4320."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from isaac_bridge.capture_review_master import digest, ensure_room, record_file
from isaac_bridge.capture_trial_masters import ARCHIVE, checked_frame
from isaac_bridge.industrial_gallery import textures
from isaac_bridge.lift_height_film import platform_scene, recording
from isaac_bridge.stockroom_finish import apply_stockroom_finish
from isaac_bridge.studio_atlas import stage_frame

WIDTH, HEIGHT, GUARD = 7680, 4320, 48
TILE_W, TILE_H = WIDTH//2, HEIGHT//2
SAMPLES = 128


def source(subject, frames):
    if subject == "cargo":
        folder = ROOT/"results/platform-lift/qnx-high"
        mission,order,rows = recording(folder)
        tick = round(mission["turn"]["time_s"]/.02)-1
        native = folder/"native-session/native.json"
        session = json.loads(native.read_bytes())
        if session["run_id"] != mission["run_id"] or not session["command_audit"]["matched_all"]:
            raise ValueError("The optical cargo pose has no matching native session")
        return dict(run=mission["run_id"],time_sim_s=rows[tick]["time_s"],tick=tick,
                    native_sha256=digest(native),pose_sha256=mission["artifact_sha256"]["poses.json.gz"]), dict(zip(order,rows[tick]["poses"]))
    hd = json.loads((ARCHIVE/"atlas.json").read_bytes())["shots"][26]
    data,physical,sha = checked_frame(frames/"26.json",hd)
    native = (ROOT/"results"/hd["directory"]).parent/"native.json"
    session = json.loads(native.read_bytes())
    if (session["session_id"] != data["run"] or session["status"] != "completed"
            or any(session["artifact_sha256"]["motion/"+name] != h for name,h in data["inputs"].items())):
        raise ValueError("The gripper pose does not belong to the completed native Scout experiment")
    return dict(run=data["run"],time_sim_s=physical["time_sim_s"],frame=data["frame"],
                evaluated_sha256=sha,native_sha256=digest(native),inputs=data["inputs"]), data


def photograph(app, subject, measured, out):
    import carb
    import numpy as np
    import omni.replicator.core as rep
    import omni.timeline
    import omni.usd
    from PIL import Image
    from pxr import UsdGeom
    from isaac_bridge.uhd_wheel_arch import refine_wheel_arches

    context = omni.usd.get_context()
    if subject == "cargo":
        stage_dir = out/"stage"
        stage_dir.mkdir()
        stage,place,_ = platform_scene(context,stage_dir)
        refine_wheel_arches(stage)
        place(measured)
        lens = "/World/LiftCamera"
    else:
        context.new_stage()
        stage = context.get_stage()
        stage_frame(stage,measured,textures(out/"textures"))
        lens = "/World/Capture"
    hall = apply_stockroom_finish(stage,out/"stockroom")
    clock = omni.timeline.get_timeline_interface()
    clock.pause()
    clock.commit()
    rep.orchestrator.set_capture_on_play(False)
    cfg = carb.settings.get_settings()
    for key,value in {"post/tonemap/op":4,"post/tonemap/filmIso":200.,"post/tonemap/whitepoint":6400.,
                      "post/aa/op":0,"post/motionblur/enabled":False,"post/dof/enabled":False,
                      "pathtracing/spp":8,"pathtracing/totalSpp":SAMPLES,
                      "pathtracing/maxBounces":6,"pathtracing/optixDenoiser/enabled":True}.items():
        cfg.set("/rtx/"+key,value)
    cfg.set("/rtx/rendermode","PathTracing")
    size = (TILE_W+2*GUARD,TILE_H+2*GUARD)
    product = rep.create.render_product(lens,size)
    annot = rep.AnnotatorRegistry.get_annotator("rgb")
    annot.attach([product])
    cam = UsdGeom.Camera.Get(stage,lens)
    full_w, full_h = cam.GetHorizontalApertureAttr().Get(),cam.GetVerticalApertureAttr().Get()
    def read_sensor():
        app.update()
        rep.orchestrator.step(rt_subframes=SAMPLES//8,delta_time=0.,wait_for_render=True)
        raw = np.asarray(annot.get_data())
        if raw.shape[:2] != (size[1],size[0]) or raw.dtype != np.uint8 or clock.is_playing():
            raise ValueError("Invalid tile raster or running physics timeline")
        return np.ascontiguousarray(raw[:,:,:3])
    def difference(a,b):
        def average(x):
            return np.asarray(Image.fromarray(x).resize((192,108),Image.Resampling.BOX),dtype="float32")
        return float(np.abs(average(a)-average(b)).mean())
    try:
        for _ in range(10):
            app.update()
        # Match the padded render product's aspect ratio for the untiled composition reference.
        cam.GetVerticalApertureAttr().Set(full_h * (size[1]/size[0]) / (HEIGHT/WIDTH))
        reference = read_sensor()
        if reference.std() < 12:
            reference = read_sensor()
        # The separate composition reference includes a narrow extra strip above and below frame.
        joined = np.empty((HEIGHT,WIDTH,3),dtype="uint8")
        tile_files = []
        tiles = {}
        for row in range(2):
            for col in range(2):
                cam.GetHorizontalApertureAttr().Set(full_w*size[0]/WIDTH)
                cam.GetVerticalApertureAttr().Set(full_h*size[1]/HEIGHT)
                cam.CreateHorizontalApertureOffsetAttr(full_w*((col+.5)/2-.5))
                cam.CreateVerticalApertureOffsetAttr(full_h*(.5-(row+.5)/2))
                tile = read_sensor()
                file = out/f"tile-{row}-{col}.png"
                Image.fromarray(tile).save(file,compress_level=2)
                tile_files.append(record_file(out,file,row=row,column=col))
                tiles[row,col] = tile
                joined[row*TILE_H:(row+1)*TILE_H,col*TILE_W:(col+1)*TILE_W] = tile[GUARD:GUARD+TILE_H,GUARD:GUARD+TILE_W]
                print(f"{subject} photographed tile {row},{col}",flush=True)
        # Compare the *same rays* in the overlap of each adjacent tile; exclude outermost denoising borders.
        overlaps = []
        b = GUARD//2
        for i in range(2):
            overlaps.append(difference(tiles[i,0][b:-b,-2*GUARD+b:-b],tiles[i,1][b:-b,b:2*GUARD-b]))
            overlaps.append(difference(tiles[0,i][-2*GUARD+b:-b,b:-b],tiles[1,i][b:2*GUARD-b,b:-b]))
        # Match horizontal field precisely in the separate reference with its slightly taller aspect.
        reference_h = round(reference.shape[1]*HEIGHT/WIDTH)
        top = (reference.shape[0]-reference_h)//2
        reference_crop = reference[top:top+reference_h]
        error = difference(reference_crop,joined)
        if max(overlaps)>12 or error>12 or not 14<joined.mean()<235 or joined.std()<12:
            raise ValueError(f"Independent tile overlap/composition check failed: {overlaps} and {error}")
        reference_file = out/"composition.png"
        Image.fromarray(reference_crop).save(reference_file,compress_level=2)
        file = out/(subject+"-8k.jpg")
        Image.fromarray(joined).save(file,quality=98,subsampling=0)
        # Verify the mobile/portable display copy against the 33 MP sensor assembly.
        with Image.open(file) as encoded:
            decoded = np.asarray(encoded.convert("RGB"))
        jpeg_error = sum(np.abs(a.astype("int16")-b.astype("int16")).sum(dtype="int64")
                         for a,b in zip(joined,decoded))/joined.size
        if jpeg_error>3:
            raise ValueError("Fine-detail JPEG is too far from the lossless tile pixels")
        return dict(photo=record_file(out,file),tiles=tile_files,guard_px=GUARD,sensor_size=size,
                    composition=record_file(out,reference_file),composition_mae=error,
                    overlap_mae=overlaps,jpeg_full_raster_mae=float(jpeg_error),stockroom_finish=hall,
                    tone_operator=cfg.get("/rtx/post/tonemap/op"),render_mode=cfg.get("/rtx/rendermode"),
                    samples_setting=SAMPLES)
    finally:
        annot.detach([product])
        product.destroy()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("subject",choices=["cargo","scout"])
    parser.add_argument("--frames",type=Path,default=ROOT/"build/final-studio-frames")
    parser.add_argument("--workspace",type=Path,default=ROOT/"build/master-4k")
    parser.add_argument("--plan",action="store_true")
    args = parser.parse_args()
    provenance,measured = source(args.subject,args.frames)
    if args.plan:
        print(json.dumps(provenance,indent=2))
        return
    from isaacsim import SimulationApp
    from isaac_bridge.resources import ResourceSamples
    start = time.monotonic()
    workspace = args.workspace.resolve()
    workspace.mkdir(parents=True,exist_ok=True)
    lock = workspace/".capture.lock"
    with lock.open("x",encoding="ascii") as handle:
        handle.write(f"pid={os.getpid()} inspection={args.subject}\n")
    try:
        ensure_room(workspace,1_250_000_000)
        out = workspace/("inspection-"+args.subject)
        out.mkdir()
        resources = ResourceSamples()
        try:
            app = SimulationApp({"headless":True,"width":640,"height":360,"disable_viewport_updates":True,
                                 "multi_gpu":False,"renderer":"PathTracing","fast_shutdown":False})
            try:
                report = photograph(app,args.subject,measured,out)
            finally:
                app.close()
        finally:
            resource_report = resources.finish()
        report.update(schema="loadwise-inspection-plate/1",mode="RECORDED REPLAY",dimensions=[WIDTH,HEIGHT],
                      source=provenance,resources=resource_report,wall_s=round(time.monotonic()-start,3),
                      revision=subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip(),
                      script_sha256_lf=hashlib.sha256(Path(__file__).read_bytes().replace(b"\r\n",b"\n")).hexdigest())
        (out/"plate.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n",encoding="utf8")
        print(f"Verified {args.subject} 7680 x 4320 original",flush=True)
    finally:
        lock.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
