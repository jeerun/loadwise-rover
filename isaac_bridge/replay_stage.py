"""Build an offline USD shot from a recorded QNX/Gazebo trajectory and check every sampled link."""
import argparse
import gzip
import hashlib
import json
import math
from pathlib import Path
import xml.etree.ElementTree as ET

from pxr import Gf, Sdf, Usd, UsdGeom, UsdPhysics
from sim.gazebo_world import world_sdf


VIEWS = {
    "Overview": ((9.6, -9.2, 8.6), (2.6, 1.5, 0.15), 28),
    "Turn": ((6.25, -2.5, 1.8), (4.45, 0.45, 0.48), 30),
    "Stop": ((7.8, 5.45, 1.9), (5.45, 3.85, 0.48), 30),
}
DYNAMIC_VIEWS = {"Follow": ((-1.75, -2.3, 1.55), 32), "Inspection": ((1.5, -1.6, 1.13), 36)}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def point_camera(camera, eye, center, time=Usd.TimeCode.Default()):
    transform = Gf.Matrix4d().SetLookAt(eye, center, Gf.Vec3d(0, 0, 1)).GetInverse()
    camera.Set(transform, time)


def bay(stage):
    """Decorative shelves sit outside the recorded route. They have no dynamics."""
    from isaac_bridge.stage import box

    root = "/World/LoadingBay"
    UsdGeom.Xform.Define(stage, root)
    steel = (0.16, 0.22, 0.23)
    beam = (0.70, 0.32, 0.075)
    box(stage, root + "/RearWall", (2.5, 7.55, 2.1), (19, 0.20, 4.2), (0.30, 0.34, 0.33))
    for i in range(6):
        x = -3.6 + i * 2.25
        shelf = f"{root}/Rack{i}"
        for end, dx in enumerate((-1.04, 1.04)):
            for side, y in enumerate((5.92, 6.88)):
                box(stage, shelf + f"/Post{end}{side}", (x + dx, y, 1.38), (.065, .065, 2.76), steel)
        for level, z in enumerate((.19, 1.38, 2.56)):
            box(stage, shelf + f"/Shelf{level}", (x, 6.4, z), (2.12, 1.0, .085), beam)
            if level < 2:
                for j in range(2):
                    h = .55 + ((i + j + level) % 3) * .12
                    box(stage, shelf + f"/Carton{level}{j}", (x + (j - .5) * .88, 6.39, z + .043 + h/2),
                        (.80, .74, h), (.44 + .035 * (i % 3), .32, .19))
    for i in range(13):
        box(stage, root + f"/AisleDash{i}", (-2.5 + i * .85, -1.08, .001),
            (.48, .045, .0015), (.85, .66, .30))
    for k in range(2):
        box(stage, root + f"/DockStripe{k}", (5.45, 4.26 + .13*k, .001), (1.2, .055, .0015), (.80, .76, .55))


def assemble(run, source_stage, output):
    mission = json.loads((run / "mission.json").read_bytes())
    receipt = json.loads((run / "native.json").read_bytes())
    poses = json.loads(gzip.decompress((run / "poses.json.gz").read_bytes()))
    files = {name: sha(run / name) for name in ("world.sdf", "mission.json", "poses.json.gz")}
    for name, field in (("world.sdf","world_sha256"), ("mission.json","mission_sha256"), ("poses.json.gz","poses_sha256")):
        if receipt[field] != files[name]:
            raise ValueError(f"Native receipt digest mismatch: {name}")
    if not (receipt["status"] == "passed" and poses["run_id"] == mission["run_id"] == receipt["run_id"]
            and poses["profile"] == mission["profile"] == receipt["profile"]):
        raise ValueError("Run identity or verified native receipt mismatch")
    model_id = mission.get("model_id")
    if any(item.get("model_id") != model_id for item in (receipt,poses)):
        raise ValueError("Replay sources identify different vehicle versions")
    if model_id:
        from sim.endurance import MODEL_ID, model_sha256, CORNERS
        order=["base", *(prefix+"_"+tag for tag in CORNERS for prefix in ("knuckle","wheel"))]
        if (model_id != MODEL_ID or receipt["protocol"] != "LW3" or poses["link_order"] != order or
                any(item.get("model_sha256") != model_sha256() for item in (receipt,mission,poses)) or
                not (poses["world_sha256"] == mission["world_sha256"] == files["world.sdf"])):
            raise ValueError("Unverified model-bound physical trajectory")
    archived = ET.parse(run / "world.sdf").find(".//model[@name='rover']")
    canonical = ET.fromstring(world_sdf(mission["profile"],model_id=model_id)).find(".//model[@name='rover']")
    if model_id and ET.canonicalize(ET.tostring(archived),strip_text=True) != ET.canonicalize(ET.tostring(canonical),strip_text=True):
        raise ValueError("Versioned rover geometry, joints or inertial identities differ")
    for link in poses["link_order"]:
        for component in ("pose", "inertial", "collision"):
            path = f"link[@name='{link}']/{component}"
            if [ET.canonicalize(ET.tostring(node), strip_text=True) for node in archived.findall(path)] != [
                ET.canonicalize(ET.tostring(node), strip_text=True) for node in canonical.findall(path)
            ]:
                raise ValueError(f"Recorded and canonical rover differ at {path}")
    src = Usd.Stage.Open(str(source_stage.resolve()))
    source_rover = src.GetPrimAtPath("/World/Rover")
    if (source_rover.GetAttribute("loadwise:profile").Get() != mission["profile"] or
            source_rover.GetAttribute("loadwise:modelId").Get() != model_id or
            (model_id and source_rover.GetAttribute("loadwise:modelSha256").Get() != model_sha256())):
        raise ValueError("The recorded rack and the visual model differ")
    if output.exists() or output.resolve() == source_stage.resolve():
        raise ValueError("Choose a new replay file")
    stage = Usd.Stage.CreateInMemory()
    stage.GetRootLayer().subLayerPaths = [str(source_stage.resolve())]
    UsdGeom.SetStageUpAxis(stage, UsdGeom.Tokens.z)
    UsdGeom.SetStageMetersPerUnit(stage, 1.0)
    stage.GetPrimAtPath("/World/Physics").SetActive(False)
    rover = stage.GetPrimAtPath("/World/Rover")
    UsdGeom.Xformable(rover).ClearXformOpOrder()
    world = stage.GetPrimAtPath("/World")
    world.CreateAttribute("loadwise:mode", Sdf.ValueTypeNames.String).Set("RECORDED REPLAY")
    world.CreateAttribute("loadwise:runId", Sdf.ValueTypeNames.String).Set(mission["run_id"])
    stage.SetDefaultPrim(world)
    # Physical motion is entirely captured. Playback must not run a new solver on these links.
    for prim in stage.Traverse():
        if prim.HasAPI(UsdPhysics.RigidBodyAPI):
            UsdPhysics.RigidBodyAPI(prim).CreateRigidBodyEnabledAttr(False)
        if prim.IsA(UsdPhysics.Joint):
            UsdPhysics.Joint(prim).CreateJointEnabledAttr(False)
    bay(stage)
    camera_ops = {}
    for name in (*VIEWS, *DYNAMIC_VIEWS):
        cam = UsdGeom.Camera.Define(stage, "/World/Cameras/" + name)
        op = cam.AddTransformOp()
        cam.CreateClippingRangeAttr(Gf.Vec2f(.025, 50))
        if name in VIEWS:
            eye, target, focal = VIEWS[name]
            point_camera(op, Gf.Vec3d(*eye), Gf.Vec3d(*target))
        else:
            _, focal = DYNAMIC_VIEWS[name]
        cam.CreateFocalLengthAttr(focal)
        camera_ops[name] = op
    transforms = []
    for name in poses["link_order"]:
        prim = stage.GetPrimAtPath("/World/Rover/" + name)
        if not prim:
            raise ValueError("Missing recorded link " + name)
        xf = UsdGeom.Xformable(prim)
        xf.ClearXformOpOrder()
        transforms.append((xf.AddTranslateOp(opSuffix="recorded"), xf.AddOrientOp(UsdGeom.XformOp.PrecisionDouble, "recorded")))
    frames = poses["frames"]
    selected = frames[::10]
    if selected[-1]["step"] != frames[-1]["step"]:
        selected.append(frames[-1])
    stage.SetTimeCodesPerSecond(1.0 / poses["physics_step_s"])
    stage.SetFramesPerSecond(50.0)
    stage.SetStartTimeCode(0)
    last, prev_rot = -1, {}
    samples = []
    for frame in selected:
        code = round(frame["time_s"] * stage.GetTimeCodesPerSecond())
        if code <= last or len(frame["poses"]) != len(transforms):
            raise ValueError("Invalid recorded time or link count")
        last = code
        for i, (pose, (translate, orient)) in enumerate(zip(frame["poses"], transforms)):
            if not all(map(math.isfinite, pose)) or abs(sum(q*q for q in pose[3:]) - 1) > 1e-6:
                raise ValueError("Invalid link pose")
            q = Gf.Quatd(pose[6], Gf.Vec3d(*pose[3:6]))
            if i in prev_rot and Gf.Dot(prev_rot[i], q) < 0:
                q = -q
            prev_rot[i] = q
            translate.Set(Gf.Vec3d(*pose[:3]), code)
            orient.Set(q, code)
        base = Gf.Vec3d(*frame["poses"][0][:3])
        for name, (offset, _) in DYNAMIC_VIEWS.items():
            point_camera(camera_ops[name], base + Gf.Vec3d(*offset), base + Gf.Vec3d(0,0,.42), code)
        samples.append((code, frame))
    stage.SetEndTimeCode(last)
    output.parent.mkdir(exist_ok=True, parents=True)
    if not stage.Flatten(addSourceFileComment=False).Export(str(output.resolve())):
        raise RuntimeError("Could not export recorded stage")
    loaded = Usd.Stage.Open(str(output.resolve()))
    max_position = max_angle = 0.0
    for code, frame in samples:
        cache = UsdGeom.XformCache(code)
        for name, pose in zip(poses["link_order"], frame["poses"]):
            matrix = cache.GetLocalToWorldTransform(loaded.GetPrimAtPath("/World/Rover/" + name))
            max_position = max(max_position, (matrix.ExtractTranslation() - Gf.Vec3d(*pose[:3])).GetLength())
            expected = Gf.Quatd(pose[6], Gf.Vec3d(*pose[3:6])).GetNormalized()
            observed = matrix.ExtractRotationQuat().GetNormalized()
            dot = min(1.0, abs(Gf.Dot(expected, observed)))
            max_angle = max(max_angle, 2.0 * math.acos(dot))
    if max_position > 1e-6 or max_angle > 1e-5:
        raise ValueError(f"World-pose reconstruction failed: {max_position} m, {max_angle} rad")
    return {"mode":"RECORDED REPLAY", "run_id":mission["run_id"], "profile":mission["profile"], "policy":mission["policy"],
            "pose_samples":len(samples), "link_count":len(transforms), "sampled_gazebo_dt_s":poses["physics_step_s"],
            "export_stride":10, "duration_sim_s":frames[-1]["time_s"], "camera_presets":list(camera_ops),
            "max_position_error_m":max_position, "max_angular_error_rad":max_angle, "source_files":files,
            "native_receipt_sha256":sha(run/"native.json"), "source_stage_sha256":sha(source_stage),
            "stage_sha256":sha(output), "generator_sha256":sha(Path(__file__)),
            **({"model_id":model_id,"model_sha256":model_sha256()} if model_id else {})}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", required=True, type=Path)
    parser.add_argument("--stage", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--report", required=True, type=Path)
    args = parser.parse_args()
    report = assemble(args.run, args.stage, args.out)
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2, allow_nan=False)+"\n", encoding="utf-8")
    print(f"{report['run_id']}: {report['pose_samples']} samples x {report['link_count']} links")
