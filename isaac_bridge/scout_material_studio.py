"""A physically scaled shared PBR finish and factory task lighting for the grounded Scout."""
from pathlib import Path


def normal_input(mat,stage,shader,path):
    from pxr import Gf,Sdf,UsdShade
    uv=UsdShade.Shader.Get(stage,mat.GetPath().AppendChild("SurfaceUV"))
    tex=UsdShade.Shader.Define(stage,mat.GetPath().AppendChild("MappedSurfaceNormal"))
    tex.CreateIdAttr("UsdUVTexture");tex.CreateInput("file",Sdf.ValueTypeNames.Asset).Set(Sdf.AssetPath(Path(path).as_posix()))
    tex.CreateInput("sourceColorSpace",Sdf.ValueTypeNames.Token).Set("raw")
    for axis in "ST":tex.CreateInput("wrap"+axis,Sdf.ValueTypeNames.Token).Set("repeat")
    tex.CreateInput("scale",Sdf.ValueTypeNames.Float4).Set(Gf.Vec4f(2,2,2,1))
    tex.CreateInput("bias",Sdf.ValueTypeNames.Float4).Set(Gf.Vec4f(-1,-1,-1,0))
    tex.CreateInput("st",Sdf.ValueTypeNames.Float2).ConnectToSource(uv.ConnectableAPI(),"result")
    out=tex.CreateOutput("rgb",Sdf.ValueTypeNames.Float3)
    shader.CreateInput("normal",Sdf.ValueTypeNames.Normal3f).ConnectToSource(out)


def bind_finish(stage,model,spec,folder,root):
    import numpy as np
    from pxr import UsdGeom,UsdShade,Vt
    from isaac_bridge.factory_studio_finishes import texture_input
    by_path={}
    for idx,key in enumerate(model["materials"]):
        if key not in spec["bindings"]:continue
        label=spec["bindings"][key];finish=spec["finishes"][label];path="/World/GuardianFinish/GripFinish%03d"%idx
        mat=UsdShade.Material.Get(stage,path);shader=UsdShade.Shader.Get(stage,path+"/Surface")
        texture_input(stage,mat,shader,"roughness",folder/finish["roughness"]["file"])
        normal_input(mat,stage,shader,folder/finish["normal"]["file"])
        by_path[path]=(label,finish["tile_m"],key)
    counts={}
    for prim in stage.Traverse():
        if not str(prim.GetPath()).startswith("/World/Rig/") or not prim.IsA(UsdGeom.Mesh):continue
        path=str(UsdShade.MaterialBindingAPI(prim).ComputeBoundMaterial()[0].GetPath())
        if path not in by_path:continue
        kind,tile,key=by_path[path];me=UsdGeom.Mesh(prim);p=np.array(me.GetPointsAttr().Get());n=np.array(me.GetNormalsAttr().Get())
        a=np.argmax(np.abs(n),axis=1);uv=np.empty((len(p),2))
        for axis,basis in enumerate(((1,2),(0,2),(0,1))):
            mask=(a==axis);uv[mask]=p[mask][:,basis]
        # Uniform metric texture domains follow each individual mechanical
        # link. The V axis runs along the Z-directed slider guides.
        pv=UsdGeom.PrimvarsAPI(me).GetPrimvar("st")
        if prim.GetParent().GetName() in ("left","right") and kind in ("rubber","brushed"):
            # Turned faces receive circular brushing. On the tyre crown the
            # mould grain wraps the circumference of the measured 120 mm wheel.
            # Unwrap each triangle at the +/-pi seam before interpolation.
            tri=np.asarray(me.GetFaceVertexIndicesAttr().Get()).reshape(-1,3)
            corners=p[tri]
            theta=np.arctan2(corners[:,:,2],corners[:,:,0])
            theta=theta[:,:1]+(theta-theta[:,:1]+np.pi)%(2*np.pi)-np.pi
            radial=np.hypot(corners[:,:,0],corners[:,:,2])
            face_axial=np.abs(n[tri].mean(axis=1)[:,1])
            uv=uv[tri]
            if kind=="rubber":
                use=face_axial<.75
                uv[use,:,0]=theta[use]*.120
                uv[use,:,1]=corners[use,:,1]
            else:
                use=(face_axial>.75)&(radial.min(axis=1)>.012)
                uv[use,:,0]=radial[use]
                uv[use,:,1]=radial[use].mean(axis=1)[:,None]*theta[use]
            uv=uv.reshape(-1,2)
            pv.SetInterpolation("faceVarying")
        pv.Set(Vt.Vec2fArray.FromNumpy((uv/tile).astype(np.float32)))
        counts[key]=counts.get(key,0)+1
    if set(counts)!=set(spec["bindings"]):raise ValueError("One or more physical optical surfaces were not bound")
    # The same CC0 concrete surface photographed in the original workshop;
    # a metric normal increases genuine shallow detail at grazing incidence.
    floor=UsdShade.Material.Get(stage,"/World/GuardianFinish/WorkFloor")
    normal_input(floor,stage,UsdShade.Shader.Get(stage,floor.GetPath().AppendChild("Surface")),
                 root/"assets/factory-optics/concrete_floor_02_nor_gl_1k.jpg")
    return counts


def production_light(stage):
    from pxr import Gf,Sdf,UsdLux,UsdGeom
    from isaac_bridge.finish import shell,material
    from isaac_bridge.industrial_shoulder_lighting import assembly_backdrop
    assembly_backdrop(stage)
    # The original line-side bench is a set of sibling meshes. Relocate the
    # entire freestanding assembly, including its labelled bins and wiring,
    # to the next floor bay so its top does not coincide with the open jaw.
    bench_parts=("Bench","Apron","Foot","Stretcher","Cabinet","Drawer","Pull","Bin",
                 "Disconnect","Panel","Switch","MachineLead","CableGland")
    bench_translation=(1.40,1.00,0.)
    relocated=[]
    for p in stage.GetPrimAtPath("/World/LineSide").GetChildren():
        if p.GetName().startswith(bench_parts):
            UsdGeom.Xformable(p).AddTranslateOp(opSuffix="StudioPlacement").Set(Gf.Vec3d(*bench_translation))
            relocated.append(p.GetName())
    assert {"BenchTop","Cabinet","Foot00Seat","Bin2TagInk","MachineLead"}.issubset(relocated)
    UsdLux.DomeLight.Get(stage,"/World/WorkshopLight").CreateIntensityAttr(270.)
    for i,f in enumerate((1900.,1500.,750.)):
        UsdLux.RectLight.Get(stage,"/World/LineSide/Softbox"+str(i)).CreateIntensityAttr(f)
    UsdLux.RectLight.Get(stage,"/World/LineSide/GuardedServiceCell/BearingFill").CreateIntensityAttr(200.)
    # Physical studio lamps, directed onto the machine; exposed warehouse
    # and matte bench recede naturally with distance from each strip.
    lamps=[
        ("Window", (1.62,-1.70,2.38),1.65,1.09,13600.,(1.,.945,.864),(.01,0,.28)),
        ("SkyBounce",(1.45,.94,.89),.72,1.22,3700.,(.762,.877,1.),(.05,0,.24)),
        ("LongRim",(-1.02,.66,1.51),.244,1.28,13700.,(1.,.805,.620),(-.06,0,.31)),
        ("BrakeStrip",(-.47,-1.46,.506),.23,1.05,6200.,(.786,.897,1.),(0,-.28,.15))]
    for name,eye,w,h,intensity,color,aim in lamps:
        lamp=UsdLux.RectLight.Define(stage,"/World/ProductLights/"+name)
        lamp.CreateWidthAttr(w);lamp.CreateHeightAttr(h);lamp.CreateIntensityAttr(intensity);lamp.CreateColorAttr(color)
        lamp.GetPrim().CreateAttribute("visibleInPrimaryRay",Sdf.ValueTypeNames.Bool).Set(False)
        lamp.AddTransformOp().Set(Gf.Matrix4d().SetLookAt(Gf.Vec3d(*eye),Gf.Vec3d(*aim),Gf.Vec3d(0,0,1)).GetInverse())
    # A stationary production bench behind the subject contains an original
    # spindle checking fixture, a slotted bed and a guarded vertical slide.
    deck=material(stage,"BenchCasting",(.11,.16,.156),.47,.35)
    steel=material(stage,"BenchPlate",(.36,.40,.39),.33,.69)
    rubber=material(stage,"BenchFeet",(.044,.052,.053),.71,.07)
    root="/World/AssemblySpindle";UsdGeom.Xform.Define(stage,root)
    def box(n,p,s,m):shell(stage,root+"/"+n,p,s,.005,m)
    x,y=-2.15,1.04
    box("Bed",(x,y,.735),(.76,.66,.071),deck)
    for i,dx in enumerate((-.29,.29)):
        for j,dy in enumerate((-.25,.25)):
            box(f"Jack{i}{j}",(x+dx,y+dy,.352),(.055,.06,.666),steel)
            box(f"Isolator{i}{j}",(x+dx,y+dy,.016),(.098,.105,.032),rubber)
    box("TSlotTable",(x+.008,y,.78),(.69,.57,.031),steel)
    for i in range(5):box("Slot"+str(i),(x+.008,y-.23+i*.115,.797),(.648,.008,.003),rubber)
    box("Stand",(x-.21,y,1.018),(.17,.25,.439),deck)
    box("Face",(x-.111,y,1.041),(.031,.177,.319),steel)
    box("SpindleHousing",(x+.043,y,1.121),(.302,.149,.142),deck)
    box("Tool",(x+.169,y,1.022),(.043,.041,.099),steel)
    return dict(shop_probe_intensity=270.,lamps=[dict(name=n,position_m=p,width_m=w,height_m=h,intensity=i,linear_rgb=c,target_m=a)
                                                  for n,p,w,h,i,c,a in lamps],station="Fixed spindle inspection bench behind the actual robot",
                kitting_bench_translation_m=bench_translation,kitting_bench_parts=len(relocated))
