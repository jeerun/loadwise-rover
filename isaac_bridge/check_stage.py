"""Reopen generated stages and verify rigid-body assembly before running PhysX."""
import argparse
import hashlib
import json
import platform
from pathlib import Path
from importlib.metadata import version

import numpy as np
from pxr import Gf, Usd, UsdGeom, UsdPhysics, UsdShade

from isaac_bridge.stage import build_stage
from sim.parameters import SPEC, parameters


def verify(stage_path, profile):
    stage = Usd.Stage.Open(str(stage_path.resolve()))
    expected = parameters(profile)
    if UsdGeom.GetStageUpAxis(stage) != "Z" or UsdGeom.GetStageMetersPerUnit(stage) != 1.0:
        raise ValueError("Expected SI, Z-up coordinates")
    if UsdPhysics.GetStageKilogramsPerUnit(stage) != 1.0:
        raise ValueError("Expected kilograms")
    rover = stage.GetPrimAtPath("/World/Rover")
    if (rover.GetChild("base").GetAttribute("physxArticulation:enabledSelfCollisions").Get() is not False or
            stage.GetPrimAtPath("/World/Physics").GetAttribute("physxScene:timeStepsPerSecond").Get() != 500):
        raise ValueError("Missing the tested Isaac contact filtering and 2 ms scene defaults")
    cache = UsdGeom.XformCache()
    root_pos = np.array(cache.GetLocalToWorldTransform(rover).ExtractTranslation())
    parts = []
    wheels = {}
    for prim in rover.GetChildren():
        if not prim.HasAPI(UsdPhysics.RigidBodyAPI):
            continue
        properties = UsdPhysics.MassAPI(prim)
        mass = properties.GetMassAttr().Get()
        transform = cache.GetLocalToWorldTransform(prim)
        center_m = np.array(transform.Transform(Gf.Vec3d(properties.GetCenterOfMassAttr().Get()))) - root_pos
        principal = np.array(properties.GetDiagonalInertiaAttr().Get())
        if mass <= 0 or np.min(principal) <= 0:
            raise ValueError(f"Non-positive mass/inertia at {prim.GetPath()}")
        rotation = np.array(Gf.Matrix3d(Gf.Quatd(properties.GetPrincipalAxesAttr().Get())))
        rotation = rotation @ np.array(transform.ExtractRotationMatrix())
        parts.append((mass, center_m, rotation.T @ np.diag(principal) @ rotation))
        if prim.GetName().startswith("wheel_"):
            tire = prim.GetChild("tire")
            if not tire.HasAPI(UsdPhysics.CollisionAPI) or not tire.IsA(UsdGeom.Sphere):
                raise ValueError(f"Missing tire collider at {prim.GetPath()}")
            material, _ = UsdShade.MaterialBindingAPI(tire).ComputeBoundMaterial("physics")
            np.testing.assert_allclose(UsdPhysics.MaterialAPI(material.GetPrim()).GetDynamicFrictionAttr().Get(),
                                       expected["friction_mu"], atol=1e-6, rtol=0)
            contact = np.array(transform.ExtractTranslation()) - root_pos
            radius = UsdGeom.Sphere(tire).GetRadiusAttr().Get()
            np.testing.assert_allclose(radius, SPEC["wheel_radius_m"], rtol=0, atol=1e-6)
            contact[2] -= radius
            wheels[prim.GetName()] = contact.tolist()
    mass = sum(part[0] for part in parts)
    com = sum(m * c for m, c, _ in parts) / mass
    summed = np.zeros((3, 3))
    for m, center, tensor in parts:
        r = center - com
        summed += tensor + m * ((r @ r) * np.eye(3) - np.outer(r, r))
    if len(parts) != 9 or len(wheels) != 4:
        raise ValueError(f"Unexpected rigid parts or tires in {stage_path}")
    tolerance = dict(rtol=0, atol=2e-6)  # USD mass/axes/diagonal inertia use float32.
    np.testing.assert_allclose(mass, expected["mass_kg"], **tolerance)
    np.testing.assert_allclose(com, expected["com_m"], **tolerance)
    np.testing.assert_allclose(summed, expected["inertia_kg_m2"], **tolerance)
    hx, hy = expected["support_half_m"]
    for corner, support in {"fl": (hx, hy), "fr": (hx, -hy), "rl": (-hx, hy), "rr": (-hx, -hy)}.items():
        np.testing.assert_allclose(wheels["wheel_" + corner], [*support, 0], **tolerance)
        for kind, axis, parent, child in (("spin", "Y", "knuckle_" + corner, "wheel_" + corner),
                                          ("steer", "Z", "base", "knuckle_" + corner)):
            joint = UsdPhysics.RevoluteJoint(rover.GetChild(kind + "_" + corner))
            if joint.GetAxisAttr().Get() != axis:
                raise ValueError(f"Wrong {kind} axis at {corner}")
            for rel, body in ((joint.GetBody0Rel(), parent), (joint.GetBody1Rel(), child)):
                if list(map(str, rel.GetTargets())) != ["/World/Rover/" + body]:
                    raise ValueError(f"Incorrect {kind} joint linkage at {corner}")
            if kind == "spin":
                drive = UsdPhysics.DriveAPI.Get(joint.GetPrim(), "angular")
                cap = drive.GetMaxForceAttr().Get()
                np.testing.assert_allclose(cap, expected["drive_force_n"] * SPEC["wheel_radius_m"] / 4, **tolerance)
    return {"profile": profile, "mass_kg": mass, "com_m": com.tolist(),
            "aggregate_inertia_kg_m2": summed.tolist(), "tire_supports_in_model_frame_m": wheels,
            "body_count": len(parts), "verified_revolute_joints": 8,
            "stage_sha256": hashlib.sha256(stage_path.read_bytes()).hexdigest()}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", required=True, type=Path)
    parser.add_argument("--report", required=True, type=Path)
    args = parser.parse_args()
    outcomes = []
    for name in SPEC["profiles"]:
        path = args.out_dir / (name + ".usda")
        build_stage(name, path)
        outcomes.append(verify(path, name))
    repo = Path(__file__).resolve().parents[1]
    sources = ("sim/profiles.json", "sim/parameters.py", "sim/gazebo_world.py",
               "isaac_bridge/stage.py", "isaac_bridge/check_stage.py")
    result = {"status": "PASS", "mode": "OpenUSD composition on host",
              "python": platform.python_version(), "openusd": version("usd-core"), "numpy": version("numpy"),
              "units": "m, kg, kg m^2", "absolute_tolerance": 2e-6, "profiles": outcomes,
              "sources_sha256": {f: hashlib.sha256((repo / f).read_bytes()).hexdigest() for f in sources}}
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(f"PASS: {len(outcomes)} profiles, 9 rigid bodies and 8 wheel joints per profile")
