"""Bake registered RGB and pinhole-depth samples for the freely driven practice cameras."""
import argparse
import base64
import hashlib
import json
import math
from pathlib import Path
import struct
import subprocess

from isaac_bridge import capture_square_factory as studio
from isaac_bridge.capture_square_drive_plates import ARCHIVE, GEOMETRY, PAGE, pack_depth


ROOT = studio.ROOT
OUTPUT = ROOT / "results/endurance-review/factory-square/onboard-optics"
SOURCE = ROOT / "build/driver-gallery/optical-source/rebuilt.json.gz"
DRIVE_SOURCES = ("isaac_bridge/capture_square_factory.py", "isaac_bridge/capture_mobile_battery.py",
                 "isaac_bridge/factory_studio_finishes.py")
SIZE = (3456, 2304)
DEPTH_SIZE = (288, 192)
HORIZONTAL_FOV = 115.
SAMPLES = 192
FLOOR_BOUNDS = (36., 50., -1.5, 4.5)
FLOOR_SIZE = (5600, 2400)
MOUNTS = {"front": (.5308, .016, .152), "rear": (-.527, 0., .160)}
STATIONS = {"start": 39.60, "approach": 41.10, "gate": 42.60, "shipping": 44.50,
            "receiver": 45.40, "dock": 46.30}


def poses():
    tilt = math.radians(-4.5)
    result = []
    for station, x in STATIONS.items():
        orientations = [("front", 0.), ("rear", 180.)]
        if station in ("start", "gate", "dock"):
            orientations += [("left", 90.), ("right", -90.)]
        for lens, yaw in orientations:
            dx, dy, z = MOUNTS.get(lens, (0., 0., .156))
            eye = [x + dx, 1.50 + dy, z]
            heading = math.radians(yaw)
            axis = [math.cos(tilt)*math.cos(heading), math.cos(tilt)*math.sin(heading), math.sin(tilt)]
            result.append(dict(id=station+"-"+lens, station_x_m=x, eye_m=eye,
                               aim_m=[p+d for p, d in zip(eye, axis)], up=[0, 0, 1],
                               hfov_deg=HORIZONTAL_FOV, width=SIZE[0], height=SIZE[1],
                               depth_width=DEPTH_SIZE[0], depth_height=DEPTH_SIZE[1]))
    return result


def signed_inputs():
    signed = studio.read(ARCHIVE / "plates.json")
    owners = signed["removal"]
    ids = [i for group in owners["remove"].values() for i in group]
    studio.require(owners["source_page_sha256"] == PAGE and owners["geometry_sha256"] == GEOMETRY
                   and len(set(ids)) == len(ids) == 201 and len(owners["remove"]) == 9,
                   "Source instance ownership has changed")
    return signed, owners, set(ids)


def floor_capture(app, rep, stage, out, np):
    from PIL import Image
    from pxr import Gf, Usd, UsdGeom

    x0, x1, y0, y1 = FLOOR_BOUNDS
    eye = [(x0+x1)/2, (y0+y1)/2, .12]
    aim = [eye[0], eye[1], 0.]
    camera = UsdGeom.Camera.Define(stage, "/World/PracticeFloorCamera")
    camera.AddTransformOp().Set(Gf.Matrix4d().SetLookAt(Gf.Vec3d(*eye), Gf.Vec3d(*aim), Gf.Vec3d(0, 1, 0)).GetInverse())
    camera.CreateProjectionAttr(UsdGeom.Tokens.orthographic)
    camera.CreateHorizontalApertureAttr(10*(x1-x0))
    camera.CreateVerticalApertureAttr(10*(y1-y0))
    camera.CreateClippingRangeAttr((.002, 5.))
    frustum = camera.GetCamera(Usd.TimeCode.Default()).frustum
    matrix = np.asarray(frustum.ComputeViewMatrix()) @ np.asarray(frustum.ComputeProjectionMatrix())
    corners = np.array([[x0, y1, 0., 1.], [x1, y0, 0., 1.]]) @ matrix
    studio.require(np.max(np.abs(corners[:, :2]/corners[:, 3, None]-[[-1, 1], [1, -1]])) < 1e-6,
                   "Floor camera X/Y or aperture flipped")
    product = rep.create.render_product(str(camera.GetPath()), FLOOR_SIZE)
    rgb = rep.AnnotatorRegistry.get_annotator("rgb")
    rgb.attach([product])
    for _ in range(5):
        app.update()
    rep.orchestrator.step(rt_subframes=SAMPLES//8, delta_time=0, wait_for_render=True)
    cells = np.ascontiguousarray(rgb.get_data()[:, :, :3])
    studio.require(cells.shape == (*FLOOR_SIZE[::-1], 3) and 16 < cells.mean() < 205 and cells.std() > 12,
                   "Invalid orthographic aisle photograph")
    file = "floor.webp"
    Image.fromarray(cells).save(out/file, quality=92, method=6)
    rgb.detach([product])
    product.destroy()
    print("ONBOARD orthographic floor", flush=True)
    return dict(id="floor", bounds_xy_m=list(FLOOR_BOUNDS), width=FLOOR_SIZE[0], height=FLOOR_SIZE[1],
                eye_m=eye, aim_m=aim, up=[0, 1, 0], pixel_axis="right +X; down -Y", meters_per_pixel=(x1-x0)/FLOOR_SIZE[0],
                color=file, color_sha256=studio.sha(out/file), color_raw_sha256=hashlib.sha256(cells.tobytes()).hexdigest())


def capture(args):
    import numpy as np
    from isaacsim import SimulationApp

    signed, owners, excluded = signed_inputs()
    model = studio.read(args.scene)
    scene_hash = studio.sha(args.scene)
    studio.require(owners["stage_sha256"] == scene_hash and owners["poses"] == model["shipping_poses"]
                   and len(model["instances"]) == owners["total_instances"], "Different source stage")
    site, _ = studio.registration(model)
    model["instances"] = [p for i, p in enumerate(model["instances"]) if i not in excluded]
    studio.decode(model, np)
    args.out.mkdir(parents=True, exist_ok=True)
    work = ROOT / "build/onboard-optics"
    work.mkdir(parents=True, exist_ok=True)
    app = SimulationApp(dict(headless=True, width=640, height=360, disable_viewport_updates=True,
                             multi_gpu=False, renderer="PathTracing", fast_shutdown=False))
    try:
        import carb
        import omni.replicator.core as rep
        import omni.timeline
        import omni.usd
        from PIL import Image
        from pxr import UsdGeom, Gf
        from isaac_bridge.capture_mobile_battery import world

        ctx = omni.usd.get_context()
        ctx.new_stage()
        stage = ctx.get_stage()
        cache = work / "textures"
        info = world(stage, cache, model, {}, {"poses": {}})
        studio.survey_finishes(stage, cache, model, np)
        studio.workshop_materials(stage, cache, model, np)
        for fitting in studio.lighting(stage, site):
            fitting.MakeVisible()
        clock = omni.timeline.get_timeline_interface()
        clock.pause()
        clock.commit()
        rep.orchestrator.set_capture_on_play(False)
        settings = dict(signed["settings"])
        settings["pathtracing/totalSpp"] = SAMPLES
        for key, value in settings.items():
            carb.settings.get_settings().set("/rtx/" + key, value)
        floor = floor_capture(app, rep, stage, args.out, np)
        if args.floor_only or args.resume:
            staging = args.out if args.floor_only else work
            (staging/"floor.json").write_text(json.dumps(floor, indent=2)+"\n", encoding="utf-8", newline="\n")
            (args.out/"floor.packet.js").write_bytes(packet_bytes(args.out, floor))
        if args.floor_only:
            return
        for _ in range(5):
            app.update()
        focal = 18 / math.tan(math.radians(HORIZONTAL_FOV / 2))
        camera = UsdGeom.Camera.Define(stage, "/World/PracticeLightingSample")
        op = camera.AddTransformOp()
        camera.CreateFocalLengthAttr(focal)
        camera.CreateHorizontalApertureAttr(36.)
        camera.CreateVerticalApertureAttr(36 * SIZE[1] / SIZE[0])
        camera.CreateClippingRangeAttr((.02, 350.))
        evidence = dict(schema="loadwise-onboard-optics/1", renderer="Isaac Sim 6.2 / RTX PathTracing",
                        scope="Static optical scenery sampled for free browser driving, factory SI metres and Z up.",
                        scene_sha256=scene_hash, drive_plates_sha256=studio.sha(ARCHIVE/"plates.json"),
                        removed_carrier_instances=len(excluded), remaining_instances=info["instances"],
                        source_sha256_lf={k: studio.sha(ROOT/k, True) for k in DRIVE_SOURCES},
                        optical_physics_steps=0, settings=settings, focal_mm=focal,
                        depth_encoding="Pinhole forward distance in millimetres. R high, G low, B zero. 65535 invalid. Rows top down, centred sample in each cell.",
                        gpu=subprocess.check_output(["nvidia-smi", "--id=0", "--query-gpu=name,driver_version",
                                                     "--format=csv,noheader"], text=True).strip(), views=poses(), floor=floor)
        reused = set()
        if args.resume:
            prior = studio.read(args.out/"optics.json")
            invariants = ("schema", "renderer", "scene_sha256", "drive_plates_sha256", "source_sha256_lf",
                          "remaining_instances", "settings", "focal_mm", "gpu")
            studio.require(all(prior[k] == evidence[k] for k in invariants), "Different source for resumed capture")
            old_by_id = {v["id"]: v for v in prior["views"]}
            for v in evidence["views"]:
                old = old_by_id.get(v["id"])
                if old:
                    studio.require(all(old[k] == value for k, value in v.items()) and all(
                        k in old and (args.out/old[k]).name == old[k] and studio.sha(args.out/old[k]) == old[k+"_sha256"]
                        for k in ("color", "depth")), "Different retained shutter " + v["id"])
                    v.update(old)
                    reused.add(v["id"])
        product = rep.create.render_product(str(camera.GetPath()), SIZE)
        for channel in ("rgb", "distance_to_image_plane"):
            annot = rep.AnnotatorRegistry.get_annotator(channel)
            annot.attach([product])
            for v in evidence["views"]:
                if v["id"] in reused:
                    continue
                eye, aim = v["eye_m"], v["aim_m"]
                op.Set(Gf.Matrix4d().SetLookAt(Gf.Vec3d(*eye), Gf.Vec3d(*aim), Gf.Vec3d(*v["up"])).GetInverse())
                for _ in range(5):
                    app.update()
                rep.orchestrator.step(rt_subframes=SAMPLES // settings["pathtracing/spp"] if channel == "rgb" else 4,
                                      delta_time=0, wait_for_render=True)
                frame = np.asarray(annot.get_data())
                if channel == "rgb":
                    rgb = np.ascontiguousarray(frame[:, :, :3])
                    sample = rgb[::8, ::8]
                    studio.require(rgb.shape == (*SIZE[::-1], 3) and 17 < sample.mean() < 205 and sample.std() > 15,
                                   "Invalid color " + v["id"])
                    file = v["id"] + ".webp"
                    Image.fromarray(rgb).save(work/(v["id"]+".png"))
                    Image.fromarray(rgb).save(args.out/file, quality=90, method=6)
                    v.update(color=file, color_sha256=studio.sha(args.out/file),
                             mean_rgb=sample.mean(axis=(0, 1)).tolist())
                else:
                    image = np.squeeze(frame)
                    studio.require(image.shape == SIZE[::-1], "Invalid depth AOV")
                    stride = SIZE[0] // DEPTH_SIZE[0]
                    values = image[stride//2::stride, stride//2::stride]
                    mm, packed, valid = pack_depth(values, np)
                    studio.require(mm.shape == DEPTH_SIZE[::-1] and valid.mean() > .60, "Too few depth samples")
                    file = v["id"] + "-depth.png"
                    Image.fromarray(packed).save(args.out/file, optimize=True)
                    # Compare bottom-centre Z ray with the independently registered floor plane.
                    px, py = DEPTH_SIZE[0]//2, DEPTH_SIZE[1]*3//4
                    forward = np.array(aim) - eye
                    right = np.cross(forward, v["up"])
                    right /= np.linalg.norm(right)
                    upward = np.cross(right, forward)
                    sx = (2*(px*stride+stride//2+.5)/SIZE[0]-1)*18/focal
                    sy = (1-2*(py*stride+stride//2+.5)/SIZE[1])*18*SIZE[1]/(focal*SIZE[0])
                    point_z = eye[2]+int(mm[py, px])*.001*(forward+sx*right+sy*upward)[2]
                    v.update(depth=file, depth_sha256=studio.sha(args.out/file),
                             valid_depth_fraction=float(valid.mean()), floor_pixel_xy=[px, py],
                             measured_floor_z_m=float(point_z),
                             depth_aov_sha256=hashlib.sha256(image.astype("<f4").tobytes()).hexdigest())
                print("ONBOARD", channel, v["id"], flush=True)
            annot.detach([product])
        product.destroy()
        studio.require(not clock.is_playing(), "Captured a moving simulation")
        (args.out / "optics.json").write_text(json.dumps(evidence, indent=2, allow_nan=False)+"\n",
                                              encoding="utf-8", newline="\n")
        # Kit unloads its NumPy extensions when the application closes. Finish
        # the raster audit and write the browser packets while they are loaded.
        check(args.out, packets=False)
        for view in [*evidence["views"], evidence["floor"]]:
            (args.out/(view["id"]+".packet.js")).write_bytes(packet_bytes(args.out, view))
        verify_output(args)
    finally:
        app.close()


def packet_bytes(folder, view):
    pair = {}
    for key, mime in (("color", "image/webp"), ("depth", "image/png")):
        if key not in view:
            continue
        data = (folder/view[key]).read_bytes()
        pair[key] = "data:" + mime + ";base64," + base64.b64encode(data).decode("ascii")
    return ("window.loadwiseOnboardPacket(" + json.dumps(view["id"]) + "," +
            json.dumps(pair, separators=(",", ":")) + ");\n").encode("ascii")


def check(folder, packets=True):
    signed, owners, _ = signed_inputs()
    evidence = studio.read(folder/"optics.json")
    studio.require(evidence["schema"] == "loadwise-onboard-optics/1" and evidence["scene_sha256"] == owners["stage_sha256"]
                   and evidence["drive_plates_sha256"] == studio.sha(ARCHIVE/"plates.json")
                   and evidence["optical_physics_steps"] == 0 and evidence["removed_carrier_instances"] == 201
                   and evidence["remaining_instances"] == signed["remaining_instances"]
                   and evidence["settings"]["pathtracing/totalSpp"] == SAMPLES, "Unregistered sample set")
    expected = poses()
    studio.require(len(evidence["views"]) == len(expected), "Missing lighting samples")
    expected_files = {"optics.json"}
    for item, v in zip(expected, evidence["views"]):
        studio.require(all(v[k] == value for k, value in item.items()), "Changed pinhole " + item["id"])
        for key, filename in (("color", item["id"]+".webp"), ("depth", item["id"]+"-depth.png")):
            path = folder/v[key]
            studio.require(v[key] == filename and studio.sha(path) == v[key+"_sha256"], "Different optical file " + v[key])
            expected_files.add(filename)
        # The capture emits a lossy VP8 key frame with no metadata extension, and RGB8 PNG.
        color = (folder/v["color"]).read_bytes()[:30]
        depth = (folder/v["depth"]).read_bytes()[:26]
        studio.require(color[:4] == b"RIFF" and color[8:16] == b"WEBPVP8 " and color[23:26] == b"\x9d\x01\x2a"
                       and struct.unpack("<HH", color[26:30]) == SIZE, "Incorrect VP8 pinhole size")
        studio.require(depth[:8] == b"\x89PNG\r\n\x1a\n" and depth[12:16] == b"IHDR"
                       and struct.unpack(">II", depth[16:24]) == DEPTH_SIZE and depth[24:26] == bytes((8, 2)),
                       "Incorrect depth texture size/encoding")
        studio.require(abs(v["measured_floor_z_m"]) < .02 and v["valid_depth_fraction"] > .6, "Floor/depth disagreement")
        if packets:
            name = item["id"] + ".packet.js"
            expected_files.add(name)
            studio.require((folder/name).read_bytes() == packet_bytes(folder, v), "Offline camera packet differs " + name)
    floor = evidence["floor"]
    studio.require(floor["id"] == "floor" and floor["bounds_xy_m"] == list(FLOOR_BOUNDS)
                   and floor["up"] == [0, 1, 0] and floor["pixel_axis"] == "right +X; down -Y"
                   and floor["eye_m"] == [43., 1.5, .12] and floor["aim_m"] == [43., 1.5, 0.]
                   and (floor["width"], floor["height"]) == FLOOR_SIZE and floor["meters_per_pixel"] == .0025
                   and floor["color"] == "floor.webp" and studio.sha(folder/"floor.webp") == floor["color_sha256"],
                   "Different floor footprint or texture")
    data = (folder/"floor.webp").read_bytes()[:30]
    studio.require(data[8:16] == b"WEBPVP8 " and struct.unpack("<HH", data[26:30]) == FLOOR_SIZE,
                   "Different floor texture dimensions")
    expected_files.add(floor["color"])
    if packets:
        expected_files.add("floor.packet.js")
        studio.require((folder/"floor.packet.js").read_bytes() == packet_bytes(folder, floor), "Different offline floor")
    studio.require(set(evidence["source_sha256_lf"]) == set(DRIVE_SOURCES) and
                   all(evidence["source_sha256_lf"][k] == studio.sha(ROOT/k, True) for k in DRIVE_SOURCES),
                   "Different factory finish or lighting source")
    return evidence, expected_files


def registered_assets():
    _, names = check(OUTPUT, packets=False)
    return {(OUTPUT/name).relative_to(ROOT).as_posix(): (OUTPUT/name).read_bytes() for name in sorted(names)}


def offline_packets():
    evidence, _ = check(OUTPUT)
    paths = [OUTPUT/(v["id"]+".packet.js") for v in [*evidence["views"], evidence["floor"]]]
    return {p.relative_to(ROOT).as_posix(): p.read_bytes() for p in paths}


def check_parallax(folder, evidence):
    """Reproject independent depth captures into their neighbours' pinholes."""
    import numpy as np
    from PIL import Image

    grids = {}
    for view in evidence["views"]:
        forward = np.subtract(view["aim_m"], view["eye_m"])
        right = np.cross(forward, view["up"])
        right /= np.linalg.norm(right)
        frame = np.array([right, np.cross(right, forward), forward])
        with Image.open(folder/view["depth"]) as image:
            packed = np.asarray(image, dtype=np.int32)
        depth = (packed[:, :, 0]*256 + packed[:, :, 1])*.001
        grids[view["id"]] = (frame, np.array(view["eye_m"]), depth)

    pairs = [(a+"-"+lens, b+"-"+lens) for lens in ("front", "rear")
             for a, b in zip(tuple(STATIONS)[:-1], tuple(STATIONS)[1:])]
    pairs += [(s+"-front", s+"-"+lens) for s in ("start", "gate", "dock") for lens in ("left", "right")]
    w, h = DEPTH_SIZE
    yy, xx = np.indices((h, w))
    tan_half = math.tan(math.radians(HORIZONTAL_FOV/2))
    shift = .5 / (SIZE[0]/w)
    rays = np.stack(((2*(xx+.5+shift)/w-1)*tan_half, (1-2*(yy+.5+shift)/h)*tan_half*h/w,
                     np.ones_like(xx)), axis=-1)
    for source_id, destination_id in pairs:
        src_frame, src_eye, src_depth = grids[source_id]
        dst_frame, dst_eye, dst_depth = grids[destination_id]
        world = (rays @ src_frame)*src_depth[:, :, None]+src_eye
        local = (world-dst_eye) @ dst_frame.T
        z = local[:, :, 2]
        divisor = np.maximum(z, .0001)
        u = .5*(1+local[:, :, 0]/(divisor*tan_half))
        v = .5*(1-local[:, :, 1]/(divisor*tan_half*h/w))
        inside = (u > .002) & (u < .998) & (v > .002) & (v < .998) & (src_depth < 65.535) & (z > .025)
        px = np.clip(u[inside]*w-.5-shift, 0, w-1.00001)
        py = np.clip(v[inside]*h-.5-shift, 0, h-1.00001)
        ix, iy = np.floor(px).astype(int), np.floor(py).astype(int)
        fx, fy = px-ix, py-iy
        neighbours = np.stack((dst_depth[iy, ix], dst_depth[iy, ix+1],
                               dst_depth[iy+1, ix], dst_depth[iy+1, ix+1]))
        weights = np.stack(((1-fx)*(1-fy), fx*(1-fy), (1-fx)*fy, fx*fy))
        # Inverse optical depth is affine on a plane. Reject discontinuities
        # and surfaces hidden in the destination before comparing the two views.
        observed = 1/np.sum(weights/np.maximum(neighbours, 1e-9), axis=0)
        nearest, furthest = neighbours.min(axis=0), neighbours.max(axis=0)
        smooth = (furthest < 65.535) & (furthest-nearest < .15*nearest+.055)
        target = z[inside]
        shared = (observed >= target-.05-.01*target) & smooth
        delta = np.abs(observed-target)[shared]
        median = float(np.median(delta))
        agree = float(np.mean(delta < .035+.012*target[shared]))
        studio.require(len(delta) > 500 and median < .01 and agree > .85,
                       "Reprojection disagreement " + source_id + " into " + destination_id)
        print(f"{source_id} -> {destination_id}: {len(delta)} shared pixels, median optical Z error {median:.4f} m")


def verify_output(args):
    evidence, files = check(args.out)
    if args.parallax:
        check_parallax(args.out, evidence)
    print("PASS", len(evidence["views"]), "registered RGB and optical-Z pinholes,",
          len(files), "files including independent offline packets", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scene", type=Path, default=SOURCE)
    parser.add_argument("--out", type=Path, default=OUTPUT)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--parallax", action="store_true", help="Verify cross-camera reprojection using NumPy and Pillow")
    parser.add_argument("--floor-only", action="store_true", help="Capture just the registered near-floor material")
    parser.add_argument("--resume", action="store_true", help="Retain identical registered pinholes in an earlier acquisition")
    args = parser.parse_args()
    if args.check:
        verify_output(args)
    else:
        capture(args)
