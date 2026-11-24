"""Bake the original warehouse and four-wheel industrial USD appearance for offline WebGL replay.

Run with OpenUSD and NumPy. The uncompressed fields are documented in vehicle["frame"].
The renderer supplies the experiment poses; this library contains only local geometry.
"""
import base64
import gzip
import hashlib
import json
import math
from pathlib import Path
import sys
import tempfile

import numpy as np
from pxr import Gf, Sdf, Usd, UsdGeom, UsdShade

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from isaac_bridge.finish import BASE, apply_finish
from isaac_bridge.industrial_gallery import floor_and_marks, textures
from isaac_bridge.industrial_racks import FINISHES, apply_environment
from isaac_bridge.industrial_vehicle import apply_vehicle
from isaac_bridge.render_replay import finish_surfaces
from isaac_bridge.replay_stage import bay
from isaac_bridge.stage import build_stage, box
from sim.parameters import SPEC


ASSET = ROOT / "operator_ui/static/studio-assets.json.gz"
CACHE = ROOT / "build/industrial-textures"
TEXTURES = ("epoxy-srgb", "epoxy-roughness", "epoxy-normal", "plate", "consignment")
CORNERS = ("fl", "fr", "rl", "rr")
LINKS = ["base", *("knuckle_" + c for c in CORNERS), *("wheel_" + c for c in CORNERS)]
# Empty calibration uses the same finished chassis. These names come from the
# transit case, its removable rack, and its shipping decal in the USD photograph.
PAYLOAD = ("cargo", "TransitCase", "CaseGasket", "CaseLid", "RackLip", "CargoRib",
           "CrateBand", "Upright", "Latch", "RackDiagonal", "CaseFlute", "FootBracket",
           "LidScrew", "ShippingLabel")
SOURCES = ("sim/profiles.json", "sim/parameters.py", "sim/gazebo_world.py", "isaac_bridge/stage.py",
           "isaac_bridge/finish.py", "isaac_bridge/render_replay.py", "isaac_bridge/industrial_vehicle.py",
           "isaac_bridge/industrial_gallery.py", "isaac_bridge/industrial_racks.py",
           "operator_ui/export_studio_assets.py")


def digest(blob):
    return hashlib.sha256(blob).hexdigest()


def packed(obj):
    return json.dumps(obj, separators=(",", ":"), allow_nan=False).encode()


def warehouse():
    stage = Usd.Stage.CreateInMemory()
    apply_environment(stage)
    buckets = {}
    for prim in stage.Traverse():
        if not prim.IsA(UsdGeom.PointInstancer):
            continue
        inst = UsdGeom.PointInstancer(prim)
        types = [p.name.removeprefix("Part") for p in inst.GetPrototypesRel().GetTargets()]
        for idx, xyz, size, q in zip(inst.GetProtoIndicesAttr().Get(), inst.GetPositionsAttr().Get(),
                                     inst.GetScalesAttr().Get(), inst.GetOrientationsAttr().Get(), strict=True):
            row = [*xyz, *size, *q.GetImaginary(), q.GetReal()]
            buckets.setdefault(types[idx], []).append([round(v, 5) for v in row])
    if sum(map(len, buckets.values())) < 4000:
        raise ValueError("Incomplete original warehouse")
    return buckets


def texture_images():
    # The exact photographed atlas is already shipped in a fresh clone. Reuse its
    # embedded image bytes on machines without the author's installed lettering font.
    if all((CACHE / (key + ".png")).is_file() for key in TEXTURES):
        blobs = {key: (CACHE / (key + ".png")).read_bytes() for key in TEXTURES}
    elif ASSET.exists():
        embedded = json.loads(gzip.decompress(ASSET.read_bytes()))["textures"]
        blobs = {key: base64.b64decode(embedded[key].split(",", 1)[1], validate=True) for key in TEXTURES}
    else:
        textures(CACHE)
        blobs = {key: (CACHE / (key + ".png")).read_bytes() for key in TEXTURES}
    photographed = json.loads((ROOT / "results/replay-cameras/industrial/gallery.json").read_bytes())["texture_sha256"]
    for key, value in blobs.items():
        if digest(value) != photographed[key + ".png"]:
            raise ValueError(f"{key} differs from the recorded industrial gallery atlas")
    return {key: "data:image/png;base64," + base64.b64encode(value).decode() for key, value in blobs.items()}


def optical_stage(profile, directory):
    path = directory / (profile + ".usda")
    build_stage(profile, path)
    stage = Usd.Stage.Open(str(path))
    stage.SetEditTarget(stage.GetSessionLayer())
    stage.GetPrimAtPath("/World/Physics").SetActive(False)
    stage.GetPrimAtPath("/World").CreateAttribute("loadwise:mode", Sdf.ValueTypeNames.String).Set("RECORDED REPLAY")
    for cam in ("Overview", "Turn", "Stop", "Follow", "Inspection"):
        UsdGeom.Camera.Define(stage, "/World/Cameras/" + cam)
    bay(stage)
    if profile == "empty":
        # These original visual dressing utilities expect a cargo reference.
        # The probe only supplies them a frame; all of its descendants and all
        # temporary case parts are excluded from the exported empty calibration.
        box(stage, BASE + "/cargo", SPEC["profiles"]["low_centered"], SPEC["payload"]["dimensions_m"], (.2, .2, .2))
    finish_surfaces(stage)
    apply_finish(stage)
    apply_vehicle(stage, "low_centered" if profile == "empty" else profile)
    floor_and_marks(stage, CACHE, profile)
    if profile == "raised_centered":
        # The photographed rack-lip/rib overlays were authored on the offset case.
        shift = SPEC["profiles"][profile][1] - SPEC["profiles"]["raised_offset"][1]
        for name in ("RackLip0", "RackLip1", "CargoRib0", "CargoRib1", "CargoRib2", "CargoRib3"):
            attr = stage.GetPrimAtPath(BASE + "/" + name).GetAttribute("xformOp:translate")
            attr.Set(attr.Get() + Gf.Vec3d(0, shift, 0))
    return stage


def take_material(prim, materials):
    mat, _ = UsdShade.MaterialBindingAPI(prim).ComputeBoundMaterial()
    if not mat:
        raise ValueError(f"Visible part without optical material: {prim.GetPath()}")
    name = str(mat.GetPath()).removeprefix("/World/").replace("/", "_")
    if name in materials:
        return name
    shader = mat.ComputeSurfaceSource()[0]

    def field(key, default):
        channel = shader.GetInput(key)
        return channel.Get() if channel and channel.Get() is not None else default

    diffuse = shader.GetInput("diffuseColor")
    image = None
    if diffuse.HasConnectedSource():
        texture = UsdShade.Shader(diffuse.GetConnectedSource()[0].GetPrim())
        image = Path(texture.GetInput("file").Get().path).stem
        if image not in TEXTURES:
            raise ValueError(f"Unknown authored texture: {image}")
    color = [1., 1., 1.] if image else list(field("diffuseColor", (.18, .18, .18)))
    materials[name] = dict(color=[round(x, 6) for x in color], metalness=round(field("metallic", 0.), 5),
                           roughness=round(field("roughness", .5), 5),
                           emissive=[round(x, 6) for x in field("emissiveColor", (0., 0., 0.))],
                           map=image, doubleSided=True)
    return name


def usd_topology(prim):
    """Return point positions, polygon index lists, and optional vertex normals/UVs."""
    if prim.IsA(UsdGeom.Mesh):
        mesh = UsdGeom.Mesh(prim)
        indices = np.asarray(mesh.GetFaceVertexIndicesAttr().Get(), dtype=np.int32)
        counts = np.asarray(mesh.GetFaceVertexCountsAttr().Get(), dtype=np.int32)
        normals = mesh.GetNormalsAttr().Get()
        uv = UsdGeom.PrimvarsAPI(prim).GetPrimvar("st")
        if normals and mesh.GetNormalsInterpolation() != "vertex":
            raise ValueError(f"Unexpected normals interpolation on {prim.GetPath()}")
        if uv and uv.GetInterpolation() != "vertex":
            raise ValueError(f"Unexpected UV interpolation on {prim.GetPath()}")
        polys = np.split(indices, counts.cumsum()[:-1])
        if mesh.GetOrientationAttr().Get() == "leftHanded":
            polys = [face[::-1] for face in polys]
        return np.asarray(mesh.GetPointsAttr().Get()), polys, normals, uv.ComputeFlattened() if uv else None
    if prim.IsA(UsdGeom.Cube):
        half = UsdGeom.Cube(prim).GetSizeAttr().Get() / 2
        points = np.asarray([[-1,-1,-1], [1,-1,-1], [1,1,-1], [-1,1,-1],
                             [-1,-1,1], [1,-1,1], [1,1,1], [-1,1,1]]) * half
        faces = [[3,2,1,0], [4,5,6,7], [0,1,5,4], [1,2,6,5], [2,3,7,6], [3,0,4,7]]
        return points, [np.array(face) for face in faces], None, None
    if prim.IsA(UsdGeom.Cylinder):
        cylinder = UsdGeom.Cylinder(prim)
        n = 48
        angles = np.arange(n) * (2 * math.pi / n)
        xy = np.column_stack((np.cos(angles), np.sin(angles)))
        r, h = cylinder.GetRadiusAttr().Get(), cylinder.GetHeightAttr().Get()/2
        # Split side and caps to keep smooth sidewall normals and flat cap normals.
        points = np.vstack([np.column_stack((r*xy, np.full(n,z))) for z in (-h,h,-h,h)])
        radial = np.column_stack((xy,np.zeros(n)))
        normals = np.vstack((radial, radial, np.tile((0,0,-1),(n,1)),np.tile((0,0,1),(n,1))))
        axis = {"X":[2,0,1], "Y":[1,2,0], "Z":[0,1,2]}[cylinder.GetAxisAttr().Get()]
        faces = [[i,(i+1)%n,(i+1)%n+n,i+n] for i in range(n)]
        faces.extend([list(reversed(range(2*n,3*n))),list(range(3*n,4*n))])
        return points[:,axis], [np.array(face) for face in faces], normals[:,axis], None
    raise ValueError(f"Unrecognized visible surface {prim.GetTypeName()} at {prim.GetPath()}")


def append_surface(prim, matrix, buckets, material):
    points, faces, normals, uv = usd_topology(prim)
    linear = matrix[:3, :3]
    points = np.asarray(points) @ linear + matrix[3, :3]
    if normals is not None:
        normals = np.asarray(normals) @ np.linalg.inv(linear).T
        normals /= np.linalg.norm(normals, axis=1)[:, None]
    # A normal per face via Newell's formula handles bevels and planar n-gon caps.
    # Vectorize equal-length faces, avoiding thousands of Python cross-products.
    coords, directions, uvs = [], [], []
    for sides in sorted(set(map(len, faces))):
        face = np.array([p for p in faces if len(p) == sides])
        fan = np.column_stack((np.zeros(sides-2, dtype=int), np.arange(1,sides-1), np.arange(2,sides)))
        tri = face[:,fan]
        xyz = points[tri]
        cross = np.cross(xyz[:,:,1] - xyz[:,:,0], xyz[:,:,2] - xyz[:,:,0])
        valid = np.linalg.norm(cross, axis=2) > 1.e-13
        if normals is None:
            corners = points[face]
            face_normals = np.cross(corners, np.roll(corners,-1,axis=1)).sum(axis=1)
            lens = np.linalg.norm(face_normals, axis=1)
            valid &= (lens[:,None] > 1.e-13)
            face_normals /= np.maximum(lens, 1.e-25)[:,None]
            direction = np.broadcast_to(face_normals[:,None,None,:], xyz.shape)
        else:
            direction = normals[tri]
        coords.append(xyz[valid].reshape(-1,3))
        directions.append(direction[valid].reshape(-1,3))
        if uv is not None:
            uvs.append(np.asarray(uv)[tri][valid].reshape(-1,2))
    if coords:
        values = [np.concatenate(coords), np.concatenate(directions)]
        if uv is not None:
            values.append(np.concatenate(uvs))
        buckets.setdefault(material, []).append(np.column_stack(values))


def collect_link(stage, link, profile, materials, geometry, cache):
    target = stage.GetPrimAtPath("/World/Rover/" + link)
    buckets = {}
    part_names = []
    for prim in Usd.PrimRange(target):
        if not prim.IsA(UsdGeom.Gprim):
            continue
        view = UsdGeom.Imageable(prim)
        if view.ComputeVisibility() == "invisible" or view.ComputePurpose() not in ("default", "render"):
            continue
        if profile == "empty" and prim.GetName().startswith(PAYLOAD):
            continue
        relative = cache.ComputeRelativeTransform(prim, target)[0]
        material = take_material(prim, materials)
        append_surface(prim, np.array(relative), buckets, material)
        part_names.append(str(prim.GetPath().MakeRelativePath(target.GetPath())))
    ids = []
    for material, arrays in sorted(buckets.items()):
        # Index the face corners AFTER normal and UV splits. Quantization is one
        # micrometre in position; a smooth wheel and an embossed board remain distinct.
        corners = np.concatenate(arrays).round(6)
        corners[corners == 0] = 0
        unique, indices = np.unique(corners, axis=0, return_inverse=True)
        record = dict(material=material, position=unique[:,:3].ravel().tolist(),
                      normal=unique[:,3:6].ravel().tolist(), index=indices.ravel().tolist())
        if unique.shape[1] == 8:
            record["uv"] = unique[:,6:].ravel().tolist()
        encoded = packed(record)
        key = digest(encoded)[:24]
        geometry.setdefault(key, record)
        ids.append(key)
    if not ids:
        raise ValueError(f"Empty {profile}/{link}")
    return ids, part_names


def vehicle():
    output = dict(schema="loadwise-render-meshes/1",
                  frame="Metres; X forward, Y left, Z up. Meshes are local to sibling USD links. "
                        "Bind translations are relative to /World/Rover. Experiment playback supplies poses.",
                  materials={}, geometry={}, profiles={}, bind={}, parts={},
                  sources={rel:digest((ROOT/rel).read_text(encoding="utf-8-sig").encode()) for rel in SOURCES},
                  source_hash_domain="UTF-8 without byte-order mark; LF line endings")
    with tempfile.TemporaryDirectory() as temp:
        for profile in ("low_centered", "raised_centered", "raised_offset", "empty"):
            stage = optical_stage(profile, Path(temp))
            cache = UsdGeom.XformCache()
            groups, source_parts = {}, {}
            for link in LINKS:
                prim = stage.GetPrimAtPath("/World/Rover/" + link)
                offset = list(cache.GetLocalTransformation(prim)[0].ExtractTranslation())
                if link in output["bind"] and offset != output["bind"][link]:
                    raise ValueError(f"Bind transform changed across payloads: {link}")
                output["bind"][link] = offset
                groups[link], source_parts[link] = collect_link(stage, link, profile, output["materials"],
                                                               output["geometry"], cache)
            output["profiles"][profile], output["parts"][profile] = groups, source_parts
            print(profile, sum(map(len,source_parts.values())), "visible USD prims")
    return output


def main():
    buckets = warehouse()
    data = {"finishes": FINISHES, "batches": buckets, "textures": texture_images(), "vehicle": vehicle()}
    encoded = gzip.compress(packed(data), compresslevel=9, mtime=0)
    # Never leave a partially regenerated library in the operator's published path.
    with tempfile.NamedTemporaryFile(dir=ASSET.parent, delete=False) as f:
        f.write(encoded)
        name = f.name
    Path(name).replace(ASSET)
    print(sum(map(len, buckets.values())), "warehouse instances;", len(data["vehicle"]["geometry"]),
          "unique draw batches;", len(encoded), "bytes;", digest(encoded))


if __name__ == "__main__":
    main()
