"""Bake the visible RTX truck into link-local browser meshes with its original materials."""
import argparse
import base64
from collections import defaultdict
import json
import os
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

from gazebo_bridge.shipping_matrix_world import plan,world
from operator_ui.pallet_rack_record import ROOT,REVIEW,compressed,digest,require
from scripts.provenance import source_sha256

OUT=REVIEW/"truck.js"
RECEIPT=REVIEW/"truck.json"
SURFACES={"floor":"assets/factory-optics/workcell-print/sealed-slab.jpg",
          "floor_rough":"assets/factory-optics/workcell-print/sealed-roughness.png",
          "timber":"assets/factory-optics/plywood_diff_1k.jpg"}


def artwork_sources():
    names=("isaac_bridge/pallet_rack_optics.py","isaac_bridge/mixed_floor_studio.py","isaac_bridge/forklift_casting.py",
           "isaac_bridge/finish.py","isaac_bridge/studio_atlas.py","isaac_bridge/industrial_vehicle.py",
           "operator_ui/export_pallet_truck.py","gazebo_bridge/shipping_matrix_world.py")
    return {k:source_sha256(ROOT/k) for k in names}


def make(isaac):
    import numpy as np
    # The bundled Kit Python can load USD without a renderer or physics app.
    lib=next((isaac/"extscache").glob("omni.usd.libs-*"))
    sys.path.insert(0,str(lib))
    dll=os.add_dll_directory(str(lib/"bin")) if os.name=="nt" else None
    from pxr import Usd,UsdGeom,UsdShade
    from isaac_bridge.pallet_rack_optics import truck
    xml=ET.fromstring(world(.001,plan()["conditions"][0]))
    names=[l.get("name") for l in xml.findall("world/model[@name='rover']/link")]
    stage=Usd.Stage.CreateInMemory()
    UsdGeom.SetStageUpAxis(stage,UsdGeom.Tokens.z)
    paths={n:"/World/Truck/"+n for n in names}
    for p in paths.values():UsdGeom.Xform.Define(stage,p)
    cache=ROOT/"build/pallet-rack-browser-materials"
    cache.mkdir(parents=True,exist_ok=True)
    truck(stage,cache,paths,xml)
    mats={}
    textures={}
    grouped=defaultdict(list)
    xforms=UsdGeom.XformCache()
    primitives=0
    for name,path in paths.items():
        for prim in Usd.PrimRange(stage.GetPrimAtPath(path)):
            im=UsdGeom.Imageable(prim)
            if not im or im.ComputeVisibility()==UsdGeom.Tokens.invisible:continue
            typ=prim.GetTypeName()
            if typ not in ("Mesh","Cube"):
                require(typ not in ("Sphere","Cylinder","Capsule","Cone"),"Unconverted visible solid "+str(prim.GetPath()))
                continue
            bound,rel=UsdShade.MaterialBindingAPI(prim).ComputeBoundMaterial()
            require(bool(bound),"Missing material "+str(prim.GetPath()))
            key=str(bound.GetPath())
            if key not in mats:
                sh=bound.ComputeSurfaceSource()[0]
                def prop(k,default):
                    i=sh.GetInput(k)
                    return i.Get() if i and i.Get() is not None else default
                mat=dict(color=list(prop("diffuseColor",(.35,.35,.35))),metal=float(prop("metallic",0.)),
                         rough=float(prop("roughness",.5)),emit=list(prop("emissiveColor",(0.,0.,0.))))
                tex=sh.GetInput("diffuseColor").GetConnectedSource()
                if tex:
                    texfile=UsdShade.Shader(tex[0].GetPrim()).GetInput("file")
                    if texfile and texfile.Get():
                        asset=texfile.Get()
                        img=Path(asset.resolvedPath or asset.path).read_bytes()
                        texkey=digest(img)
                        textures[texkey]=base64.b64encode(img).decode("ascii")
                        mat["texture"]=texkey
                mats[key]=mat
            matrix=np.array(xforms.ComputeRelativeTransform(prim,stage.GetPrimAtPath(path))[0])
            if typ=="Cube":
                half=UsdGeom.Cube(prim).GetSizeAttr().Get()/2
                points=np.array([(-1,-1,-1),(1,-1,-1),(1,1,-1),(-1,1,-1),(-1,-1,1),(1,-1,1),(1,1,1),(-1,1,1)])*half
                faces=[[0,3,2,1],[4,5,6,7],[0,1,5,4],[1,2,6,5],[2,3,7,6],[3,0,4,7]]
                normals=uv=None
            else:
                mesh=UsdGeom.Mesh(prim)
                points=np.asarray(mesh.GetPointsAttr().Get())
                counts=np.asarray(mesh.GetFaceVertexCountsAttr().Get())
                indices=np.asarray(mesh.GetFaceVertexIndicesAttr().Get())
                ends=np.cumsum(counts)
                faces=[indices[end-c:end] for end,c in zip(ends,counts,strict=True)]
                normals=mesh.GetNormalsAttr().Get()
                if normals is not None and (mesh.GetNormalsInterpolation() not in ("vertex","varying") or len(normals)!=len(points)):
                    normals=None
                tex=UsdGeom.PrimvarsAPI(prim).GetPrimvar("st")
                uv=np.asarray(tex.ComputeFlattened()) if tex and tex.HasValue() else None
                if uv is not None and len(uv)!=len(points):uv=None
            triangles=np.array([(face[0],face[i],face[i+1]) for face in faces for i in range(1,len(face)-1)],dtype=int)
            if not len(triangles):continue
            ids=triangles.ravel()
            coords=points[ids]@matrix[:3,:3]+matrix[3,:3]
            if normals is None:
                xyz=coords.reshape(-1,3,3)
                ns=np.repeat(np.cross(xyz[:,1]-xyz[:,0],xyz[:,2]-xyz[:,0]),3,axis=0)
            else:
                ns=np.asarray(normals)[ids]@np.linalg.inv(matrix[:3,:3]).T
            ns/=np.maximum(np.linalg.norm(ns,axis=1,keepdims=True),1e-20)
            uvs=np.zeros((len(ids),2)) if uv is None else uv[ids]
            grouped[name,key].append(np.asarray(np.column_stack((coords,ns,uvs)),dtype="<f4"))
            primitives+=1
    batches=[]
    for (name,key),chunks in grouped.items():
        numbers=np.concatenate(chunks)
        require(np.isfinite(numbers).all(),"Nonfinite visual mesh")
        batches.append([name,key,base64.b64encode(numbers.tobytes()).decode("ascii")])
    require(set(n for n,_,_ in batches)==set(names),"Incomplete visible truck links")
    surfaces={k:("data:image/"+("png" if f.endswith(".png") else "jpeg")+";base64,"+
                 base64.b64encode((ROOT/f).read_bytes()).decode("ascii")) for k,f in SURFACES.items()}
    payload=compressed(dict(materials=mats,textures=textures,batches=batches,surfaces=surfaces))
    js=('window.LoadWiseRackTruck("'+base64.b64encode(payload).decode("ascii")+'");\n').encode("ascii")
    receipt=dict(schema="loadwise-rack-truck-mesh/1",source_sha256_lf=artwork_sources(),
                 links=names,visible_primitives=primitives,draw_batches=len(batches),
                 triangles=sum(sum(len(v) for v in vs)//3 for vs in grouped.values()),usd=list(Usd.GetVersion()),
                 surface_sha256={f:digest((ROOT/f).read_bytes()) for f in SURFACES.values()},
                 payload_sha256=digest(payload),file_sha256=digest(js))
    # Retain the Windows DLL directory handle for all USD calls above.
    if dll:dll.close()
    return js,receipt


def check():
    r=json.loads(RECEIPT.read_bytes())
    require(r["source_sha256_lf"]==artwork_sources() and r["file_sha256"]==digest(OUT.read_bytes())
            and r["surface_sha256"]=={f:digest((ROOT/f).read_bytes()) for f in SURFACES.values()}
            and r["triangles"]>0 and len(r["links"])==11,"Regenerate the reach-truck web mesh")
    return r


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--isaac",type=Path)
    parser.add_argument("--check",action="store_true")
    a=parser.parse_args()
    if a.check:r=check()
    else:
        if not a.isaac:parser.error("Use the installed Isaac Python and pass --isaac INSTALL")
        js,r=make(a.isaac)
        REVIEW.mkdir(exist_ok=True,parents=True)
        OUT.write_bytes(js)
        RECEIPT.write_bytes((json.dumps(r,indent=2)+"\n").encode())
    print("Truck browser mesh",r["triangles"],"triangles",r["draw_batches"],"link/material batches")
