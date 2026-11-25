"""Optical registration for the intact Shipping F shelf and its loose fork-entry pallet."""
from collections import Counter
from pathlib import Path

from isaac_bridge.capture_shipping_stock import SITE
from isaac_bridge.capture_square_factory import read, require
from isaac_bridge.shipping_pick_optics import box_parts


ROOT = Path(__file__).resolve().parents[1]
PALLET_LENS = dict(eye_offset_m=[-1.32, -1.85, 1.57], aim_offset_m=[0, .58, .49],
                   focal_mm=28., aperture_mm=36.)


def position_bench(hall, sdf):
    fixture = next(f for f in read(SITE)["fixtures"] if f["id"] == "f_manifest")
    old_x, old_y = fixture["center_xy_m"]
    w, d, h = fixture["size_m"]
    pose = list(map(float, sdf.findtext("world/model[@name='f_manifest']/pose").split()))
    require(pose[2:] == [0., 0., 0., 0.], "Unexpected manifest table rotation or height")
    counts = Counter()
    for group, _, material, matrix in hall["instances"]:
        x, y, z = matrix[12:15]
        if group == "hall" and abs(x-old_x) <= w/2+.001 and abs(y-old_y) <= d/2+.001 and 0. < z <= h:
            name = hall["materials"][material]["name"]
            counts[name] += 1
            matrix[12] += pose[0] - old_x
            matrix[13] += pose[1] - old_y
    require(counts == {"Shipping / timber": 1, "Shipping / frame": 4, "Shipping / sill": 4,
                       "Shipping / enamel": 2}, "Moved objects exceed the surveyed table assembly")


def dress_pallet(stage, sdf, links):
    import numpy as np
    from pxr import Sdf, UsdGeom, UsdShade, Vt
    from isaac_bridge.factory_studio_finishes import texture_input
    from isaac_bridge.finish import material, shell

    require(set(links) == {"load"}, "Expected a single dynamic pallet link")
    wood = material(stage, "PalletPlywood", (.44, .29, .16), .71)
    shader = UsdShade.Shader.Get(stage, wood.GetPath().AppendChild("Surface"))
    texture_input(stage, wood, shader, "diffuseColor", ROOT/"assets/factory-optics/plywood_diff_1k.jpg", True)
    parts = list(box_parts(sdf, "pallet", "load"))
    require(len(parts) >= 3, "Missing pallet deck or runners")
    for i, (name, center, size) in enumerate(parts):
        path = links["load"] + "/" + name
        shell(stage, path, center, size, .0018, wood)
        mesh = UsdGeom.Mesh.Get(stage, path)
        points = np.asarray(mesh.GetPointsAttr().Get())
        indices = np.asarray(mesh.GetFaceVertexIndicesAttr().Get())
        offset, uv = 0, []
        for count in mesh.GetFaceVertexCountsAttr().Get():
            face = points[indices[offset:offset+count]]
            offset += count
            normal = np.cross(face[1]-face[0], face[2]-face[0])
            if abs(normal[2]) >= max(abs(normal[0]), abs(normal[1])):
                axes = (1, 0) if size[1] > size[0] else (0, 1)
            else:
                axes = (1, 2) if abs(normal[0]) > abs(normal[1]) else (0, 2)
            uv.extend((face[:,axes]/.78 + [i*.229, i*.137]).tolist())
        st = UsdGeom.PrimvarsAPI(mesh).CreatePrimvar("st", Sdf.ValueTypeNames.TexCoord2fArray,
                                                      UsdGeom.Tokens.faceVarying)
        st.Set(Vt.Vec2fArray(uv))
