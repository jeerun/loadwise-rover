"""Photograph CV2 at recorded Shift F positions. This is a paused optical stage.

The plant measured x, y and yaw, not wheel spin, load mass or articulation.
Attach the complete display model as one rigid shell at the plant origin.
Use export_square_factory_stage.mjs and export_drive_owners.mjs first.
"""
import argparse
import itertools
import json
import math
from pathlib import Path
import subprocess
import sys
import traceback

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from isaac_bridge import capture_square_factory as studio
from isaac_bridge.capture_square_factory import require, sha
from runtime.lwfc import inspect_stop as study
from runtime.lwfc.check_lwfc import read_lines

SITE_PAGE = ROOT / "submission/Factory-Square.html"
SOURCES = ("isaac_bridge/capture_traffic_stop.py", "isaac_bridge/traffic_court.py",
           "isaac_bridge/export_drive_owners.mjs", "isaac_bridge/scout_material_studio.py",
           "isaac_bridge/product_motion.py", "runtime/lwfc/inspect_stop.py", *studio.SOURCES)
ASSETS = ("operator_ui/vendor/barlow-condensed/BarlowCondensed-SemiBold.ttf",
          "results/endurance-review/mixed-floor/orbit/scene.json.gz",
          "results/endurance-review/factory-square/isaac/camera.json",
          "assets/factory-optics/concrete_floor_02_diff_1k.jpg",
          "assets/factory-optics/concrete_floor_02_nor_gl_1k.jpg")
TARGET = (37.06, 10.85, .35)
# Eye and aim are in the square survey's metre frame, Z up.
LENSES = [
    ((39.22, 12.95, .64), 42.),
    ((39.33, 12.48, .47), 40.),
    ((39.08, 12.26, .54), 36.),
    ((39.22, 12.95, .46), 43.),
]


def observations():
    """Verify the register, latest command and speed before accepting any pose."""
    trace = {t: (v, seq) for t, v, seq in study.trace()[-1]}
    poses = []
    for line, row in enumerate(read_lines(study.ROOT / study.RUN / "plant.ndjson.gz"), 1):
        if row["kind"] != "veh" or row["id"] != "CV2" or row["t"] not in trace:
            continue
        speed, seq = trace[row["t"]]
        require(row["load"] == "case" and row["v"] == speed, "Wrong CV2 observation")
        pose = [row["x"], row["y"], row["yaw"]]
        require(all(map(math.isfinite, pose)), "Invalid pose")
        poses.append(dict(t=row["t"], seq=seq, pose=pose, line=line))
    require([p["t"] for p in poses] == list(trace), "Missing or reordered pose")
    return poses


def isolate(scene, owners):
    """Move the entire carrier out of the static hall batch before merging by material."""
    model = studio.read(scene)
    site, _ = studio.registration(model)
    join = studio.read(owners)
    require(join["matched_positions_normals_triangles_materials_and_world_transforms"]
            and join["source_page_sha256"] == sha(SITE_PAGE) == model["source_page_sha256"]
            and join["stage_sha256"] == sha(scene) and join["poses"] == model["shipping_poses"],
            "The optical scene differs from the owner index")
    groups = join["remove"]
    indices = list(itertools.chain.from_iterable(groups.values()))
    require(set(groups) == set(join["poses"]) and len(groups) == 9
            and len(indices) == len(set(indices)) == 201
            and len(model["instances"]) == join["total_instances"] == 9663, "Incomplete carrier instance list")
    anchor = model["equipment"]["carrier_f"]["anchor"]
    require(anchor == join["poses"]["base"][:3], "Optical anchor differs from the base")
    for i in indices:
        row = model["instances"][i]
        require(row[0] == "hall", "Unexpected carrier group")
        row[0] = "CV2/shell"
        for axis in range(3):
            row[3][12 + axis] -= anchor[axis]
    return model, site, join


def light_court(stage):
    from pxr import Gf, Sdf, UsdLux
    # Shapes illuminate the model without altering the survey or obscuring the lane.
    for name, eye, w, h, power, tint in (
        ("CourtKey", (38.52, 9.46, 1.93), 1.95, .75, 9400., (1., .88, .70)),
        ("CourtRim", (35.55, 11.97, 1.68), .40, 1.65, 9600., (.68, .83, 1.)),
        ("CourtBounce", (38.36, 12.44, 1.65), 1.65, .55, 6750., (.82, .91, 1.)),
        ("CourtLip", (38.73, 10.37, .69), .175, .82, 6680., (.78, .91, 1.)),
        ("CourtStrip", (36.53, 10.36, 3.82), 2.44, .72, 6100., (.94, .97, 1.)),
        ("OutboundFill", (34.56, 6.95, 3.1), 3.66, 1.63, 6500., (1., .82, .62)),
    ):
        light = UsdLux.RectLight.Define(stage, "/World/WorkLights/" + name)
        light.CreateWidthAttr(w)
        light.CreateHeightAttr(h)
        light.CreateIntensityAttr(power)
        light.CreateColorAttr(tint)
        light.GetPrim().CreateAttribute("visibleInPrimaryRay", Sdf.ValueTypeNames.Bool).Set(False)
        light.AddTransformOp().Set(Gf.Matrix4d().SetLookAt(
            Gf.Vec3d(*eye), Gf.Vec3d(*TARGET), Gf.Vec3d(0, 0, 1)).GetInverse())


def produce(args):
    import numpy as np
    from isaacsim import SimulationApp
    poses = observations()
    model, site, owners = isolate(args.scene, args.owners)
    studio.decode(model, np)
    out = args.out
    out.mkdir(parents=True, exist_ok=True)
    size = (1440, 810) if args.proof else (2560, 1440)
    settings = studio.read(studio.ARCHIVE / "camera.json")["settings"]
    settings["pathtracing/totalSpp"] = 48 if args.proof else 256
    app = SimulationApp(dict(headless=True, width=640, height=360, disable_viewport_updates=True,
                             multi_gpu=False, renderer="PathTracing", fast_shutdown=False))
    try:
        import carb
        import omni.replicator.core as rep
        import omni.timeline
        import omni.usd
        from PIL import Image
        from pxr import Gf, Usd, UsdGeom
        from isaac_bridge.capture_mobile_battery import world
        from isaac_bridge.product_motion import rigid
        from isaac_bridge.traffic_court import glaze, dress
        ctx = omni.usd.get_context()
        ctx.new_stage()
        stage = ctx.get_stage()
        cache = out.resolve() / "textures"
        initial = {"poses": {"CV2": [[0., 0., 0., 0., 0., 0., 1.]]}}
        window = glaze(model)
        info = world(stage, cache, model, {"CV2": ["shell"]}, initial)
        studio.survey_finishes(stage, cache, model, np)
        studio.workshop_materials(stage, cache, model, np)
        dress(stage, cache, window)
        for group in studio.lighting(stage, site):
            group.MakeVisible()
        light_court(stage)
        clock = omni.timeline.get_timeline_interface()
        clock.pause()
        clock.commit()
        rep.orchestrator.set_capture_on_play(False)
        cfg = carb.settings.get_settings()
        for key, value in settings.items():
            cfg.set("/rtx/" + key, value)
        carrier = UsdGeom.Xform.Get(stage, "/World/Units/CV2/shell")
        move, = carrier.GetOrderedXformOps()
        tc = Usd.TimeCode.Default()
        box = UsdGeom.BBoxCache(tc, [UsdGeom.Tokens.default_]).ComputeWorldBound(carrier.GetPrim()).ComputeAlignedRange()
        local = np.array([box.GetMin(), box.GetMax()])
        source = model["equipment"]["carrier_f"]
        require(np.abs(local + np.asarray(source["anchor"]) - np.asarray(source["bounds"])).max() < .00001,
                "The local carrier bounds differ from the optical model")
        corners = np.array([[*p, 1.] for p in itertools.product(*zip(*local))])
        cam = UsdGeom.Camera.Define(stage, "/World/StopCamera")
        op = cam.AddTransformOp()
        cam.CreateHorizontalApertureAttr(36.)
        cam.CreateVerticalApertureAttr(20.25)
        cam.CreateClippingRangeAttr((.045, 350.))
        product = rep.create.render_product(str(cam.GetPath()), size)
        rgb = rep.AnnotatorRegistry.get_annotator("rgb")
        rgb.attach([product])
        shots = []
        rejected = []
        for lens in (range(len(LENSES)) if args.proof else [args.lens]):
            eye, focal = LENSES[lens]
            op.Set(Gf.Matrix4d().SetLookAt(Gf.Vec3d(*eye), Gf.Vec3d(*TARGET), Gf.Vec3d(0, 0, 1)).GetInverse())
            cam.CreateFocalLengthAttr(focal)
            frustum = cam.GetCamera(tc).frustum
            projector = np.asarray(frustum.ComputeViewMatrix()) @ np.asarray(frustum.ComputeProjectionMatrix())
            rendered = {}
            for p in poses:
                if args.proof and p["t"] != 25400:
                    continue
                x, y, yaw = p["pose"]
                matrix = rigid([x, y, 0., 0., 0., math.sin(yaw/2), math.cos(yaw/2)])
                move.Set(Gf.Matrix4d(*matrix.ravel()))
                observed = np.asarray(carrier.ComputeLocalToWorldTransform(tc))
                require(np.abs(observed - matrix).max() < 1e-9, "Wrong USD pose")
                clip = corners @ observed @ projector
                uv = .5 + clip[:, :2] / clip[:, 3, None] * [.5, -.5]
                require(clip[:, 3].min() > 0 and uv.min() > .005 and uv.max() < .995,
                        f"Carrier cropped at {p['t']} for lens {lens}: {uv.min(0)}, {uv.max(0)}")
                key = tuple(p["pose"])
                if key not in rendered:
                    for _ in range(8):
                        app.update()
                    rep.orchestrator.step(rt_subframes=settings["pathtracing/totalSpp"] // 8,
                                          delta_time=0, wait_for_render=True)
                    pixels = np.ascontiguousarray(rgb.get_data()[:, :, :3])
                    sample = pixels[::4, ::4].astype(float)
                    print("Frame", lens, p["t"], pixels.shape, sample.mean(), sample.std(), sample.max(),
                          "playing", clock.is_playing(), flush=True)
                    if args.proof:
                        Image.fromarray(pixels).save(out / f"test-{lens}.jpg", quality=90)
                    require(pixels.shape == (size[1], size[0], 3) and not clock.is_playing(), "Invalid shutter")
                    if not (30 < sample.mean() < 200 and sample.max() > 200 and sample.std() > 17):
                        require(args.proof, "Invalid exposure")
                        rejected.append(lens)
                        continue
                    f = out / f"cv2-{lens}-{p['t']}.png"
                    Image.fromarray(pixels).save(f, compress_level=2)
                    require(f.stat().st_size > 200_000, "Empty photograph")
                    rendered[key] = dict(file=f.name, sha256=sha(f), mean=round(float(sample.mean()), 3))
                    print("Wrote", f.name, round(float(sample.mean()), 2), flush=True)
                shots.append(dict(**p, **rendered[key], usd=observed.tolist(),
                                  bounds_uv=[uv.min(0).tolist(), uv.max(0).tolist()], lens=lens))
        require(not rejected, f"Invalid exposure for lenses {rejected}")
        result = dict(run=study.RUN, optical_physics_steps=0, settings=settings, dimensions=size,
                      scene_sha256=sha(args.scene), owners_sha256=sha(args.owners),
                      application_sha256=sha(SITE_PAGE), geometry_sha256=owners["geometry_sha256"],
                      instances=info["instances"], triangles=info["triangles"], local_bounds=local.tolist(),
                      target=TARGET, lenses=LENSES, proof=args.proof, observations=shots,
                      code={s: sha(ROOT/s, True) for s in SOURCES},
                      finishes={**info["texture_sha256"], **{s: sha(ROOT/s) for s in ASSETS}},
                      donor=model["equipment"]["carrier_f"]["source"],
                      gpu=subprocess.check_output(["nvidia-smi", "--id=0", "--query-gpu=name,driver_version",
                                                   "--format=csv,noheader"], text=True).strip())
        (out/"capture.json").write_text(json.dumps(result, indent=2, allow_nan=False)+"\n", encoding="utf8", newline="\n")
        rgb.detach([product])
        product.destroy()
    except BaseException:
        traceback.print_exc()
        raise
    finally:
        app.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scene", type=Path, required=True)
    parser.add_argument("--owners", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--proof", action="store_true")
    parser.add_argument("--lens", type=int, choices=range(len(LENSES)), default=1)
    produce(parser.parse_args())
