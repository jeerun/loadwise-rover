"""Optical replay of the F-RT withdrawal. This never starts a physics timeline."""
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

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from isaac_bridge import capture_square_factory as studio
from isaac_bridge.capture_mobile_battery import sha, world
from isaac_bridge.product_motion import rigid

SURFACES = ROOT / "results/web-sweep/rack-carrier/capture/relay_photo.py"
SOURCES = ["isaac_bridge/capture_reach_handoff.py", "isaac_bridge/capture_mobile_battery.py",
           "isaac_bridge/capture_square_factory.py", "isaac_bridge/product_motion.py",
           SURFACES.relative_to(ROOT).as_posix()]


def save(file, data):
    with file.open("x", encoding="utf8", newline="\n") as stream:
        json.dump(data, stream, indent=2, allow_nan=False)
        stream.write("\n")


def load(bundle, source):
    scene = source / "factory.json.gz"
    track = studio.read(source / "track.json.gz")
    model = studio.read(scene)
    assert track["schema"] == model["schema"] == "loadwise-reach-optics/1"
    assert track["scene"] == sha(scene)
    assert model["exporter"] == sha(ROOT / "isaac_bridge/export_reach_handoff.cjs")
    for name, digest in model["inputs"].items():
        base = bundle if name.startswith(("submission/", "results/")) else ROOT
        assert (base / name).resolve().is_relative_to(base) and sha(base / name) == digest, name
    frames = track["frames"]
    assert len(frames) == 780 and frames[0] == model["initial"]
    assert (track["fps"], track["speed"], track["start"]) == (30, 4, 61)
    assert len(set(model["links"])) == 12
    initial = frames[0]
    for i, f in enumerate(frames):
        assert abs(f["clock"] - (track["start"] + i * track["speed"] / track["fps"])) < 1e-7
        assert f["board"] == initial["board"] and f["feeder"]["speed_m_s"] == 0
        assert set(f["poses"]) == set(model["links"])
        assert f["seated"] == (f["owner"] == "PT1") and not (f["cart"]["on_forks"] and f["seated"])
        assert f["poses"]["package"][:3] == f["cart"]["cargo_center_xyz_m"]
        assert f["poses"]["base"][:2] == f["cart"]["vehicle_xy_m"]
        for pose in f["poses"].values():
            assert len(pose) == 7 and all(map(math.isfinite, pose)) and abs(math.hypot(*pose[3:]) - 1) < 1e-6
    return model, track


def render(args, app, model, track):
    import numpy as np
    import carb
    import omni.replicator.core as rep
    import omni.timeline
    import omni.usd
    from PIL import Image
    from pxr import Gf, Sdf, Usd, UsdGeom, UsdLux, UsdShade
    from isaac_bridge.finish import LOOKS

    context = omni.usd.get_context()
    context.new_stage()
    stage = context.get_stage()
    timeline = omni.timeline.get_timeline_interface()
    timeline.pause()
    timeline.commit()
    rep.orchestrator.set_capture_on_play(False)
    zero = timeline.get_current_time()
    cfg = carb.settings.get_settings()
    studio.decode(model, np)
    cache = args.out / "surfaces"
    frames = track["frames"]
    links = model["links"]
    # Geometry has already been localized to each moving group by the
    # browser exporter. Static parts stay in the surveyed metre frame.
    info = world(stage, cache, model, {"reach": links},
                 {"poses": {"reach": [frames[0]["poses"][name] for name in links]}})
    ops = {}
    for name in links:
        node = UsdGeom.Xform.Get(stage, "/World/Units/reach/" + name)
        xform, = node.GetOrderedXformOps()
        ops[name] = xform
    normals = runpy.run_path(str(SURFACES))["load_scout_normals"](stage, cache, model, np)
    grain, coats = studio.workshop_materials(stage, cache, model, np)
    studio.lighting(stage, studio.read(ROOT / "sim/factory_square.json"))
    finish = []
    for i, mat in enumerate(model["materials"]):
        if mat["name"].endswith("sealed workbay") or mat["name"] in (
                "SHIPPING F DISPATCH FLOOR", "Sealed facility floor", "Court / asphalt"):
            shader = UsdShade.Shader.Get(stage, f"{LOOKS}/M{i:03d}/Surface")
            finish.append((shader.CreateInput("clearcoat", Sdf.ValueTypeNames.Float),
                           shader.CreateInput("clearcoatRoughness", Sdf.ValueTypeNames.Float)))
    dome = UsdLux.DomeLight.Get(stage, "/World/Overhead")
    sun = UsdLux.DistantLight.Get(stage, "/World/ClerestorySun")
    fixtures = []
    for prefix in ("/World/WorkLights", "/World/EyeLevelLamps"):
        for child in stage.GetPrimAtPath(prefix).GetChildren():
            lamp = UsdLux.RectLight(child)
            if lamp:
                fixtures.append((lamp, float(lamp.GetIntensityAttr().Get())))
    camera = UsdGeom.Camera.Define(stage, "/World/BalanceCamera")
    cam_op = camera.AddTransformOp()
    camera.CreateHorizontalApertureAttr(36.)
    camera.CreateClippingRangeAttr((.025, 370.))
    camera.CreateFStopAttr(0.)
    image_source = product = resolution = None
    settings = {}
    previous_panels = None
    base = dict(scope="RTX optics of web kinematics. No physics steps. PT1 waits throughout.",
                frames=len(frames), track=sha(args.source / "track.json.gz"),
                scene=track["scene"], exporter=model["exporter"], inputs=model["inputs"],
                scripts={s: sha(ROOT / s) for s in SOURCES}, equipment=links,
                kit=os.environ.get("LW_KIT", "unspecified"),
                gpu=subprocess.check_output(["nvidia-smi", "--id=0", "--query-gpu=name,driver_version",
                                             "--format=csv,noheader"], text=True).strip(),
                triangles=info["triangles"], instances=info["instances"], textures=info["texture_sha256"],
                normals=normals, grain=grain, coats=coats, timeline=zero)
    save(args.out / "manifest.json", base)
    print("REACH built", info["instances"], "meshes", info["triangles"], "triangles", flush=True)

    def look(eye, target):
        up = Gf.Vec3d(0., 0., 1.)
        return Gf.Matrix4d().SetLookAt(Gf.Vec3d(*eye), Gf.Vec3d(*target), up).GetInverse()

    def configure(plan):
        nonlocal image_source, product, resolution, previous_panels
        size = tuple(plan["size"])
        assert max(size) <= 5120 and min(size) >= 320 and math.prod(size) <= 17000000
        pt = plan["renderer"] == "PathTracing"
        assert pt or plan["renderer"] == "RealTimePathTracing"
        samples = plan["samples"]
        assert 1 <= samples <= 2048 and (not pt or samples % 8 == 0)
        settings.update({"rendermode": plan["renderer"], "post/tonemap/op": 4,
                         "post/tonemap/enabled": True, "post/tonemap/filmIso": float(plan["iso"]),
                         "post/tonemap/whitepoint": 6200., "post/aa/op": 0 if pt else 3,
                         "post/motionblur/enabled": False, "post/dof/enabled": False,
                         "pathtracing/totalSpp": samples if pt else 64, "pathtracing/spp": 8,
                         "pathtracing/maxBounces": 7, "pathtracing/optixDenoiser/enabled": True})
        for k, v in settings.items():
            cfg.set("/rtx/" + k, v)
        for coat, roughness in finish:
            coat.Set(.66)
            roughness.Set(.215)
        dome.GetIntensityAttr().Set(float(plan["dome"]))
        dome.GetColorAttr().Set(Gf.Vec3f(.51, .68, 1.))
        sun.GetIntensityAttr().Set(float(plan["sun"]))
        sun.GetAngleAttr().Set(4.)
        sun.GetOrderedXformOps()[0].Set(look(plan["sun_eye"], [40.8, 12.45, 0.]))
        for lamp, value in fixtures:
            lamp.GetIntensityAttr().Set(value * plan["lights"])
        # Replace a moved bank as a unit. This also invalidates any cached
        # light transforms when switching back and forth between sets.
        if previous_panels != plan["soft"]:
            stage.RemovePrim("/World/StudioLights")
            for i, (eye, target, w, h, light, colour) in enumerate(plan["soft"]):
                lamp = UsdLux.RectLight.Define(stage, f"/World/StudioLights/{plan['id']}_{i}")
                lamp.GetPrim().CreateAttribute("visibleInPrimaryRay", Sdf.ValueTypeNames.Bool).Set(False)
                lamp.AddTransformOp().Set(look(eye, target))
                lamp.GetWidthAttr().Set(float(w))
                lamp.GetHeightAttr().Set(float(h))
                lamp.GetColorAttr().Set(Gf.Vec3f(*colour))
                lamp.GetIntensityAttr().Set(float(light))
                assert lamp.GetIntensityAttr().Get() == float(light)
            previous_panels = plan["soft"]
        camera.GetVerticalApertureAttr().Set(36 * size[1] / size[0])
        if size != resolution:
            if product is not None:
                image_source.detach([product])
                product.destroy()
                for _ in range(4):
                    app.update()
            product = rep.create.render_product(str(camera.GetPath()), size)
            image_source = rep.AnnotatorRegistry.get_annotator("rgb")
            image_source.attach([product])
            resolution = size
        return samples // 8 if pt else samples

    def expose(plan):
        ident = plan["id"]
        assert re.fullmatch("[a-zA-Z0-9_-]{1,50}", ident)
        folder = args.out / ident
        folder.mkdir()
        steps = configure(plan)
        save(folder / "plan.json", plan)
        print("REACH start", ident, resolution, plan["renderer"], len(plan["shots"]), flush=True)
        rejected = []
        for j, spec in enumerate(plan["shots"]):
            begin = time.monotonic()
            n = spec["frame"]
            assert 0 <= n < len(frames)
            frame = frames[n]
            with Sdf.ChangeBlock():
                for link, q in frame["poses"].items():
                    ops[link].Set(Gf.Matrix4d(*rigid(q).ravel()))
                camera.GetFocalLengthAttr().Set(float(spec["mm"]))
                cam_op.Set(look(spec["eye"], spec["target"]))
            warmup = spec.get("warmup", 200 if j == 0 else 0)
            for _ in range(warmup):
                app.update()
            if j == 0:
                # Sample the requested textures once before exposing. Kit
                # streams mip levels after a new camera becomes visible.
                rep.orchestrator.step(rt_subframes=steps, delta_time=0, wait_for_render=True)
                for _ in range(30):
                    app.update()
            rep.orchestrator.step(rt_subframes=steps, delta_time=0, wait_for_render=True)
            assert not timeline.is_playing() and timeline.get_current_time() == zero
            actual = cfg.get("/rtx/rendermode")
            assert actual == plan["renderer"], (actual, plan["renderer"])
            error = max(float(np.max(np.abs(np.asarray(op.Get()) - rigid(frame["poses"][link]))))
                        for link, op in ops.items())
            error = max(error, float(np.max(np.abs(np.asarray(cam_op.Get()) -
                              np.asarray(look(spec["eye"], spec["target"]))))))
            assert error < 1e-9 and abs(camera.GetFocalLengthAttr().Get() - spec["mm"]) < 1e-5
            px = np.ascontiguousarray(image_source.get_data()[:, :, :3])
            assert px.shape == (resolution[1], resolution[0], 3)
            sample = px[::3, ::3].astype("float32")
            pixels = dict(mean=float(sample.mean()), std=float(sample.std()), maximum=int(sample.max()),
                          saturated=float((sample > 253).all(2).mean()))
            if not (30 < pixels["mean"] < 200 and pixels["maximum"] > 200 and pixels["std"] > 14):
                print("REACH reject", ident, n, pixels, flush=True)
                Image.fromarray(px).save(folder / f"rejected-{n:04d}.jpg", quality=91)
                rejected.append(n)
                continue
            file = folder / f"{n:04d}.jpg"
            assert not file.exists()
            image = Image.fromarray(px)
            image.save(file, quality=97, subsampling=0)
            elapsed = round(time.monotonic() - begin, 3)
            save(file.with_suffix(".json"), dict(frame=n, clock=frame["clock"], phase=frame["phase"],
                owner=frame["owner"], sha256=sha(file), pixels=pixels, pose_error=error,
                camera=np.asarray(cam_op.Get()).tolist(), settings=settings, actual_renderer=actual,
                timeline=zero, seconds=elapsed))
            if j == 0 or (j+1) % 20 == 0 or j+1 == len(plan["shots"]):
                print("REACH image", ident, n, j+1, round(pixels["mean"], 1), elapsed, flush=True)
        return rejected

    def shoot(plans):
        errors = {}
        for plan in plans:
            bad = expose(plan)
            if bad:
                errors[plan["id"]] = bad
            else:
                print("REACH finished", plan["id"], flush=True)
        assert not errors, errors

    try:
        shoot(studio.read(args.plan))
        if args.hold:
            for i in range(1, 40):
                cue = args.out / f"cue-{i:02d}.json"
                print("REACH ready", cue.name, flush=True)
                until = time.monotonic() + 900
                while not cue.exists() and time.monotonic() < until:
                    time.sleep(.4)
                if not cue.exists():
                    break
                plans = studio.read(cue)
                if not plans:
                    break
                shoot(plans)
    finally:
        if product is not None:
            image_source.detach([product])
            product.destroy()


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    for arg in ("bundle", "source", "out", "plan"):
        cli.add_argument(arg, type=lambda s: Path(s).resolve())
    cli.add_argument("--hold", action="store_true", help="Wait briefly for extra camera lists in the new output")
    args = cli.parse_args()
    model, track = load(args.bundle, args.source)
    args.out.mkdir(parents=True)
    from isaacsim import SimulationApp
    app = SimulationApp(dict(headless=True, width=640, height=360, disable_viewport_updates=True,
                              multi_gpu=False, renderer="RealTimePathTracing", fast_shutdown=False))
    try:
        render(args, app, model, track)
        print("REACH completed", flush=True)
    except BaseException:
        traceback.print_exc()
        raise
    finally:
        app.close()


if __name__ == "__main__":
    main()
