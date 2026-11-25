"""Capture a registered UHD still of the rotary Scout in a precision sample cell."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from isaac_bridge.capture_scout_grip import ASSETS, CODE, assemble, digest, jpeg_dimensions
from isaac_bridge.capture_scout_pivot import HERO, REQUIRED, trial_data

REVIEW = ROOT / "results/scout-pivot-grip"
SOURCES = (*CODE, "isaac_bridge/capture_scout_pivot.py", "isaac_bridge/scout_precision_cell.py",
           "isaac_bridge/capture_scout_pivot_editorial.py")
SIZE = (3840, 2160)
CAMERA = dict(eye_m=(.503, -.293, .222), target_m=(.026, .007, .082), focal_length_mm=46.5)


def fingerprints():
    return {name: hashlib.sha256((ROOT/name).read_bytes().replace(b"\r\n",b"\n")).hexdigest() for name in SOURCES}


def native_frame():
    trial = trial_data(REVIEW/"native/motion")
    row = next(f for f in trial["frames"] if f["time_s"] == HERO)
    witness = next(w for w in trial["witness"] if w["seq"] == row["seq"])
    return trial, row, witness


def record(output):
    trial, frame, witness = native_frame()
    mechanism = REVIEW/"mechanism.json.gz"
    model = json.loads(gzip.decompress(mechanism.read_bytes()))
    if model["run_id"] != trial["run_id"] or model["source_geometry_sha256"] != trial["geometry_sha256"]:
        raise ValueError("The optical mechanism does not match the physical session")
    source_hashes = fingerprints()
    output.mkdir(parents=True, exist_ok=False)
    from isaacsim import SimulationApp
    app = SimulationApp(dict(headless=True,width=640,height=360,disable_viewport_updates=True,
                             multi_gpu=False,fast_shutdown=False,renderer="PathTracing"))
    try:
        import carb
        import numpy as np
        import omni.replicator.core as rep
        import omni.timeline
        import omni.usd
        from PIL import Image
        from pxr import Gf, Usd, UsdGeom
        from isaac_bridge.finish import bind, material
        from isaac_bridge.product_motion import rigid
        from isaac_bridge.scout_precision_cell import dress

        ctx = omni.usd.get_context()
        ctx.new_stage()
        stage = ctx.get_stage()
        timeline = omni.timeline.get_timeline_interface()
        timeline.pause()
        timeline.commit()
        rep.orchestrator.set_capture_on_play(False)
        cfg = carb.settings.get_settings()
        settings = {"post/tonemap/op":4,"post/tonemap/filmIso":170.,"post/tonemap/whitepoint":6100.,
                    "post/aa/op":0,"post/motionblur/enabled":False,"post/dof/enabled":False,
                    "pathtracing/spp":8,"pathtracing/maxBounces":7,"pathtracing/optixDenoiser/enabled":True}
        for key,value in settings.items():
            cfg.set("/rtx/"+key,value)
        with tempfile.TemporaryDirectory(dir=ROOT/"build",ignore_cleanup_errors=True) as tmp:
            ops, specimen, scene = assemble(stage,model,Path(tmp),REQUIRED,CAMERA)
            scene["optical_backdrop"] = dress(stage,Path(tmp))
            errors = {}
            readback = {}
            for link,op in sorted(ops.items()):
                xyz = frame["poses"][frame["links"].index(link)]
                expected = rigid(xyz)
                op.Set(Gf.Matrix4d(expected.tolist()))
                matrix = np.asarray(UsdGeom.Xformable(op.GetAttr().GetPrim()).ComputeLocalToWorldTransform(Usd.TimeCode.Default()))
                errors[link] = float(np.max(np.abs(matrix-expected)))
                readback[link] = matrix.tolist()
            if max(errors.values()) > 1.e-8:
                raise ValueError("The visual link path changed a measured world transform")
            cfg.set("/rtx/rendermode","PathTracing")
            product = rep.create.render_product("/World/PickupCamera",SIZE)
            rgb = rep.AnnotatorRegistry.get_annotator("rgb")
            rgb.attach([product])
            for _ in range(12):
                app.update()

            def expose(samples):
                cfg.set("/rtx/pathtracing/totalSpp",samples)
                app.update()
                start = time.perf_counter()
                rep.orchestrator.step(rt_subframes=samples//8,delta_time=0.,wait_for_render=True)
                pixels = np.ascontiguousarray(np.asarray(rgb.get_data())[:,:,:3])
                if (pixels.shape != (SIZE[1],SIZE[0],3) or pixels.dtype != np.uint8
                        or pixels[::12,::12].std()<18 or timeline.is_playing()
                        or cfg.get("/rtx/rendermode")!="PathTracing"):
                    raise ValueError("Unexpected render mode, sensor, data type or running timeline")
                return pixels, time.perf_counter()-start

            beauty, seconds = expose(384)
            photo = output/"editorial-4k.jpg"
            Image.fromarray(beauty).save(photo,quality=97,subsampling=0)
            print("Native 4K photograph ready",photo,flush=True)
            surprise = material(stage,"EditorialSubjectWitness",(.002,.003,.002),.88,0,(3,.001,3))
            for prim,_ in specimen:
                bind(prim,surprise)
            probe,_ = expose(48)
            for prim,original in specimen:
                bind(prim,original)
            view = UsdGeom.Camera.Get(stage,"/World/PickupCamera").GetCamera(Usd.TimeCode.Default()).frustum
            project=np.array(view.ComputeViewMatrix())@np.array(view.ComputeProjectionMatrix())
            cache=UsdGeom.BBoxCache(Usd.TimeCode.Default(),["default","render"])

            def screen_bounds(path):
                b=cache.ComputeWorldBound(stage.GetPrimAtPath(path)).ComputeAlignedRange()
                corners=np.array([[x,y,z,1] for x in (b.GetMin()[0],b.GetMax()[0])
                                  for y in (b.GetMin()[1],b.GetMax()[1]) for z in (b.GetMin()[2],b.GetMax()[2])])
                cp=corners@project
                uv=(cp[:,:2]/cp[:,3,None]*[.5,-.5]+.5)*SIZE
                return np.array([uv.min(axis=0),uv.max(axis=0)])

            dial=screen_bounds("/World/InspectionBench/Comparator/Bezel")
            fingers=np.array([screen_bounds("/World/Rig/"+link) for link in ("wrist_l","wrist_r","pad_l","pad_r","specimen")])
            finger_region=np.array([fingers[:,0,:].min(axis=0),fingers[:,1,:].max(axis=0)])
            gap=np.maximum(np.maximum(dial[0]-finger_region[1],finger_region[0]-dial[1]),0)
            if np.linalg.norm(gap)<22:
                raise ValueError("The background comparator overlaps the hands in this camera")
            scene["composition"] = dict(comparator_pixel_bounds=dial.tolist(),gripper_pixel_bounds=finger_region.tolist(),
                                        separation_px=float(np.linalg.norm(gap)))
            corners = [[x,y,z,1] for x in (-.0135,.0135) for y in (-.015,.015) for z in (-.010,.010)]
            clip = (np.array(corners) @ np.array(readback["specimen"])
                    @ np.array(view.ComputeViewMatrix()) @ np.array(view.ComputeProjectionMatrix()))
            uv = (clip[:,:2]/clip[:,3,None]*[.5,-.5]+.5)*SIZE
            lo = np.maximum(np.floor(uv.min(axis=0)).astype(int),0)
            hi = np.minimum(np.ceil(uv.max(axis=0)).astype(int),SIZE)
            pr = probe[lo[1]:hi[1],lo[0]:hi[0]].astype(np.int16)
            original = beauty[lo[1]:hi[1],lo[0]:hi[0]].astype(np.int16)
            hit = ((pr[:,:,0]>110)&(pr[:,:,2]>110)&(pr[:,:,0]-pr[:,:,1]>42)
                   &(pr[:,:,2]-pr[:,:,1]>42)&(pr[:,:,2]-original[:,:,2]>36))
            fraction = float(hit.mean())
            if fraction < .22:
                raise ValueError(f"Too little of the specimen is visible ({fraction:.1%})")
            gpu_cmd = shutil.which("nvidia-smi")
            gpu = subprocess.check_output([gpu_cmd,"--id=0","--query-gpu=name,driver_version,memory.total",
                                           "--format=csv,noheader"],text=True).strip() if gpu_cmd else None
            before = json.loads((REVIEW/"media.json").read_bytes())["photo"]
            meta = dict(schema="loadwise-pivot-photograph/1",mode="RECORDED REPLAY",source=trial["source"],
                        run_id=trial["run_id"],seq=frame["seq"],time_s=frame["time_s"],file=photo.name,
                        sha256=digest(photo),width=SIZE[0],height=SIZE[1],frame=witness,native_files_sha256=trial["hashes"],
                        mechanism_sha256=digest(mechanism),code_sha256_lf=source_hashes,
                        optical_assets_sha256={p:digest(ROOT/p) for p in ASSETS},before=before,
                        renderer="Isaac Sim 6.2 PathTracing",gpu=gpu,timeline="paused",
                        photo=dict(file=photo.name,sha256=digest(photo),width=SIZE[0],height=SIZE[1],
                                   seq=frame["seq"],time_s=frame["time_s"],render_wall_s=round(seconds,3),
                                   samples_setting=384,native_rgb_shape=list(beauty.shape)),
                        specimen_visibility=dict(pixels=int(hit.sum()),projected_box_px=[lo.tolist(),hi.tolist()],
                                                 fraction_of_projected_box=fraction),
                        poses_xyzw_in_source=frame["poses"],pose_links=frame["links"],
                        optical_world_matrices=readback,maximum_matrix_error=max(errors.values()),scene=scene,
                        renderer_settings={k:cfg.get("/rtx/"+k) for k in settings})
            (output/"editorial.json").write_text(json.dumps(meta,indent=2,allow_nan=False)+"\n",encoding="utf8",newline="\n")
            rgb.detach([product])
            product.destroy()
            ctx.close_stage()
    finally:
        app.close()


def verify(folder):
    if not __debug__:
        raise RuntimeError("Enable assertions for verification")
    trial,row,witness = native_frame()
    meta = json.loads((folder/"editorial.json").read_bytes())
    baseline = json.loads((REVIEW/"media.json").read_bytes())["photo"]
    assert meta["run_id"]==trial["run_id"] and meta["schema"]=="loadwise-pivot-photograph/1"
    assert meta["native_files_sha256"]==trial["hashes"] and meta["frame"]==witness
    assert meta["before"]==baseline and digest(REVIEW/baseline["file"])==baseline["sha256"]
    assert meta["mechanism_sha256"]==digest(REVIEW/"mechanism.json.gz") and meta["code_sha256_lf"]==fingerprints()
    assert meta["optical_assets_sha256"]=={p:digest(ROOT/p) for p in ASSETS}
    assert meta["timeline"]=="paused" and meta["poses_xyzw_in_source"]==row["poses"] and meta["pose_links"]==row["links"]
    assert set(meta["optical_world_matrices"])==REQUIRED and meta["maximum_matrix_error"]<1.e-8
    for link,matrix in meta["optical_world_matrices"].items():
        pose=row["poses"][row["links"].index(link)]
        assert max(abs(a-b) for a,b in zip(matrix[3],pose[:3]+[1.]))<1.e-8
        # Rotate each local unit ray by the native quaternion and compare
        # against the photographed USD world axes, independently of Kit.
        xyz=pose[3:6]
        q=pose[6]
        for axis in range(3):
            ray=[float(i==axis) for i in range(3)]
            t=[2*(xyz[(i+1)%3]*ray[(i+2)%3]-xyz[(i+2)%3]*ray[(i+1)%3]) for i in range(3)]
            rotated=[ray[i]+q*t[i]+xyz[(i+1)%3]*t[(i+2)%3]-xyz[(i+2)%3]*t[(i+1)%3] for i in range(3)]
            assert max(abs(matrix[axis][i]-rotated[i]) for i in range(3))<1.e-8
    photo=meta["photo"]
    assert {key:meta[key] for key in ("file","sha256","seq","time_s","width","height")} == {
        key:photo[key] for key in ("file","sha256","seq","time_s","width","height")}
    assert jpeg_dimensions(folder/photo["file"])==SIZE and photo["native_rgb_shape"]==[2160,3840,3]
    assert (photo["seq"],photo["time_s"])==(witness["seq"],witness["simulation_s"])
    assert digest(folder/photo["file"])==photo["sha256"] and meta["specimen_visibility"]["fraction_of_projected_box"]>=.22
    assert meta["scene"]["optical_backdrop"]["bored_position_count"]>100
    assert abs(meta["scene"]["optical_backdrop"]["comparator_support_gap_m"])<1.e-6
    assert meta["scene"]["composition"]["separation_px"]>=22
    return dict(run_id=meta["run_id"],resolution=list(SIZE),native_seq=photo["seq"],visible_specimen_pixels=meta["specimen_visibility"]["pixels"])


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    group=parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--output",type=Path);group.add_argument("--verify",type=Path)
    args=parser.parse_args()
    if args.output:
        record(args.output)
    else:
        print(json.dumps(verify(args.verify),indent=2))
