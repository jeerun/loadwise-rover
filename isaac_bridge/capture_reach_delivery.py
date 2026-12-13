"""Expose the lead-in and PT1 leg of one browser job in a paused Isaac stage.

Use the same handoff frames for the middle. No new wheel motion, contact,
QNX packets or vehicle interpolation are added by the cameras.
"""
import argparse
import json
import math
import os
from pathlib import Path
import re
import runpy
import subprocess
import sys
import time
import traceback

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE))
from isaac_bridge.capture_reach_handoff import SOURCES, SURFACES, rigid, save, sha, studio, world
from isaac_bridge.reach_delivery import EXPORT, GEOMETRY, NEW, resolve

SCRIPTS = [*SOURCES, "isaac_bridge/reach_delivery.py", "isaac_bridge/capture_reach_delivery.py",
           EXPORT.relative_to(BASE).as_posix()]
SCOPE = ("RTX optics of the browser relay including PT1. The operator hold is sampled at its gate. "
         "No contact simulation or live QNX. PT1 wheel spin is absent in the browser source.")


def render(args, app, data):
    import carb
    import numpy as np
    import omni.replicator.core as rep
    import omni.timeline
    import omni.usd
    from PIL import Image
    from pxr import Gf, Sdf, UsdGeom, UsdLux, UsdShade
    from isaac_bridge.finish import LOOKS

    def aim(eye, target):
        return Gf.Matrix4d().SetLookAt(Gf.Vec3d(*eye), Gf.Vec3d(*target), Gf.Vec3d(0., 0., 1.)).GetInverse()

    model, track, summary, names = data
    frames = track["frames"]
    context = omni.usd.get_context()
    context.new_stage()
    stage, wall = context.get_stage(), omni.timeline.get_timeline_interface()
    wall.pause()
    wall.commit()
    rep.orchestrator.set_capture_on_play(False)
    assert wall.get_current_time() == 0
    studio.decode(model, np)
    surfaces = args.out/"surface"
    starting = [frames[0]["poses"].get(name, [0., 0., 0., 0., 0., 0., 1.]) for name in names]
    info = world(stage, surfaces, model, {"reach": names}, {"poses": {"reach": starting}})
    ops = {}
    for key in names:
        op, = UsdGeom.Xform.Get(stage, "/World/Units/reach/"+key).GetOrderedXformOps()
        ops[key] = op
    normals = runpy.run_path(str(SURFACES))["load_scout_normals"](stage, surfaces, model, np)
    grain, coats = studio.workshop_materials(stage, surfaces, model, np)
    studio.lighting(stage, studio.read(BASE/"sim/factory_square.json"))
    for i, mat in enumerate(model["materials"]):
        name = mat["name"]
        if name.endswith("sealed workbay") or name in ("SHIPPING F DISPATCH FLOOR", "Sealed facility floor", "Court / asphalt"):
            shader = UsdShade.Shader.Get(stage, f"{LOOKS}/M{i:03d}/Surface")
            shader.CreateInput("clearcoat", Sdf.ValueTypeNames.Float).Set(.66)
            shader.CreateInput("clearcoatRoughness", Sdf.ValueTypeNames.Float).Set(.215)
    dome = UsdLux.DomeLight.Get(stage, "/World/Overhead")
    dome.GetColorAttr().Set(Gf.Vec3f(.51, .68, 1.))
    sun = UsdLux.DistantLight.Get(stage, "/World/ClerestorySun")
    sun.GetAngleAttr().Set(4.)
    for prefix in ("/World/WorkLights", "/World/EyeLevelLamps"):
        for child in stage.GetPrimAtPath(prefix).GetChildren():
            panel = UsdLux.RectLight(child)
            if panel:
                power = panel.GetIntensityAttr()
                power.Set(power.Get()*.72)
    camera = UsdGeom.Camera.Define(stage, "/World/RelayCamera")
    pose = camera.AddTransformOp()
    lens = camera.CreateFocalLengthAttr()
    camera.CreateHorizontalApertureAttr(36.)
    camera.CreateVerticalApertureAttr(20.25)
    camera.CreateClippingRangeAttr((.025, 370.))
    camera.CreateFStopAttr(0.)
    gpu = subprocess.check_output(["nvidia-smi", "--id=0", "--query-gpu=name,driver_version",
                                   "--format=csv,noheader"], text=True).strip()
    save(args.out/"manifest.json", dict(schema="loadwise-pt1-optical/1", scope=SCOPE,
         scene=track["scene"], track=sha(args.journey), geometry=sha(GEOMETRY), timing=summary,
         sources={s: sha(BASE/s) for s in SCRIPTS}, gpu=gpu, kit=os.environ["LW_KIT"], links=names,
         instances=info["instances"], triangles=info["triangles"], textures=info["texture_sha256"],
         normals=normals, grain=grain, coats=coats))
    print("WEST studio", gpu, summary, flush=True)
    settings = carb.settings.get_settings()
    plate = reader = resolution = None
    lights = None

    def shoot(plan):
        nonlocal plate, reader, resolution, lights
        key = plan["id"]
        assert re.fullmatch("[A-Za-z0-9_]{1,60}", key)
        folder = args.out/key
        folder.mkdir()
        save(folder/"plan.json", plan)
        size, spp, iso = tuple(plan["size"]), plan["samples"], plan["iso"]
        assert size in ((1152, 648), (1920, 1080), (3840, 2160)) and spp in (16, 32, 64, 96, 512)
        cfg = {"rendermode": "PathTracing", "post/tonemap/op": 4, "post/tonemap/enabled": True,
               "post/tonemap/filmIso": float(iso), "post/tonemap/whitepoint": 6200.,
               "post/aa/op": 0, "post/motionblur/enabled": False, "post/dof/enabled": False,
               "pathtracing/totalSpp": spp, "pathtracing/spp": 8, "pathtracing/maxBounces": 7,
               "pathtracing/optixDenoiser/enabled": True}
        # Replicator's non-temporal AA path unlocks this transient setting before
        # selecting Off. Otherwise Kit can force DLSS back on after a frame.
        settings.set("/rtx-transient/post/aa/limitedOps", False)
        for k, v in cfg.items():
            settings.set("/rtx/"+k, v)
        sun.GetIntensityAttr().Set(float(plan["sun"]))
        dome.GetIntensityAttr().Set(float(plan["dome"]))
        if plan["soft"] != lights:
            stage.RemovePrim("/World/RelayLights")
            for i, (xyz, target, width, height, watts, color) in enumerate(plan["soft"]):
                lamp = UsdLux.RectLight.Define(stage, f"/World/RelayLights/{key}_{i}")
                lamp.GetPrim().CreateAttribute("visibleInPrimaryRay", Sdf.ValueTypeNames.Bool).Set(False)
                lamp.AddTransformOp().Set(aim(xyz, target))
                lamp.CreateWidthAttr(float(width))
                lamp.CreateHeightAttr(float(height))
                lamp.CreateColorAttr(Gf.Vec3f(*color))
                lamp.CreateIntensityAttr(float(watts))
            lights = plan["soft"]
        if resolution != size:
            if plate:
                reader.detach([plate])
                plate.destroy()
                for _ in range(4):
                    app.update()
            plate = rep.create.render_product(str(camera.GetPath()), size)
            reader = rep.AnnotatorRegistry.get_annotator("rgb")
            reader.attach([plate])
            resolution = size
        print("WEST start", key, size, spp, len(plan["shots"]), flush=True)
        failed = []
        for pos, setting in enumerate(plan["shots"]):
            now = time.monotonic()
            n = setting["frame"]
            assert n in NEW and 10 < setting["mm"] < 150
            f = frames[n]
            matrices = {k: rigid(v) for k, v in f["poses"].items()}
            matrices.update({k: np.asarray(v).reshape(4, 4) for k, v in f["anchors"].items()})
            assert matrices.keys() == ops.keys()
            view = aim(setting["eye"], setting["target"])
            with Sdf.ChangeBlock():
                for name, matrix in matrices.items():
                    ops[name].Set(Gf.Matrix4d(*matrix.ravel()))
                pose.Set(view)
                lens.Set(float(setting["mm"]))
            if not pos:
                for _ in range(245):
                    app.update()
                rep.orchestrator.step(rt_subframes=spp//8, delta_time=0., wait_for_render=True)
                for _ in range(30):
                    app.update()
                # On first render-product creation Kit can restore the viewport AA
                # preference. Reapply the complete cut after warm-up, then sample.
                settings.set("/rtx-transient/post/aa/limitedOps", False)
                for k, v in cfg.items():
                    settings.set("/rtx/"+k, v)
                rep.orchestrator.step(rt_subframes=spp//8, delta_time=0., wait_for_render=True)
            rep.orchestrator.step(rt_subframes=spp//8, delta_time=0., wait_for_render=True)
            assert not wall.is_playing() and wall.get_current_time() == 0
            # Bind the receipt to what Kit reports for the active cut.
            active = {k: settings.get("/rtx/"+k) for k in cfg}
            assert cfg == active, (cfg, active)
            actual = np.asarray(pose.Get())
            errors = [float(np.max(np.abs(np.asarray(ops[k].Get())-m))) for k, m in matrices.items()]
            errors.append(float(np.max(np.abs(actual-np.asarray(view)))))
            assert max(errors) < 1.e-9 and abs(lens.Get()-setting["mm"]) < 1.e-5
            rgb = np.ascontiguousarray(reader.get_data()[:, :, :3])
            assert rgb.shape == (size[1], size[0], 3)
            stats = rgb[::3, ::3].astype("float32")
            mean, sd, peak = float(stats.mean()), float(stats.std()), int(stats.max())
            img = Image.fromarray(rgb)
            if not (30 < mean < 200 and sd > 14 and peak > 200):
                print("WEST reject", key, n, mean, sd, peak, flush=True)
                img.save(folder/f"rejected-{n:04d}.jpg", quality=95)
                failed.append(n)
                continue
            file = folder/f"{n:04d}.jpg"
            with file.open("xb") as fp:
                img.save(fp, format="JPEG", quality=97, subsampling=0)
            seconds = round(time.monotonic()-now, 3)
            save(file.with_suffix(".json"), dict(frame=n, clock=f["clock"], phase=f["phase"], owner=f["owner"],
                 sha256=sha(file), settings=active, pose_error=max(errors), camera=actual.tolist(), mm=lens.Get(),
                 timeline=wall.get_current_time(), mean=mean, stdev=sd, maximum=peak, seconds=seconds))
            if not pos or (pos+1) % 20 == 0 or pos+1 == len(plan["shots"]):
                print("WEST image", key, n, pos+1, round(mean, 1), seconds, flush=True)
        print("WEST end", key, failed, flush=True)
        return failed

    try:
        file = args.plan
        for cue in range(40):
            plans = studio.read(file)
            if not plans:
                break
            rejected = {p["id"]: shoot(p) for p in plans}
            if any(rejected.values()):
                print("WEST failed", rejected, flush=True)
                if not args.hold:
                    raise ValueError("Unusable exposure")
            if not args.hold:
                break
            file = args.out/f"cue-{cue+1:02d}.json"
            print("WEST ready", file.name, flush=True)
            end = time.monotonic()+900
            while not file.exists() and time.monotonic() < end:
                time.sleep(.4)
            if not file.exists():
                break
    finally:
        if plate:
            reader.detach([plate])
            plate.destroy()


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for argument in ("bundle", "take", "journey", "out", "plan"):
        cli.add_argument(argument, type=lambda s: Path(s).resolve())
    cli.add_argument("--hold", action="store_true")
    args = cli.parse_args()
    data = resolve(args.bundle, args.take, args.journey)
    args.out.mkdir()
    from isaacsim import SimulationApp
    app = SimulationApp(dict(headless=True, width=640, height=360, anti_aliasing=0, disable_viewport_updates=True,
                              multi_gpu=False, renderer="RealTimePathTracing", fast_shutdown=False))
    try:
        render(args, app, data)
        print("WEST closed", flush=True)
    except BaseException:
        traceback.print_exc()
        raise
    finally:
        app.close()
