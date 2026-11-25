"""Register both optical four-wheel assemblies against the native encounter's pose history."""
import argparse
import json
import math
import tempfile
from pathlib import Path

import numpy as np
from pxr import Gf, Usd, UsdGeom, UsdShade

from isaac_bridge.capture_factory_pass import load_pass
from isaac_bridge.endurance_vehicle import LINKS, stage_for_profile
from isaac_bridge.product_motion import rigid
from isaac_bridge.working_hall_vehicles import ROOT, finish_carrier
from sim.endurance import CORNERS, SPEC, parts


def require(condition, description):
    if not condition:
        raise ValueError(description)


def points(mesh):
    return np.asarray(mesh.GetPointsAttr().Get(), dtype=np.float64)


def check():
    trial, native, _, frames, _, encounter, _ = load_pass(ROOT / "results/endurance-v2/traffic/rolling-pass")
    profile = trial["profile"]
    sampled = [frames[i] for i in sorted({0, 272, 285, encounter, len(frames)-1})]
    source = stage_for_profile(profile)
    receipt = {"run_id":trial["run_id"], "guest":native["guest_identity"]["system"],
               "profile":profile, "source_sequences":[f["seq"] for f in sampled], "carriers":{}}
    with tempfile.TemporaryDirectory() as directory:
        file = Path(directory) / "original.usdc"
        source.GetRootLayer().Export(str(file))
        stage = Usd.Stage.CreateInMemory()
        for identity in ("a", "b"):
            root = "/World/Cell/Carrier_" + identity
            UsdGeom.Xform.Define(stage, root).GetPrim().GetReferences().AddReference(str(file), "/World")
            info = finish_carrier(stage, root, profile, identity, ROOT / "assets")
            rover = root + "/Rover/"
            def mesh(path):
                return UsdGeom.Mesh.Get(stage, rover + path)
            physical = {part["name"]:part for part in parts(profile)}
            tray = physical["tray"]
            require(info["cargo_mass_kg"] == physical["cargo"]["mass_kg"], "Incorrect payload")
            for x,y,z in info["restraint_anchors_m"]:
                require(all(abs(v-c)+edge <= size/2 for v,c,edge,size in
                        zip((x,y),tray["center_m"],(.022,.016),tray["dimensions_m"])), "Anchor overhang")
                require(abs(z-tray["center_m"][2]-tray["dimensions_m"][2]/2)<1e-8, "Anchor off deck")
            for i in range(2):
                lettering=points(mesh(f"base/FactoryService/FleetStencil{i}"))
                require(min(lettering[:,0])>-.1605 and max(lettering[:,0])<-.0915, "Fleet number off plate")
                require(all(mesh(f"base/FactoryService/CaseData{i}/Row{j}") for j in range(3)), "Missing three-line case plate")
            worst_transform = 0.; worst_rolling_gap = 0.
            wheels = {}
            for tag in CORNERS:
                wheel = mesh(f"wheel_{tag}/FactoryDrive/CrownedTire")
                tread = points(wheel)
                radii = np.hypot(tread[:,0], tread[:,2])
                require(abs(radii.max()-SPEC["wheel_radius_m"])<1e-7 and
                        abs(np.ptp(tread[:,1])-SPEC["wheel_width_m"])<1e-7, "Tyre size changed")
                require(np.allclose(np.linalg.norm(wheel.GetNormalsAttr().Get(),axis=1),1.,atol=1e-6), "Damaged normals")
                require(len(UsdGeom.PrimvarsAPI(wheel).GetPrimvar("st").Get())==len(wheel.GetFaceVertexIndicesAttr().Get()),
                        "Missing metric tread UVs")
                bound = UsdShade.MaterialBindingAPI(wheel).ComputeBoundMaterial()[0]
                normal_map = UsdShade.Shader.Get(stage,bound.GetPath().AppendChild("MappedSurfaceNormal"))
                require(normal_map.GetInput("file").Get().resolvedPath, "Missing normal texture")
                arc = points(mesh(f"knuckle_{tag}/FactoryGuard/FormedCrown"))
                gap = np.hypot(arc[:,0],arc[:,2]).min() - radii.max()
                require(gap >= .008-1e-7, "Guard enters wheel envelope")
                wheels["wheel_"+tag]=tread
            for row in sampled:
                for name, pose in zip(LINKS, row["poses_"+identity], strict=True):
                    xf=UsdGeom.Xformable(stage.GetPrimAtPath(rover+name))
                    translate, rotate=xf.GetOrderedXformOps()
                    translate.Set(Gf.Vec3d(*pose[:3]))
                    rotate.Set(Gf.Quatd(pose[6], Gf.Vec3d(*pose[3:6])))
                    local=rigid(pose)
                    readback=np.asarray(xf.ComputeLocalToWorldTransform(Usd.TimeCode.Default()))
                    worst_transform=max(worst_transform,float(np.max(np.abs(readback-local))))
                    if name in wheels:
                        floor=np.min(wheels[name]@readback[:3,2]+readback[3,2])
                        cylinder_floor=pose[2]-SPEC["wheel_radius_m"]*math.hypot(local[0,2],local[2,2])-SPEC["wheel_width_m"]*.5*abs(local[1,2])
                        worst_rolling_gap=max(worst_rolling_gap,abs(float(floor-cylinder_floor)))
            require(worst_transform<1e-7 and worst_rolling_gap<.0025, "Wheel registration changed in motion")
            receipt["carriers"][identity]={**info,"maximum_pose_matrix_error":worst_transform,
                                           "maximum_floor_envelope_difference_m":worst_rolling_gap}
    return receipt


if __name__ == "__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--output",type=Path,help="Optional optical test receipt")
    args=cli.parse_args()
    result=check()
    if args.output:
        args.output.parent.mkdir(parents=True,exist_ok=True)
        args.output.write_text(json.dumps(result,indent=2)+"\n",encoding="utf8",newline="\n")
    for k,carrier in result["carriers"].items():
        print(k,carrier["added_meshes"],"meshes;",carrier["maximum_floor_envelope_difference_m"],"m maximum tread envelope difference")
