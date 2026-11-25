"""Bake the registered USD scene into indexed, link-local geometry for the offline factory map."""
import base64
import gzip
import hashlib
import io
import json
from collections import defaultdict
from pathlib import Path
import sys
import tempfile

import numpy as np
from PIL import Image
from pxr import Usd, UsdGeom, UsdShade

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from isaac_bridge.mixed_floor_studio import author_scene, OPTICS, TRIAL
from operator_ui.export_studio_assets import append_surface

OUT = OPTICS / "orbit/scene.json.gz"


def encoded(array, dtype):
    return base64.b64encode(np.ascontiguousarray(array, dtype=dtype).tobytes()).decode("ascii")


def pack(points, normals, indices, uv):
    low, high = points.min(axis=0), points.max(axis=0)
    span = high-low
    step = np.where(span > 0, span/65535, 1)
    if not all(np.isfinite(a).all() for a in (points, normals, uv)) or indices.max() >= len(points):
        raise ValueError("Invalid USD geometry")
    return dict(origin=low.tolist(), step=step.tolist(), p=encoded(np.rint((points-low)/step), "<u2"),
                n=encoded(np.rint(np.clip(normals, -1, 1)*127), "i1"), uv=encoded(uv, "<f2"),
                i=encoded(indices, "<u4" if len(points)>65535 else "<u2"), vertices=len(points), triangles=len(indices)//3)


def surface(material, images, filenames):
    shader = material.ComputeSurfaceSource()[0]
    def field(name, default):
        channel = shader.GetInput(name)
        value = channel.Get() if channel else None
        return default if value is None else value

    def texture(channel):
        inp = shader.GetInput(channel)
        if not inp or not inp.HasConnectedSource():
            return None
        node = UsdShade.Shader(inp.GetConnectedSource()[0].GetPrim())
        attr = node.GetInput("file")
        if not attr:
            return None
        asset = attr.Get()
        path = Path(asset.resolvedPath or asset.path)
        if path not in filenames:
            with Image.open(path) as src:
                src = src.convert("RGB")
                src.thumbnail((768,768), Image.Resampling.LANCZOS)
                blob = io.BytesIO()
                src.save(blob, "JPEG", quality=88)
            data = blob.getvalue()
            key = hashlib.sha256(data).hexdigest()[:20]
            images[key] = base64.b64encode(data).decode("ascii")
            filenames[path] = key
        return filenames[path]
    albedo = texture("diffuseColor")
    return dict(color=[1,1,1] if albedo else list(field("diffuseColor", (.3,.3,.3))),
                metal=float(field("metallic", 0)), rough=float(field("roughness", .6)),
                emissive=list(field("emissiveColor",(0,0,0))), albedo=albedo, normal=texture("normal"))


def actor_mesh(prim, matrix):
    mesh=UsdGeom.Mesh(prim)
    face_sizes=np.asarray(mesh.GetFaceVertexCountsAttr().Get(), dtype=int)
    indices=np.asarray(mesh.GetFaceVertexIndicesAttr().Get(), dtype=int)
    offsets=np.cumsum(face_sizes)-face_sizes
    points=np.asarray(mesh.GetPointsAttr().Get()) @ matrix[:3,:3] + matrix[3,:3]
    normals=np.asarray(mesh.GetNormalsAttr().Get() or [])
    uv=UsdGeom.PrimvarsAPI(prim).GetPrimvar("st")
    tex=np.asarray(uv.ComputeFlattened() if uv and uv.HasValue() else [])
    parts=[]
    for n in np.unique(face_sizes):
        src=np.flatnonzero(face_sizes==n)
        fan=np.array([[0,j,j+1] for j in range(1,n-1)])
        if mesh.GetOrientationAttr().Get()=="leftHanded":
            fan=fan[:,::-1]
        corners=(offsets[src,None,None]+fan).reshape(-1,3)
        ii=indices[corners]
        tri=points[ii]
        flat=np.cross(tri[:,1]-tri[:,0],tri[:,2]-tri[:,0])
        valid=np.linalg.norm(flat,axis=1)>1e-12
        def expand(values, interp):
            if interp in ("vertex","varying"):
                return values[ii]
            if interp=="faceVarying":
                return values[corners]
            if interp=="uniform":
                return np.broadcast_to(values[np.repeat(src,n-2)][:,None,:],(*ii.shape,values.shape[-1]))
            if interp=="constant":
                return np.broadcast_to(values.reshape(-1,values.shape[-1])[0],(*ii.shape,values.shape[-1]))
            raise ValueError("Unsupported primvar interpolation "+str(interp))
        if normals.size:
            direction=expand(normals,mesh.GetNormalsInterpolation()) @ np.linalg.inv(matrix[:3,:3]).T
        else:
            direction=np.broadcast_to(flat[:,None,:],tri.shape)
        direction=direction/np.linalg.norm(direction,axis=2,keepdims=True).clip(1e-20)
        texture=expand(tex,uv.GetInterpolation()) if tex.size else np.zeros((*ii.shape,2))
        parts.append(np.concatenate((tri,direction,texture),axis=2)[valid].reshape(-1,8))
    return np.concatenate(parts)


def bake(stage, source):
    paths = {p:(actor,name) for actor,links in source["link_paths"].items() for name,p in links.items()}
    cache = UsdGeom.XformCache()
    geometries, materials, images, filenames = [], {}, {}, {}
    buckets = defaultdict(list)
    coverage = set()
    def emit(part, key, xyz, normal, indices, uv):
        geometries.append(dict(actor=part[0], link=part[1], material=key, **pack(xyz,normal,indices,uv)))
        coverage.add(part)

    for prim in stage.Traverse():
        if not prim.IsA(UsdGeom.Gprim):
            continue
        p = str(prim.GetPath())
        static = p.startswith("/World/Factory/")
        if not static and not p.startswith("/World/Machines/"):
            continue
        image = UsdGeom.Imageable(prim)
        if image.ComputeVisibility() == "invisible" or image.ComputePurpose() in ("guide", "proxy"):
            continue
        mat = UsdShade.MaterialBindingAPI(prim).ComputeBoundMaterial()[0]
        if not mat:
            raise ValueError("Missing surface material on "+p)
        key = str(mat.GetPath())
        if key not in materials:
            materials[key] = surface(mat, images, filenames)
        if static:
            part = ("architecture", "")
            if not prim.IsA(UsdGeom.Mesh):
                raise ValueError("Unexpected static geometry at "+p)
            mesh = UsdGeom.Mesh(prim)
            transform = np.asarray(cache.GetLocalToWorldTransform(prim))
            if not np.allclose(transform, np.eye(4)) or np.any(np.asarray(mesh.GetFaceVertexCountsAttr().Get())!=3):
                raise ValueError("Static batches require registered world triangles")
            uv = UsdGeom.PrimvarsAPI(prim).GetPrimvar("st")
            emit(part,key,np.asarray(mesh.GetPointsAttr().Get()),np.asarray(mesh.GetNormalsAttr().Get()),
                 np.asarray(mesh.GetFaceVertexIndicesAttr().Get()),np.asarray(uv.ComputeFlattened()))
            continue
        link = prim
        while link and str(link.GetPath()) not in paths:
            link = link.GetParent()
        if not link:
            raise ValueError("Visual surface without a physical link: "+p)
        part = paths[str(link.GetPath())]
        matrix = cache.ComputeRelativeTransform(prim,link)[0]
        if prim.IsA(UsdGeom.Mesh):
            buckets[(*part,key)].append(actor_mesh(prim,np.asarray(matrix)))
        else:
            append_surface(prim,np.asarray(matrix),buckets,(*part,key))
    for (actor,link,mat),parts in buckets.items():
        full = np.concatenate([v if v.shape[1]==8 else np.pad(v,((0,0),(0,2))) for v in parts]).astype("<f4")
        unique,indices = np.unique(full,axis=0,return_inverse=True)
        emit((actor,link),mat,unique[:,:3],unique[:,3:6],np.asarray(indices).ravel(),unique[:,6:])
    if not set(source["link_paths"]).issubset({k for k,_ in coverage}):
        raise ValueError("Missing a recorded vehicle or payload")
    return dict(schema="loadwise-orbit-geometry/1", run=source["run_id"], tick=source["tick"],
                poses_sha256=source["source_sha256"]["poses.json.gz"], code=source["code_sha256_lf"],
                factory=source["factory"]["catalog"], meshes=geometries,materials=materials,images=images)


def main():
    OUT.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="orbit-",dir=ROOT/"build",ignore_cleanup_errors=True) as folder:
        stage=Usd.Stage.CreateInMemory()
        source=author_scene(stage,Path(folder))
        scene=bake(stage,source)
        raw=json.dumps(scene,separators=(",",":"),allow_nan=False).encode()
        OUT.write_bytes(gzip.compress(raw,compresslevel=6,mtime=0))
        print(f"{len(scene['meshes'])} batches, {sum(m['triangles'] for m in scene['meshes']):,} triangles, {OUT.stat().st_size:,} bytes")

if __name__=="__main__":
    main()
