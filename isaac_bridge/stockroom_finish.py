"""Optical warehouse finishes for the UHD trial cameras. Scene coordinates are metres."""
from functools import lru_cache
import hashlib
import math
from pathlib import Path


@lru_cache(maxsize=8)
def rounded_box(radius):
    """Round a shared unit-cube prototype. The six UV islands align with its physical faces."""
    stations = (-.5, -.5 + radius * .5, -.5 + radius, .5 - radius, .5 - radius * .5, .5)
    faces = (((1,0,0),(0,1,0),(0,0,1)), ((-1,0,0),(0,-1,0),(0,0,1)),
             ((0,1,0),(-1,0,0),(0,0,1)), ((0,-1,0),(1,0,0),(0,0,1)),
             ((0,0,1),(1,0,0),(0,1,0)), ((0,0,-1),(1,0,0),(0,-1,0)))
    lookup, pts, normals, indices, texcoords = {}, [], [], [], []
    for direction, u_axis, v_axis in faces:
        for j in range(len(stations)-1):
            for i in range(len(stations)-1):
                for u,v in ((i,j),(i+1,j),(i+1,j+1),(i,j+1)):
                    a,b = stations[u], stations[v]
                    p = tuple(.5*n + a*s + b*t for n,s,t in zip(direction,u_axis,v_axis))
                    if p not in lookup:
                        core = [min(.5-radius,max(-.5+radius,x)) for x in p]
                        delta = [x-y for x,y in zip(p,core)]
                        length = math.hypot(*delta)
                        n = tuple(d / length for d in delta)
                        lookup[p] = len(pts)
                        pts.append(tuple(c + radius*d for c,d in zip(core,n)))
                        normals.append(n)
                    indices.append(lookup[p])
                    texcoords.append((a+.5,b+.5))
    return pts, normals, indices, texcoords


def mesh(stage, path, radius):
    from pxr import Sdf, UsdGeom
    points,normals,indices,st = rounded_box(radius)
    part = UsdGeom.Mesh.Define(stage, path)
    part.CreatePointsAttr(points)
    part.CreateFaceVertexCountsAttr([4] * (len(indices)//4))
    part.CreateFaceVertexIndicesAttr(indices)
    part.CreateNormalsAttr(normals)
    part.SetNormalsInterpolation(UsdGeom.Tokens.vertex)
    part.CreateSubdivisionSchemeAttr(UsdGeom.Tokens.none)
    part.CreateExtentAttr([(-.5,-.5,-.5),(.5,.5,.5)])
    uv = UsdGeom.PrimvarsAPI(part).CreatePrimvar("st",Sdf.ValueTypeNames.TexCoord2fArray,UsdGeom.Tokens.faceVarying)
    uv.Set(st)
    return part.GetPrim()


def material_images(directory, name, linear_color, roughness):
    import numpy as np
    from PIL import Image, ImageDraw

    seed = int.from_bytes(hashlib.sha256(name.encode()).digest()[:4], "big")
    rng = np.random.default_rng(seed)
    size = 1024
    y,x = np.mgrid[:size,:size]

    def noise(rows,cols):
        coarse = rng.uniform(-1.,1.,(rows,cols)).astype("float32")
        return np.asarray(Image.fromarray(coarse).resize((size,size),Image.Resampling.BICUBIC))

    fine = rng.normal(0.,1.,(size,size))
    if name.startswith("Wood"):
        bands = 2*math.pi*(y/27. + .68*np.sin(x/197.+seed%19) + .9*noise(11,3))
        grain = -.067*np.maximum(0.,np.cos(bands))**7
        tone = 1. + grain + .075*noise(76,5) + .033*noise(8,8) + .009*fine
    else:
        tone = 1. + .032*noise(14,13) + .022*noise(132,78) + .016*fine + .004*np.sin(2*math.pi*x/9.)
    linear = np.clip(tone[:,:,None]*np.array(linear_color),0.,1.)
    srgb = np.where(linear<=.0031308,12.92*linear,1.055*linear**(1/2.4)-.055)
    color = Image.fromarray(np.rint(srgb*255).astype("uint8"))
    if name == "KraftB":
        # Two handling arrows screen-printed on the carton. No vendor marks or external textures.
        draw = ImageDraw.Draw(color)
        ink = (103,88,67)
        for cx in (108,160):
            draw.polygon([(cx,789),(cx-16,815),(cx-5,815),(cx-5,857),(cx+5,857),(cx+5,815),(cx+16,815)], fill=ink)
        draw.rectangle((80,863,186,870),fill=ink)
    color_file = directory/(name+"-color.png")
    rough_file = directory/(name+"-rough.png")
    color.save(color_file)
    r = np.clip(roughness + .10*(tone-1.) + .008*fine,0.,1.)
    Image.fromarray(np.rint(255*r).astype("uint8")).save(rough_file)
    return dict(diffuseColor=color_file,roughness=rough_file)


def bay_label(directory, row, bay):
    from PIL import Image, ImageDraw, ImageFont
    code = f"{row}{bay:02d}"
    file = directory/(code+".png")
    paper = Image.new("RGB",(512,240),(225,222,206))
    draw = ImageDraw.Draw(paper)
    small = ImageFont.load_default(size=21)
    large = ImageFont.load_default(size=95)
    ink = (38,44,42)
    draw.rectangle((0,0,13,239),fill=(176,108,39))
    draw.text((29,12),"LOADWISE   /   STORES",font=small,fill=ink)
    draw.line((29,49,483,49),fill=ink,width=2)
    draw.text((25,59),code,font=large,fill=ink)
    draw.text((30,188),"AISLE  "+row+"    BAY  "+str(bay).zfill(2),font=small,fill=ink)
    # Bay index in binary with a visible divider. The printed bay code is authoritative.
    for i in range(4):
        left = 321+i*37
        draw.rectangle((left,78,left+23,153),fill=ink if bay & (8>>i) else None,outline=ink,width=2)
    paper.save(file)
    return file


@lru_cache(maxsize=4)
def asset_maps(directory):
    from isaac_bridge.industrial_racks import FINISHES
    directory.mkdir(parents=True,exist_ok=True)
    stock = ("WoodA","WoodB","WoodC","KraftA","KraftB","KraftC")
    maps = {name:material_images(directory,name,FINISHES[name][0],FINISHES[name][2]) for name in stock}
    tags = {(row,bay):bay_label(directory,row,bay) for row in ("N","S") for bay in range(1,11)}
    hashes = {path.name:hashlib.sha256(path.read_bytes()).hexdigest()
              for path in [p for fields in maps.values() for p in fields.values()] + list(tags.values())}
    return maps,tags,hashes


def apply_stockroom_finish(stage, directory):
    """Apply original materials to visual rack prototypes at their existing transforms."""
    from pxr import Sdf, UsdGeom, UsdShade
    from isaac_bridge.industrial_gallery import textured
    from isaac_bridge.industrial_racks import FINISHES, ROOT

    maps,tags,hashes = asset_maps(Path(directory).resolve())
    materials = {name:textured(stage,"Stock"+name,fields,FINISHES[name][2]) for name,fields in maps.items()}
    labels = {key:textured(stage,"Bay"+file.stem,dict(diffuseColor=file),.73) for key,file in tags.items()}
    softened = dict(WoodA=.012, WoodB=.012, WoodC=.012, KraftA=.016, KraftB=.016, KraftC=.016,
                    Tote=.03, ToteRim=.014, BeamOrange=.004, RackSteel=.004)
    surfaces, marked, containers = 0, 0, 0
    for group,row in (("NorthRow","N"),("SouthRow","S")):
        rig = UsdGeom.PointInstancer.Get(stage, ROOT+"/"+group+"/Components")
        if not rig:
            raise ValueError("Missing warehouse rack "+group)
        rel = rig.GetPrototypesRel()
        targets = rel.GetTargets()
        indices = list(rig.GetProtoIndicesAttr().Get())
        positions = rig.GetPositionsAttr().Get()
        count_before = len(indices)
        for index,path in enumerate(targets):
            name = path.name.removeprefix("Part")
            if name in softened:
                prim = mesh(stage,path,softened[name])
                if name in materials:
                    UsdShade.MaterialBindingAPI.Apply(prim).Bind(materials[name])
                surfaces += 1
                if name in maps:
                    containers += indices.count(index)
        original = targets.index(rig.GetPath().AppendChild("PartLabel"))
        variants = {}
        for i,(proto,position) in enumerate(zip(indices,positions,strict=True)):
            if proto != original:
                continue
            bay = min(10,max(1,1+math.floor((position[0]+16.35)/2.78)))
            if bay not in variants:
                path = rig.GetPath().AppendChild("StockLabel"+row+str(bay))
                prim = mesh(stage,path,.008)
                UsdShade.MaterialBindingAPI.Apply(prim).Bind(labels[row,bay])
                variants[bay] = len(targets)
                targets.append(Sdf.Path(path))
            indices[i] = variants[bay]
            marked += 1
        rel.SetTargets(targets)
        rig.GetProtoIndicesAttr().Set(indices)
        if len(rig.GetPositionsAttr().Get()) != count_before:
            raise ValueError("Warehouse instance population changed during finishing")
    return dict(schema="loadwise-stockroom-finish/1",rounded_prototypes=surfaces,
                wood_and_carton_instances=containers,printed_stock_labels=marked,texture_sha256=hashes)
