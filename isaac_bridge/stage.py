"""Author the existing four-wheel SDF in OpenUSD for an optional Isaac Sim trial."""
import argparse
import math
from pathlib import Path
import xml.etree.ElementTree as ET

import numpy as np
from pxr import Gf, Sdf, Usd, UsdGeom, UsdLux, UsdPhysics, UsdShade

from sim.gazebo_world import world_sdf
from sim.parameters import SPEC


def vector(element, path, fallback=""):
    return tuple(map(float, element.findtext(path, fallback).split()))


def position(element):
    x, y, z, roll, pitch, yaw = vector(element, "pose", "0 0 0 0 0 0")
    if (roll, pitch, yaw) != (0, 0, 0):
        raise ValueError("Rotated SDF poses require an explicit frame conversion")
    return (x, y, z)


def mass_properties(prim, link):
    inertial = link.find("inertial")
    moment = inertial.find("inertia")
    xx, yy, zz, xy, xz, yz = (float(moment.findtext("i" + name))
                               for name in ("xx", "yy", "zz", "xy", "xz", "yz"))
    moments, axes = np.linalg.eigh([[xx, xy, xz], [xy, yy, yz], [xz, yz, zz]])
    if np.min(moments) <= 0:
        raise ValueError("Inertia must be positive definite")
    if np.linalg.det(axes) < 0:
        axes[:, 0] *= -1
    # Gf matrices act on row vectors. Each row is a principal axis in link space.
    rotation = Gf.Matrix3d(*axes.T.flatten().tolist()).ExtractRotation().GetQuat()
    api = UsdPhysics.MassAPI.Apply(prim)
    api.CreateMassAttr(float(inertial.findtext("mass")))
    api.CreateCenterOfMassAttr(Gf.Vec3f(*position(inertial)))
    api.CreateDiagonalInertiaAttr(Gf.Vec3f(*moments))
    api.CreatePrincipalAxesAttr(Gf.Quatf(rotation))


def box(stage, path, center, dimensions, color):
    geom = UsdGeom.Cube.Define(stage, path)
    geom.CreateSizeAttr(1.0)
    geom.AddTranslateOp().Set(Gf.Vec3d(*center))
    geom.AddScaleOp().Set(Gf.Vec3f(*dimensions))
    geom.CreateDisplayColorAttr([Gf.Vec3f(*color)])
    return geom


def collider(stage, parent, element, color, material):
    path = parent + "/" + element.attrib["name"]
    geom = element.find("geometry")
    pose = vector(element, "pose", "0 0 0 0 0 0")
    if geom.find("box") is not None:
        shape = box(stage, path, pose[:3], vector(geom, "box/size"), color)
        if any(pose[3:]):
            translate, scale = shape.GetOrderedXformOps()
            rotate = shape.AddRotateXYZOp()
            rotate.Set(Gf.Vec3f(*(math.degrees(a) for a in pose[3:])))
            shape.SetXformOpOrder([translate, rotate, scale])
    elif geom.find("cylinder") is not None:
        if not np.allclose(pose[3:], [math.pi/2, 0, 0], atol=1e-9, rtol=0.):
            raise ValueError(f"Expected an axle-aligned wheel cylinder at {path}")
        shape = UsdGeom.Cylinder.Define(stage, path)
        shape.CreateAxisAttr(UsdGeom.Tokens.y)
        shape.CreateHeightAttr(float(geom.findtext("cylinder/length")))
        shape.CreateRadiusAttr(float(geom.findtext("cylinder/radius")))
        shape.AddTranslateOp().Set(Gf.Vec3d(*pose[:3]))
        shape.CreatePurposeAttr(UsdGeom.Tokens.guide)
    elif geom.find("sphere") is not None:
        shape = UsdGeom.Sphere.Define(stage, path)
        shape.CreateRadiusAttr(float(geom.findtext("sphere/radius")))
        shape.AddTranslateOp().Set(Gf.Vec3d(*position(element)))
        shape.CreatePurposeAttr(UsdGeom.Tokens.guide)
    else:
        raise ValueError(f"Unsupported collision geometry at {path}")
    UsdPhysics.CollisionAPI.Apply(shape.GetPrim())
    UsdShade.MaterialBindingAPI.Apply(shape.GetPrim()).Bind(material, materialPurpose="physics")


def visual_mounts(stage, profile):
    """Lightweight original shell details, outside the validated collision and mass model."""
    base = "/World/Rover/base"
    steel = (0.22, 0.25, 0.26)
    accent = (0.92, 0.41, 0.055)
    for side, sign in (("L", 1), ("R", -1)):
        box(stage, base + "/Rail" + side, (0, sign * 0.198, 0.207), (0.52, 0.008, 0.019), accent)
    box(stage, base + "/Scanner", (0.27, 0.0, 0.27), (0.065, 0.15, 0.035), (0.045, 0.06, 0.065))
    box(stage, base + "/ScannerWindow", (0.304, 0, 0.270), (0.003, 0.121, 0.011), (0.11, 0.48, 0.55))
    cargo = SPEC["profiles"][profile]
    if cargo is None:
        return
    deck_top = SPEC["base"]["center_m"][2] + 0.5 * SPEC["base"]["dimensions_m"][2]
    cargo_floor = cargo[2] - 0.5 * SPEC["payload"]["dimensions_m"][2]
    span = cargo_floor - deck_top
    for side, sign in (("L", 1), ("R", -1)):
        y = cargo[1] + sign * 0.070
        if span > 0.005:
            for end, x in (("Front", 0.128), ("Rear", -0.128)):
                box(stage, base + "/Upright" + side + end, (x, y, deck_top + span/2),
                    (0.019, 0.019, span), steel)
        box(stage, base + "/CrateBand" + side, (cargo[0], y, cargo[2] + 0.0805),
            (0.365, 0.021, 0.002), (0.15, 0.13, 0.11))


def build_stage(profile, path, model_id=None):
    spec = SPEC
    if model_id == "endurance-v2":
        from sim.endurance import SPEC as spec, model_sha256
    sdf = ET.fromstring(world_sdf(profile, model_id=model_id))
    model = sdf.find(".//model[@name='rover']")
    stage = Usd.Stage.CreateInMemory()
    stage.SetTimeCodesPerSecond(1000.0)
    stage.SetStartTimeCode(0.0)
    stage.SetEndTimeCode(5000.0)
    stage.SetFramesPerSecond(60.0)
    UsdGeom.SetStageUpAxis(stage, UsdGeom.Tokens.z)
    UsdGeom.SetStageMetersPerUnit(stage, 1.0)
    UsdPhysics.SetStageKilogramsPerUnit(stage, 1.0)
    world = UsdGeom.Xform.Define(stage, "/World")
    stage.SetDefaultPrim(world.GetPrim())
    scene = UsdPhysics.Scene.Define(stage, "/World/Physics")
    scene.CreateGravityDirectionAttr(Gf.Vec3f(0, 0, -1))
    scene.CreateGravityMagnitudeAttr(spec["gravity_mps2"])
    # Author the installed Isaac 6.2 PhysX schema by name as well as standard
    # UsdPhysics, so a GUI-opened stage inherits the tested 2 ms defaults.
    scene.GetPrim().AddAppliedSchema("PhysxSceneAPI")
    scene.GetPrim().CreateAttribute("physxScene:timeStepsPerSecond", Sdf.ValueTypeNames.Int,
                                    custom=False).Set(1000 if model_id else 500)
    material = UsdShade.Material.Define(stage, "/World/ContactMaterial")
    contact = UsdPhysics.MaterialAPI.Apply(material.GetPrim())
    contact.CreateStaticFrictionAttr(spec["friction_mu"])
    contact.CreateDynamicFrictionAttr(spec["friction_mu"])
    contact.CreateRestitutionAttr(0.0)
    ground = sdf.find(".//model[@name='ground']/link/collision")
    collider(stage, "/World", ground, (0.12, 0.15, 0.17), material)
    rover = UsdGeom.Xform.Define(stage, "/World/Rover")
    rover.AddTranslateOp().Set(Gf.Vec3d(*position(model)))
    rover.GetPrim().CreateAttribute("loadwise:profile", Sdf.ValueTypeNames.String,
                                    custom=True).Set(profile)
    if model_id:
        rover.GetPrim().CreateAttribute("loadwise:modelId", Sdf.ValueTypeNames.String).Set(model_id)
        rover.GetPrim().CreateAttribute("loadwise:modelSha256", Sdf.ValueTypeNames.String).Set(model_sha256())
    origin = {}
    for link in model.findall("link"):
        name = link.attrib["name"]
        link_path = "/World/Rover/" + name
        frame = UsdGeom.Xform.Define(stage, link_path)
        origin[name] = np.array(position(link))
        frame.AddTranslateOp().Set(Gf.Vec3d(*origin[name]))
        UsdPhysics.RigidBodyAPI.Apply(frame.GetPrim())
        if name == "base":
            UsdPhysics.ArticulationRootAPI.Apply(frame.GetPrim())
            frame.GetPrim().AddAppliedSchema("PhysxArticulationAPI")
            frame.GetPrim().CreateAttribute("physxArticulation:enabledSelfCollisions", Sdf.ValueTypeNames.Bool,
                                            custom=False).Set(False)
        mass_properties(frame.GetPrim(), link)
        for element in link.findall("collision"):
            color = (0.83, 0.35, 0.065) if element.attrib["name"] == "cargo" else (0.095, 0.12, 0.14)
            collider(stage, link_path, element, color, material)
        if name.startswith("wheel_"):
            tire = UsdGeom.Cylinder.Define(stage, link_path + "/Tread")
            tire.CreateAxisAttr(UsdGeom.Tokens.y)
            tire.CreateHeightAttr(spec.get("wheel_width_m",0.047))
            tire.CreateRadiusAttr(spec["wheel_radius_m"])
            tire.CreateDisplayColorAttr([Gf.Vec3f(0.03, 0.034, 0.034)])
            hub = UsdGeom.Cylinder.Define(stage, link_path + "/Hub")
            hub.CreateAxisAttr(UsdGeom.Tokens.y)
            hub.CreateHeightAttr(spec.get("wheel_width_m",0.047)+.002 if model_id else .049)
            hub.CreateRadiusAttr(0.034)
            hub.CreateDisplayColorAttr([Gf.Vec3f(0.26, 0.29, 0.29)])
    if model_id is None:
        visual_mounts(stage, profile)

    for joint in model.findall("joint"):
        joint_name = joint.attrib["name"]
        axis = {(0, 1, 0): "Y", (0, 0, 1): "Z"}[vector(joint, "axis/xyz")]
        parent, child = joint.findtext("parent"), joint.findtext("child")
        pivot = UsdPhysics.RevoluteJoint.Define(stage, "/World/Rover/" + joint_name)
        pivot.CreateBody0Rel().SetTargets(["/World/Rover/" + parent])
        pivot.CreateBody1Rel().SetTargets(["/World/Rover/" + child])
        pivot.CreateLocalPos0Attr(Gf.Vec3f(*(origin[child] - origin[parent])))
        pivot.CreateLocalPos1Attr(Gf.Vec3f(0))
        pivot.CreateAxisAttr(axis)
        drive = UsdPhysics.DriveAPI.Apply(pivot.GetPrim(), "angular")
        drive.CreateTypeAttr("force")
        if joint_name.startswith("steer_"):
            for attr, bound in [(pivot.CreateLowerLimitAttr, "lower"), (pivot.CreateUpperLimitAttr, "upper")]:
                attr(math.degrees(float(joint.findtext("axis/limit/" + bound))))
            # USD angular drive gains are per degree. Gazebo's v2 servo uses radians.
            drive.CreateStiffnessAttr(math.radians(spec["steer_kp_nm_rad"]) if model_id else 0.6)
            drive.CreateDampingAttr(math.radians(spec["steer_kd_nm_s_rad"]) if model_id else 0.02)
            drive.CreateMaxForceAttr(spec.get("steer_effort_nm",2.0))
            drive.CreateTargetPositionAttr(0.0)
            if model_id:
                pivot.GetPrim().AddAppliedSchema("PhysxJointAPI")
                pivot.GetPrim().CreateAttribute("physxJoint:maxJointVelocity",Sdf.ValueTypeNames.Float,
                                                 custom=False).Set(math.degrees(spec["steer_rate_rad_s"]))
        else:
            drive.CreateStiffnessAttr(0.0)
            # The runtime supplies bounded wheel torque. A velocity drive would
            # otherwise introduce a second source of braking effort.
            drive.CreateDampingAttr(0.0)
            force = max(spec["drive_force_n"],spec["brake_force_n"]) if model_id else spec["drive_force_n"]
            drive.CreateMaxForceAttr(force * spec["wheel_radius_m"] / 4)
            drive.CreateTargetVelocityAttr(0.0)

    # Original guide markings are render geometry only, outside the contact model.
    for side in (-1, 1):
        box(stage, "/World/Stripe" + ("Left" if side > 0 else "Right"),
            (2.5, side * 0.72, 0.001), (7.0, 0.025, 0.001), (0.71, 0.56, 0.17))
    light = UsdLux.DomeLight.Define(stage, "/World/Fill")
    light.CreateIntensityAttr(550.0)
    sun = UsdLux.DistantLight.Define(stage, "/World/Key")
    sun.CreateIntensityAttr(1600.0)
    sun.AddRotateXYZOp().Set(Gf.Vec3f(30, -33, -15))
    camera = UsdGeom.Camera.Define(stage, "/World/Inspection")
    transform = Gf.Matrix4d().SetLookAt(Gf.Vec3d(1.6, -2.0, 1.35),
                                          Gf.Vec3d(0.05, 0, 0.40), Gf.Vec3d(0, 0, 1))
    camera.AddTransformOp().Set(transform.GetInverse())
    camera.CreateFocalLengthAttr(36.0)
    camera.CreateClippingRangeAttr(Gf.Vec2f(0.01, 100.0))
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if not stage.GetRootLayer().Export(str(path.resolve())):
        raise OSError(f"Could not export stage to {path}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=SPEC["profiles"], required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--model", choices=("endurance-v2",))
    args = parser.parse_args()
    build_stage(args.profile, args.out, model_id=args.model)
