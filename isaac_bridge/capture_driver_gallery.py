"""Photograph the recorded Shipping F carrier, with the practice driver's virtual front lens."""
import argparse
import itertools
import json
import math
from pathlib import Path
import subprocess
import time

from isaac_bridge import capture_square_factory as studio


ROOT = studio.ROOT
TRIAL = ROOT / "results/endurance-v2/shipping-door/nominal"
SIGNED = ROOT / "results/endurance-review/factory-square/isaac/camera.json"
VEHICLE = ROOT / "sim/endurance-v2.json"
CAPTURE = ROOT / "build/driver-gallery/isaac"
CAMERAS = {
    "front-quarter": ([44.24, .19, .56], [42.59, 1.51, .393], 32.),
    "operator-side": ([44.36, 2.86, .47], [42.58, 1.48, .407], 33.8),
}


def verify_source(source, optical_poses, scene_sha256):
    signed = studio.read(SIGNED)
    poses = studio.read(TRIAL / "poses.json.gz")
    studio.require(scene_sha256 == signed["scene_sha256"], "Different registered scene")
    studio.require(source == signed["views"]["carrier"]["source"], "Different vehicle optical source")
    for field, filename in (("poses_sha256", "poses.json.gz"), ("native_sha256", "native.json"),
                            ("wire_sha256", "wire.json.gz")):
        studio.require(studio.sha(TRIAL / filename) == source[field], f"Changed {filename}")
    frame = next(v for v in poses["frames"] if v["tick"] == source["tick"])
    studio.require(frame["time_s"] == source["time_s"] and poses["run_id"] == source["run_id"],
                   "Different source instant")
    links = poses["link_order"]["rover"]
    studio.require(len(links) == len(frame["poses"]["rover"]) == len(optical_poses) == 9,
                   "Incomplete carrier pose")
    for link, recorded in zip(links, frame["poses"]["rover"]):
        optical = optical_poses[link]
        studio.require(math.dist(recorded[:3], optical[:3]) < 1e-8 and
                       abs(1 - abs(sum(x*y for x, y in zip(recorded[3:], optical[3:])))) < 1e-8,
                       f"Unregistered {link}")


def onboard_lens(base, Gf):
    spec = studio.read(VEHICLE)
    parts = {row[0]: dict(zip(spec["fixed_parts_columns"], row)) for row in spec["fixed_parts"]}
    nose, scanner = parts["crash_nose"], parts["front_scanner"]
    # Same virtual lens on the positive-Y glass edge as createSquareDriveOnboard.
    mount = [nose["center_m"][0] + nose["dimensions_m"][0] / 2 - .042 + .0063 + .0005 + .001,
             scanner["center_m"][1] + .016, scanner["center_m"][2] + .005]
    tilt = math.radians(4.5)
    axis = Gf.Vec3d(math.cos(tilt), 0, -math.sin(tilt))
    orientation = Gf.Quatd(base[6], Gf.Vec3d(*base[3:6]))
    eye = Gf.Vec3d(*base[:3]) + orientation.Transform(Gf.Vec3d(*mount))
    aim = eye + orientation.Transform(axis)
    focal = 20.25 / (2 * math.tan(math.radians(62) / 2))
    return (list(eye), list(aim), focal), orientation.Transform(Gf.Vec3d(0, 0, 1)), mount


def shoot(args):
    import numpy as np
    from isaacsim import SimulationApp

    model = studio.read(args.scene)
    source = model["equipment"]["carrier_f"]["source"]
    base = model["shipping_poses"]["base"]
    verify_source(source, model["shipping_poses"], studio.sha(args.scene))
    site, _ = studio.registration(model)
    studio.decode(model, np)
    args.out.mkdir(parents=True, exist_ok=True)
    dim = (1280, 720) if args.preview else (3840, 2160)
    spp = 32 if args.preview else 384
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

        context = omni.usd.get_context()
        context.new_stage()
        stage = context.get_stage()
        cache = args.out / "textures"
        info = world(stage, cache, model, {}, {"poses": {}})
        original_maps = studio.survey_finishes(stage, cache, model, np)
        workshop, coatings = studio.workshop_materials(stage, cache, model, np)
        for fitting in studio.lighting(stage, site):
            fitting.MakeVisible()
        clock = omni.timeline.get_timeline_interface()
        clock.pause()
        clock.commit()
        rep.orchestrator.set_capture_on_play(False)
        settings = dict(studio.read(SIGNED)["settings"])
        settings["pathtracing/totalSpp"] = spp
        for key, value in settings.items():
            carb.settings.get_settings().set("/rtx/" + key, value)
        camera = UsdGeom.Camera.Define(stage, "/World/DriverCamera")
        transform = camera.AddTransformOp()
        camera.CreateHorizontalApertureAttr(36.)
        camera.CreateVerticalApertureAttr(20.25)
        camera.CreateClippingRangeAttr((.024, 350.))
        product = rep.create.render_product(str(camera.GetPath()), dim)
        rgb = rep.AnnotatorRegistry.get_annotator("rgb")
        rgb.attach([product])
        evidence = {
            "schema": "loadwise-recorded-carrier-gallery/1", "source": source,
            "scene_sha256": studio.sha(args.scene), "source_photo_registration_sha256": studio.sha(SIGNED),
            "source_file_sha256_lf": {p: studio.sha(ROOT / p, True) for p in (
                "isaac_bridge/capture_driver_gallery.py", "isaac_bridge/capture_square_factory.py",
                "isaac_bridge/capture_mobile_battery.py", "isaac_bridge/factory_studio_finishes.py",
                "operator_ui/static/square_drive_follow.js", "sim/endurance-v2.json")},
            "source_links": model["shipping_poses"], "geometry_instances": info["instances"],
            "triangles": info["triangles"], "archived_maps": original_maps,
            "workshop_maps": workshop, "carrier_coatings": coatings,
            "optical_physics_steps": 0, "renderer": "Isaac Sim 6.2 / RTX PathTracing",
            "gpu": subprocess.check_output(["nvidia-smi", "--id=0", "--query-gpu=name,driver_version",
                                            "--format=csv,noheader"], text=True).strip(),
            "settings": settings, "dimensions": list(dim), "images": {},
        }
        box = model["equipment"]["carrier_f"]["bounds"]
        for name in args.views:
            up = Gf.Vec3d(0, 0, 1)
            mount = None
            if name == "onboard-front":
                (eye, aim, focal), up, mount = onboard_lens(base, Gf)
            else:
                eye, aim, focal = CAMERAS[name]
            transform.Set(Gf.Matrix4d().SetLookAt(Gf.Vec3d(*eye), Gf.Vec3d(*aim), up).GetInverse())
            camera.CreateFocalLengthAttr(focal)
            frustum = camera.GetCamera(Usd.TimeCode.Default()).frustum
            projection = np.asarray(frustum.ComputeViewMatrix()) @ np.asarray(frustum.ComputeProjectionMatrix())
            for _ in range(8):
                app.update()
            start = time.perf_counter()
            rep.orchestrator.step(rt_subframes=spp // settings["pathtracing/spp"],
                                  delta_time=0, wait_for_render=True)
            pixels = np.ascontiguousarray(rgb.get_data()[:, :, :3])
            sample = pixels[::8, ::8].astype(float)
            studio.require(pixels.shape == (dim[1], dim[0], 3) and not clock.is_playing()
                           and 25 < sample.mean() < 205 and sample.std() > 16, "Invalid shutter " + name)
            image_file = args.out / (name + ".jpg")
            Image.fromarray(pixels).save(image_file, "JPEG", quality=96, subsampling=0)
            record = dict(file=image_file.name, sha256=studio.sha(image_file), eye_m=eye, aim_m=aim,
                          up=list(up), focal_mm=focal, average_rgb=sample.mean(axis=(0, 1)).tolist(),
                          elapsed_s=round(time.perf_counter()-start, 3))
            if mount:
                record.update(link="base", local_eye_m=mount, vertical_fov_deg=62.,
                              optical_scope="Virtual practice camera, desktop lens assumption")
            else:
                corners = np.array([[*p, 1.] for p in itertools.product(*zip(*box))]) @ projection
                uv = .5 + (corners[:, :2] / corners[:, 3, None]) * [.5, -.5]
                record["carrier_bounds_uv"] = [uv.min(0).tolist(), uv.max(0).tolist()]
                studio.require(uv.min() > .02 and uv.max() < .98, "Whole carrier must clear all edges")
            evidence["images"][name] = record
            print("GALLERY", name, record, flush=True)
            (args.out / "capture.json").write_text(json.dumps(evidence, indent=2, allow_nan=False) + "\n",
                                                  encoding="utf8", newline="\n")
        rgb.detach([product])
        product.destroy()
    finally:
        app.close()


def check(args):
    receipt = studio.read(args.out / "capture.json")
    verify_source(receipt["source"], receipt["source_links"], receipt["scene_sha256"])
    studio.require(receipt["source_photo_registration_sha256"] == studio.sha(SIGNED) and
                   receipt["optical_physics_steps"] == 0 and
                   receipt["dimensions"] == ([1280, 720] if args.preview else [3840, 2160]) and
                   receipt["settings"]["pathtracing/totalSpp"] == (32 if args.preview else 384),
                   "Invalid photograph registration or capture settings")
    for path, digest in receipt["source_file_sha256_lf"].items():
        studio.require(studio.sha(ROOT / path, True) == digest, f"Different capture source {path}")
    for view in args.views:
        record = receipt["images"][view]
        photo = args.out / record["file"]
        studio.require(studio.sha(photo) == record["sha256"] and
                       list(studio.jpeg_dimensions(photo)) == receipt["dimensions"], f"Invalid {view} image")
        if view == "onboard-front":
            studio.require(record["link"] == "base" and
                           math.dist(record["local_eye_m"], [.5308, .016, .152]) < 1e-8 and
                           record["vertical_fov_deg"] == 62., "Wrong onboard lens")
        else:
            low, high = record["carrier_bounds_uv"]
            studio.require(min(low) > .02 and max(high) < .98, "Cropped exterior")
    print(f"PASS {len(args.views)} photographs with nine matched vehicle links, tick {receipt['source']['tick']}")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--scene", type=Path, default=ROOT / "build/square-documentary/final-model.json.gz")
    p.add_argument("--out", type=Path, default=CAPTURE)
    p.add_argument("--preview", action="store_true")
    p.add_argument("--check", action="store_true")
    p.add_argument("--views", nargs="+", default=[*CAMERAS, "onboard-front"],
                   choices=[*CAMERAS, "onboard-front"])
    options = p.parse_args()
    if options.check:
        check(options)
    else:
        shoot(options)
