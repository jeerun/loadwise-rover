"""Path trace the archived braking poses and a level, side-on tread crop.

No physics timeline, replacement dynamics or wheel-spin reconstruction.
The studio isolates the wheel for measurement. Its world transform is kept.
"""
import argparse
from copy import deepcopy
import gzip
import json
import math
import os
from pathlib import Path
import re
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from isaac_bridge import reach_tire as tire
from isaac_bridge.capture_reach_handoff import rigid, save, sha, studio, world

SOURCES = ["reach_tire.py", "capture_reach_tire.py", "capture_reach_handoff.py", "capture_mobile_battery.py",
           "product_motion.py", "capture_square_factory.py", "finish.py", "factory_studio_finishes.py",
           "scout_material_studio.py"]


def expose(args, app, visual, sweep, view_name, shots):
    import carb
    from PIL import Image
    import numpy as np
    import omni.replicator.core as rep
    import omni.timeline
    import omni.usd
    from pxr import Gf, Sdf, Usd, UsdGeom, UsdLux
    from isaac_bridge.finish import bind, block, material

    context = omni.usd.get_context()
    context.new_stage()
    stage = context.get_stage()
    wall = omni.timeline.get_timeline_interface()
    wall.pause()
    wall.commit()
    rep.orchestrator.set_capture_on_play(False)
    t0 = wall.get_current_time()
    cfg = carb.settings.get_settings()

    def aim(eye, target):
        return Gf.Matrix4d().SetLookAt(Gf.Vec3d(*eye), Gf.Vec3d(*target), Gf.Vec3d(0., 0., 1.)).GetInverse()

    # A second wheel on the same line of sight can hide the air gap if the
    # renderer retains a previous visibility mask. Omit its geometry entirely.
    detail = view_name == "tire"
    if detail:
        visual["instances"] = [part for part in visual["instances"] if part[0] == "truck/"+tire.HUB]
        assert len(visual["instances"]) == 12
    studio.decode(visual, np)
    first = sweep["jobs"][tire.KEYS[0]]["frames"][0]
    sample = {"poses": {"truck": [first["links"][k] for k in tire.NAMES]}}
    info = world(stage, args.out/("swatches-"+view_name), visual, {"truck": tire.NAMES}, sample)
    prims = {k: UsdGeom.Xform.Get(stage, "/World/Units/truck/"+k) for k in tire.NAMES}
    ops = {k: p.GetOrderedXformOps()[0] for k, p in prims.items()}
    for key, link in prims.items():
        visible = not detail or key == tire.HUB
        assert bool(list(link.GetPrim().GetChildren())) == visible
        if not visible:
            link.MakeInvisible()
    for i in range(3):
        stage.RemovePrim("/World/Light_"+str(i))
    dome = UsdLux.DomeLight.Get(stage, "/World/Overhead")
    # The pad is level in the archived world. Its visible top is exactly at z=0.
    floor = material(stage, "MattePad", (.102, .145, .16), .49, .07)
    block(stage, "/World/Pad", (-1., 1., -.03125), (22., 24., .0625), floor)
    cove = material(stage, "Cove", (.04, .082, .119), .73)
    block(stage, "/World/Riser", (-1., 3.8, 3.4), (18., .15, 6.8), cove)
    # Backlight through the gap. The only scale is on the orthographic view.
    panel = material(stage, "Diffuser", (.15, .3, .28), .54, 0., (5.6, 28., 25.))
    block(stage, "/World/Diffuser", (-1., 1.685, .25), (2., .008, .50), panel)
    # A physical millimetre gauge in front of the tire. The eight stripes
    # provide a frame-by-frame check on scale, altitude and vertical drift.
    gauge = UsdGeom.Xform.Define(stage, "/World/Gauge")
    gauge_op = gauge.AddTransformOp()
    case = material(stage, "Stop", (.004, .005, .006), .90)
    ink = material(stage, "TickFace", (.96, .96, .96), .63, 0., (90., 90., 90.))

    def card(name, bands, mat):
        mesh = UsdGeom.Mesh.Define(stage, "/World/Gauge/"+name)
        points = []
        for dx, y, a, b in bands:
            points.extend([(.057-dx, y, a), (.057+dx, y, a), (.057+dx, y, b), (.057-dx, y, b)])
        mesh.CreatePointsAttr(points)
        mesh.CreateFaceVertexCountsAttr([4]*len(bands))
        mesh.CreateFaceVertexIndicesAttr(list(range(len(points))))
        mesh.CreateSubdivisionSchemeAttr("none")
        mesh.CreateDoubleSidedAttr(True)
        bind(mesh.GetPrim(), mat)
        return mesh

    card("Face", [(.0045, 0., 0., .072)], case)
    stripes = card("Marks", [(.0035, -.001, .010*j, .002+.010*j) for j in range(8)], ink)
    if not detail:
        stage.RemovePrim("/World/Gauge")
        stage.RemovePrim("/World/Diffuser")
    lights = []
    for i, (eye, target, width, height, color) in enumerate([
        ((-3.8, -1.9, 3.85), (-1.8, 1.3, 1.3), 2.2, 2.9, (1., .91, .8)),
        ((.83, .41, 2.6), (-1.6, 1.3, 1.05), .52, 2.45, (.55, .8, 1.)),
        ((-2.9, 2.76, 4.85), (-1.7, 1.44, .77), 2.75, .5, (.77, .92, 1.)),
        ((-1.98, 1.23, 4.46), (-1.9, 1.5, 0.), 2.4, .9, (1., .87, .78)),
        ((-1.62, 1.04, .14), (-1.2, 1.3, .04), .18, .52, (.84, .92, 1.)),
        ((-.68, 1.14, .185), (-1.24, 1.3, .05), .085, .6, (1., .78, .49)),
    ]):
        spot = UsdLux.RectLight.Define(stage, "/World/Studio_"+str(i))
        spot.GetPrim().CreateAttribute("visibleInPrimaryRay", Sdf.ValueTypeNames.Bool).Set(False)
        spot.GetWidthAttr().Set(float(width))
        spot.GetHeightAttr().Set(float(height))
        spot.GetColorAttr().Set(Gf.Vec3f(*color))
        spot.AddTransformOp().Set(aim(eye, target))
        lights.append(spot)
    camera = UsdGeom.Camera.Define(stage, "/World/Inspect_"+view_name)
    camera.CreateClippingRangeAttr((.002, 90.))
    camera.CreateFocusDistanceAttr(.4 if detail else 7.)
    camera.CreateFStopAttr(0.)
    camera.CreateProjectionAttr().Set(UsdGeom.Tokens.orthographic if detail else UsdGeom.Tokens.perspective)
    optic = camera.AddTransformOp()
    hardware = subprocess.check_output(["nvidia-smi", "--id=0", "--query-gpu=name,driver_version",
                                        "--format=csv,noheader"], text=True).strip()
    capture = dict(schema="lw-wheel-exposure/1", camera="Paused optical replay of two host trials",
         inputs={k: sha(ROOT/"isaac_bridge"/k) for k in SOURCES}, motion=sha(args.track), original=sweep["scene"],
         gpu=hardware, kit=os.environ["LW_KIT"], meshes=info["instances"], triangles=info["triangles"],
         textures=info["texture_sha256"], timeline=t0)
    print("TIRE studio", hardware, info["instances"], info["triangles"], flush=True)
    target = reader = resolution = None

    def shoot(spec):
        nonlocal target, reader, resolution
        slug, key, view = spec["id"], spec["key"], spec["view"]
        assert re.fullmatch("[A-Za-z0-9_]{1,52}", slug)
        assert view in tire.VIEWS and key in tire.KEYS
        selected = spec["seq"]
        assert len(selected) == len(set(selected)) and all(n in tire.RANGE for n in selected)
        close = view == "tire"
        spp, iso = spec["samples"], float(spec["iso"])
        intensity = spec["lights"]
        assert len(intensity) == 6 and all(0 <= v < 30000 for v in intensity)
        assert 1 <= iso <= 1000 and spp in (24, 64, 96, 128, 256, 512)
        size = tire.SIZE if close else (1152, 1536)
        folder = args.out/slug
        folder.mkdir()
        save(folder/"plan.json", spec)
        print("TIRE start", slug, size, spp, len(selected), flush=True)
        settings = {"rendermode": "PathTracing", "post/tonemap/op": 4, "post/tonemap/enabled": True,
                    "post/tonemap/filmIso": iso, "post/tonemap/whitepoint": 6200., "post/aa/op": 0,
                    "post/motionblur/enabled": False, "post/dof/enabled": False, "pathtracing/totalSpp": spp,
                    "pathtracing/spp": 8, "pathtracing/maxBounces": 6, "pathtracing/optixDenoiser/enabled": True}
        cfg.set("/rtx-transient/post/aa/limitedOps", False)
        for field, value in settings.items():
            cfg.set("/rtx/"+field, value)
        for light, watts in zip(lights, intensity, strict=True):
            light.GetIntensityAttr().Set(float(watts))
        dome.GetIntensityAttr().Set(float(spec["dome"]))
        assert close == detail
        # USD camera apertures are tenths of a stage unit. Stage unit = one metre.
        horizontal = spec["aperture"]
        camera.CreateHorizontalApertureAttr(float(horizontal))
        camera.CreateVerticalApertureAttr(horizontal*size[1]/size[0])
        camera.CreateFocalLengthAttr(float(spec["focal"]))
        if size != resolution:
            if target:
                reader.detach([target])
                target.destroy()
                for _ in range(6):
                    app.update()
            target = rep.create.render_product(str(camera.GetPath()), size)
            reader = rep.AnnotatorRegistry.get_annotator("rgb")
            reader.attach([target])
            resolution = size
        frames = sweep["jobs"][key]["frames"]
        for j, seq in enumerate(selected):
            before = time.monotonic()
            frame = frames[seq-tire.RANGE.start]
            assert frame["seq"] == seq
            eye, look = (frame["eye"], frame["aim"]) if close else (spec["eye"], spec["aim"])
            expected = aim(eye, look)
            with Sdf.ChangeBlock():
                for k, pose in frame["links"].items():
                    ops[k].Set(Gf.Matrix4d(*rigid(pose).ravel()))
                if close:
                    ax, ay = tire.optical_axis(frame["links"][tire.HUB])[:2]
                    gauge_op.Set(Gf.Matrix4d(-ay, ax, 0., 0., -ax, -ay, 0., 0., 0., 0., 1., 0.,
                                            look[0]+.065*ax, look[1]+.065*ay, 0., 1.))
                optic.Set(expected)
            if not j:
                for _ in range(50 if close else 180):
                    app.update()
                for _ in range(2):
                    cfg.set("/rtx-transient/post/aa/limitedOps", False)
                    for field, value in settings.items():
                        cfg.set("/rtx/"+field, value)
                    rep.orchestrator.step(rt_subframes=spp//8, delta_time=0, wait_for_render=True)
                    for _ in range(4 if close else 20):
                        app.update()
            rep.orchestrator.step(rt_subframes=spp//8, delta_time=0, wait_for_render=True)
            assert not wall.is_playing() and wall.get_current_time() == t0 == 0
            errors = []
            for k, q in frame["links"].items():
                pose = prims[k].ComputeLocalToWorldTransform(Usd.TimeCode.Default())
                errors.append(float(np.abs(np.asarray(pose)-rigid(q)).max()))
                assert (prims[k].ComputeVisibility() != "invisible") == (not close or k == tire.HUB)
                assert bool(list(prims[k].GetPrim().GetChildren())) == (not close or k == tire.HUB)
            error = float(np.abs(np.asarray(optic.Get())-np.asarray(expected)).max())
            assert max(errors+[error]) < 1e-9
            active = {key: cfg.get("/rtx/"+key) for key in settings}
            assert active == settings, (active, settings)
            if close:
                tm = Usd.TimeCode.Default()
                assert stripes.ComputeVisibility() != "invisible"
                m = np.asarray(stripes.ComputeLocalToWorldTransform(tm)) @ np.linalg.inv(np.asarray(expected))
                marks = np.asarray(stripes.GetPointsAttr().Get()) @ m[:3, :3]+m[3, :3]
                assert abs(marks[:, 0].mean()-.057) < 1e-6 and abs(marks[:, 2].mean()+.334) < 1e-6, m
                bottoms = []
                for prim in prims[tire.HUB].GetPrim().GetChildren():
                    part = UsdGeom.Mesh(prim)
                    matrix = np.asarray(part.ComputeLocalToWorldTransform(tm))
                    points = np.asarray(part.GetPointsAttr().Get())
                    bottoms.append(float((points@matrix[:3, 2]+matrix[3, 2]).min()))
                if j == 0:
                    print("TIRE scale", marks[0], marks[-1], min(bottoms)*1000, frame["mesh_mm"], flush=True)
                assert abs(min(bottoms)*1000-frame["mesh_mm"])<.001
            px = np.ascontiguousarray(reader.get_data()[:, :, :3])
            assert px.shape == (size[1], size[0], 3)
            path = folder/f"{seq:03d}.png"
            Image.fromarray(px).save(path, compress_level=2)
            actual = camera.GetCamera(Usd.TimeCode.Default())
            save(path.with_suffix(".json"), dict(sha256=sha(path), key=key, seq=seq, clock=frame["time"],
                 view=view, center_mm=frame["gap_mm"], surface_mm=frame["mesh_mm"], run=frame["run"],
                 pose_error=max(errors), camera_error=error, camera=np.asarray(optic.Get()).tolist(), size=size,
                 projection=str(camera.GetProjectionAttr().Get()), aperture=actual.horizontalAperture,
                 v_aperture=actual.verticalAperture, lens=actual.focalLength, settings=active,
                 mean=round(float(px.mean()), 4), sd=round(float(px.std()), 4), timeline=wall.get_current_time()))
            if j == 0 or j+1 == len(selected) or (j+1)%10 == 0:
                print("TIRE shot", slug, seq, round(float(px.mean()), 1), round(time.monotonic()-before, 2), flush=True)
        print("TIRE end", slug, flush=True)

    try:
        for item in shots:
            shoot(item)
        return capture
    finally:
        if target:
            reader.detach([target])
            target.destroy()
            for _ in range(4):
                app.update()


def render(args, app, visual, sweep):
    queue = args.plan
    for n in range(1, 16):
        items = studio.read(queue)
        if not items:
            break
        assert all(s["view"] in tire.VIEWS for s in items)
        passes = {}
        for view in tire.VIEWS:
            shots = [s for s in items if s["view"] == view]
            if shots:
                passes[view] = expose(args, app, deepcopy(visual), sweep, view, shots)
        if len(passes) == 2:
            record = passes["rig"]
            macro = passes["tire"]
            assert all(macro[k] == record[k] for k in record if k not in ("meshes", "triangles"))
            record["isolated"] = dict(link=tire.HUB, meshes=macro["meshes"], triangles=macro["triangles"])
            manifest = args.out/"manifest.json"
            if manifest.exists():
                assert studio.read(manifest) == record
            else:
                save(manifest, record)
        if not args.hold:
            break
        queue = args.out/f"cue-{n:02d}.json"
        print("TIRE ready", queue.name, flush=True)
        until = time.monotonic()+900
        while not queue.exists() and time.monotonic() < until:
            time.sleep(.35)
        if not queue.exists():
            break


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("scene", "track", "plan", "out"):
        parser.add_argument(arg, type=lambda s: Path(s).resolve())
    parser.add_argument("--hold", action="store_true")
    opts = parser.parse_args()
    data = json.loads(gzip.decompress(opts.track.read_bytes()))
    geometry, expected = tire.create(opts.scene)
    assert data == json.loads(json.dumps(expected)), "Motion tape differs from the registered trials"
    opts.out.mkdir()
    from isaacsim import SimulationApp
    application = SimulationApp(dict(headless=True, width=640, height=360, anti_aliasing=0, disable_viewport_updates=True,
                                     renderer="RealTimePathTracing", multi_gpu=False, fast_shutdown=False))
    try:
        render(opts, application, geometry, data)
        print("TIRE closed", flush=True)
    finally:
        application.close()
