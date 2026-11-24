"""Record the four wheel guards actually composed in the UHD render stage."""
import gzip
import hashlib
import json


def export_guard_witness(stage, out):
    from pxr import UsdGeom

    meshes=[]
    for prim in stage.Traverse():
        if prim.GetName()!='TireGuard':
            continue
        mesh=UsdGeom.Mesh(prim)
        if not mesh:
            raise ValueError(f'Unsupported optical guard type at {prim.GetPath()}')
        meshes.append({
            'path':str(prim.GetPath()), 'type':prim.GetTypeName(), 'applied_schemas':list(prim.GetAppliedSchemas()),
            'normal_interpolation':str(mesh.GetNormalsInterpolation()),
            'points':[list(v) for v in mesh.GetPointsAttr().Get()],
            'normals':[list(v) for v in mesh.GetNormalsAttr().Get()],
            'face_counts':list(mesh.GetFaceVertexCountsAttr().Get()),
            'face_indices':list(mesh.GetFaceVertexIndicesAttr().Get()),
        })
    if len(meshes)!=4:
        raise ValueError(f'Expected four wheel guards in the composed stage, found {len(meshes)}')
    record={'schema':'loadwise-uhd-guard-readback/1','coordinates':'mesh-local meters',
            'meshes':sorted(meshes,key=lambda m:m['path'])}
    data=gzip.compress(json.dumps(record,separators=(',',':'),allow_nan=False).encode(),compresslevel=6,mtime=0)
    path=out/'guard-readback.json.gz'
    with path.open('xb') as stream:
        stream.write(data)
    return {'file':path.name,'bytes':len(data),'sha256':hashlib.sha256(data).hexdigest()}
