"""Capture both outcomes of the mobile transfer with one fixed lens and common sampled time."""
import argparse
import csv
import hashlib
import json
from itertools import groupby
from pathlib import Path
import subprocess

from isaac_bridge import capture_twin_forklift as studio
from isaac_bridge.check_endurance_media import jpeg_dimensions
from isaac_bridge.mixed_floor_studio import forklift, read, set_poses, sha

RAW = studio.ROOT / "results/endurance-v2/twin-mobile-pick"
OUT = studio.ROOT / "results/endurance-review/twin-mobile-pick"
CASES = ("native", "native-offset")
LENS = dict(eye_m=[4.19, -2.90, 1.40], aim_m=[.44, -.08, .36],
            focal_mm=33., aperture_mm=[36., 20.25])
SIZE = (3840, 2160)
WEB = (1440, 810)
SETTINGS = {"rendermode":"PathTracing", "post/tonemap/op":4, "post/tonemap/filmIso":200.,
            "post/tonemap/whitepoint":6300., "post/aa/op":0, "post/dof/enabled":False,
            "post/motionblur/enabled":False, "pathtracing/totalSpp":160, "pathtracing/spp":8,
            "pathtracing/maxBounces":7, "pathtracing/optixDenoiser/enabled":True}


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def digest(value):
    return hashlib.sha256(json.dumps(value, separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def stage_sources():
    sources, assets = studio.authorship()
    source = "isaac_bridge/capture_twin_mobile_pick.py"
    return dict(code_sha256_lf={**sources, source:sha(studio.ROOT/source, True)}, asset_sha256=assets)


def inputs():
    report = read(RAW / "report.json")
    traces, trials = {}, {}
    for case in CASES:
        folder = RAW / case
        trial = read(folder / "trial.json")
        with (folder / "trace.csv").open(encoding="utf-8", newline="") as stream:
            traces[case] = list(csv.DictReader(stream))
        require(trial["mode"] == "QNX" and trial["run_id"] == report["cases"][case]["run_id"]
                and sha(folder/"trace.csv") == trial["files"]["trace.csv"], "Native trace identification")
        trials[case] = trial

    def carrying(row, bay):
        return (row[bay+"_phase"] == "CARRY" and float(row[bay+"_forward_mps"]) < -.07
                and float(row[bay+"_bottom_m"]) > .10 and row[bay+"_left"] == row[bay+"_right"] == "1")

    candidates = []
    for normal, offset in zip(traces["native"], traces["native-offset"], strict=True):
        require((normal["seq"], normal["time_s"]) == (offset["seq"], offset["time_s"]), "Unmatched clocks")
        if (carrying(normal, "a") and carrying(normal, "b") and carrying(offset, "a")
                and offset["b_phase"] == "OFFSET_HOLD" and abs(float(offset["b_bottom_m"])) < .005):
            candidates.append(int(normal["seq"]))
    require(bool(candidates), "No common loaded reversing interval")
    blocks = [[v for _, v in items] for _, items in groupby(enumerate(candidates), key=lambda iv:iv[1]-iv[0])]
    longest = max(blocks, key=len)
    seq = longest[(len(longest)-1)//2]
    views = {}
    for case in CASES:
        folder = RAW / case
        trial = trials[case]
        sources = {name:sha(folder/name) for name in ("world.sdf", "poses.json.gz", "trace.csv", "native.json", "wire.json.gz")}
        require(all(value == trial["files"][name] for name, value in sources.items()), "Changed native source")
        sources.update({"trial.json":sha(folder/"trial.json"), "../report.json":sha(RAW/"report.json")})
        journal = read(folder/"poses.json.gz")
        frame, row = journal["frames"][seq-1], traces[case][seq-1]
        wire = read(folder/"wire.json.gz")[seq-1]
        require(journal["run_id"] == trial["run_id"] and frame["seq"] == wire["seq"] == int(row["seq"]) == seq
                and frame["time_s"] == float(row["time_s"]) and wire["command"].split()[2:4] == [trial["run_id"], str(seq)],
                "Wrong paired shutter sample")
        views[case] = (journal["link_order"], frame, {
            "schema":"loadwise-twin-mobile-shutter/1", "case":case, "run_id":trial["run_id"], "seq":seq,
            "time_s":frame["time_s"], "common_reverse_seq_interval":[longest[0], longest[-1]],
            "command":wire["command"], "source_files":sources, "pose_sha256":digest(frame["poses"]),
            "phases":{k:row[k+"_phase"] for k in ("a","b")},
            "pallet_clearances_m":{k:float(row[k+"_bottom_m"]) for k in ("a","b")},
        })
    return views


def rig_paths(stage, cache, order):
    paths = {}
    for bay in ("a", "b"):
        names = {"rover":"forklift_"+bay, "pallet":"pallet_"+bay}
        groups = {kind:{key:f"/World/Actors/{name}/{key}" for key in order[name]} for kind,name in names.items()}
        forklift(stage, cache, groups)
        paths[bay] = groups
    return paths


def rig_frame(stage, paths, frame, projection, np):
    from pxr import Usd, UsdGeom

    actors, worst = {}, 0.
    for bay, groups in paths.items():
        names = {"rover":"forklift_"+bay, "pallet":"pallet_"+bay}
        positions = {key:frame["poses"][name] for key,name in names.items()}
        summary, error = set_poses(stage, groups, {"poses":positions})
        worst = max(worst, error)
        bounds = UsdGeom.BBoxCache(Usd.TimeCode.Default(), ["default","render"])
        for item in summary.values():
            model = item["model"]
            corners = []
            for path in groups[model].values():
                extent = bounds.ComputeWorldBound(stage.GetPrimAtPath(path)).ComputeAlignedRange()
                if not extent.IsEmpty():
                    corners.extend([*extent.GetCorner(i), 1.] for i in range(8))
            projected = np.asarray(corners) @ projection
            require(np.all(projected[:,3] > 0), "Actor behind shutter")
            uv = .5 + projected[:,:2]/projected[:,3,None]*[.5,-.5]
            require(uv.min() > .015 and uv.max() < .985, f"Clipped {names[model]}: {uv.min(axis=0)}, {uv.max(axis=0)}")
            actors[names[model]] = dict(base_link=item["base_link"], base_xyz_m=item["base_xyz_m"],
                link_count=item["link_count"], image_bounds_uv=[uv.min(axis=0).tolist(), uv.max(axis=0).tolist()])
    return actors, worst


def capture(output, cache):
    from isaacsim import SimulationApp
    selections = inputs()
    app = SimulationApp(dict(headless=True, width=640, height=360, disable_viewport_updates=True,
                             multi_gpu=False, renderer="PathTracing", fast_shutdown=False))
    try:
        import carb, numpy as np
        import omni.timeline, omni.usd, omni.replicator.core as rep
        from pxr import Gf, Usd, UsdGeom
        from PIL import Image
        cache.mkdir(parents=True, exist_ok=True)
        ctx = omni.usd.get_context()
        ctx.new_stage()
        stage = ctx.get_stage()
        stage.SetDefaultPrim(UsdGeom.Xform.Define(stage, "/World").GetPrim())
        UsdGeom.SetStageMetersPerUnit(stage, 1.)
        UsdGeom.SetStageUpAxis(stage, UsdGeom.Tokens.z)
        studio.warehouse(stage, cache)
        order = selections["native"][0]
        require(order == selections["native-offset"][0], "Different rig inventories")
        paths = rig_paths(stage, cache, order)
        cam = UsdGeom.Camera.Define(stage, "/World/TransferCamera")
        matrix = Gf.Matrix4d().SetLookAt(Gf.Vec3d(*LENS["eye_m"]), Gf.Vec3d(*LENS["aim_m"]), Gf.Vec3d(0,0,1)).GetInverse()
        cam.AddTransformOp().Set(matrix)
        cam.CreateHorizontalApertureAttr(LENS["aperture_mm"][0])
        cam.CreateVerticalApertureAttr(LENS["aperture_mm"][1])
        cam.CreateFocalLengthAttr(LENS["focal_mm"])
        cam.CreateClippingRangeAttr((.04, 120.))
        frustum = cam.GetCamera(Usd.TimeCode.Default()).frustum
        projection = np.asarray(frustum.ComputeViewMatrix()) @ np.asarray(frustum.ComputeProjectionMatrix())
        timeline = omni.timeline.get_timeline_interface()
        timeline.pause()
        timeline.commit()
        rep.orchestrator.set_capture_on_play(False)
        cfg = carb.settings.get_settings()
        for key, val in SETTINGS.items():
            cfg.set("/rtx/"+key, val)
        product = rep.create.render_product(str(cam.GetPath()), SIZE)
        annotator = rep.AnnotatorRegistry.get_annotator("rgb")
        annotator.attach([product])
        gpu = subprocess.check_output(["nvidia-smi","--id=0","--query-gpu=name,driver_version",
                                       "--format=csv,noheader"],text=True).strip()
        source = stage_sources()
        for case, (_, frame, provenance) in selections.items():
            folder = output/case
            folder.mkdir(exist_ok=True, parents=True)
            require(not (folder/"camera.json").exists(), "Choose an unused shutter directory")
            actors, error = rig_frame(stage, paths, frame, projection, np)
            for _ in range(15):
                app.update()
            rep.orchestrator.step(rt_subframes=SETTINGS["pathtracing/totalSpp"], delta_time=0, pause_timeline=True)
            rgb = np.ascontiguousarray(annotator.get_data()[:,:,:3])
            check = rgb[::8,::8].astype(float)
            require(rgb.shape == (SIZE[1], SIZE[0], 3) and 30 < check.mean() < 200
                    and check.std() > 24 and not timeline.is_playing(), "Unusable shutter")
            full, web = folder/"transfer.jpg", folder/"review.jpg"
            Image.fromarray(rgb).save(full, quality=94, subsampling=0)
            with Image.open(full) as image:
                image.resize(WEB,Image.Resampling.LANCZOS).save(web, quality=88, optimize=True, progressive=True)
            doc = dict(**provenance, **source, actors=actors, maximum_transform_error=error, lens=LENS,
                gpu=gpu, renderer="Isaac Sim 6.2 RTX PathTracing", settings=SETTINGS,
                scope="Recorded Gazebo link transforms and native commands. Scenery and lighting are visual.",
                view=dict(file=full.name,sha256=sha(full),width=SIZE[0],height=SIZE[1],
                          rgb_mean=check.mean(axis=(0,1)).tolist(),rgb_std=float(check.std())),
                web_view=dict(file=web.name,sha256=sha(web),width=WEB[0],height=WEB[1],source_sha256=sha(full)))
            (folder/"camera.json").write_bytes((json.dumps(doc, indent=2, allow_nan=False)+"\n").encode())
            print("SHUTTER", case, provenance["run_id"], provenance["seq"], sha(full), flush=True)
        annotator.detach([product])
        product.destroy()
    finally:
        app.close()


def verify(folder):
    sources = stage_sources()
    for case, (order,frame,reference) in inputs().items():
        files = folder/case
        doc = read(files/"camera.json")
        require(all(doc.get(k) == v for k,v in {**reference, **sources, "lens":LENS,"settings":SETTINGS}.items()),
                "Image registration or selected shared frame differs")
        require(0 <= doc["maximum_transform_error"] < 1e-7 and set(doc["actors"]) == set(order), "Actor group registration")
        for name,obj in doc["actors"].items():
            lo,hi = obj["image_bounds_uv"]
            require(obj["link_count"] == len(order[name]) and obj["base_xyz_m"] ==
                    frame["poses"][name][order[name].index(obj["base_link"])][:3] and
                    all(.015 < a < b < .985 for a,b in zip(lo,hi,strict=True)), "Actor pose or framing")
        for key, name, expected in (("view","transfer.jpg",SIZE), ("web_view","review.jpg",WEB)):
            info = doc[key]
            require(info["file"] == name and info["sha256"] == sha(files/name) and jpeg_dimensions(files/name)
                    == expected == (info["width"], info["height"]), "Invalid shutter bytes or dimensions")
        require(doc["web_view"]["source_sha256"] == doc["view"]["sha256"] and
                doc["view"]["rgb_std"] > 24 and 30 < sum(doc["view"]["rgb_mean"])/3 < 200, "Invalid master or exposure")
        print(case,reference["run_id"],reference["seq"],reference["time_s"],"4K shared lens and registered actors")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument("--cache", type=Path, default=studio.ROOT/"build/twin-mobile-optics")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    if args.check:
        verify(args.out)
    else:
        capture(args.out, args.cache.resolve())
