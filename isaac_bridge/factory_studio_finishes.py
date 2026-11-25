"""Original optical surface maps, pendant artwork and lights for the authored factory."""
def texture_input(stage, mat, shader, field, filename, srgb=False):
    from pxr import Sdf, UsdShade
    uv=UsdShade.Shader.Define(stage,mat.GetPath().AppendChild("SurfaceUV"))
    uv.CreateIdAttr("UsdPrimvarReader_float2")
    uv.CreateInput("varname",Sdf.ValueTypeNames.Token).Set("st")
    uv.CreateOutput("result",Sdf.ValueTypeNames.Float2)
    tex=UsdShade.Shader.Define(stage,mat.GetPath().AppendChild("Image_"+field))
    tex.CreateIdAttr("UsdUVTexture")
    tex.CreateInput("file",Sdf.ValueTypeNames.Asset).Set(Sdf.AssetPath(filename.as_posix()))
    tex.CreateInput("sourceColorSpace",Sdf.ValueTypeNames.Token).Set("sRGB" if srgb else "raw")
    tex.CreateInput("st",Sdf.ValueTypeNames.Float2).ConnectToSource(uv.ConnectableAPI(),"result")
    for axis in "ST":
        tex.CreateInput("wrap"+axis,Sdf.ValueTypeNames.Token).Set("repeat")
    if field=="roughness":
        output=tex.CreateOutput("r",Sdf.ValueTypeNames.Float)
        shader.CreateInput(field,Sdf.ValueTypeNames.Float).ConnectToSource(output)
    else:
        output=tex.CreateOutput("rgb",Sdf.ValueTypeNames.Float3)
        shader.CreateInput(field,Sdf.ValueTypeNames.Color3f).ConnectToSource(output)


def microfinish(stage,mat,folder,key,name,color,rough):
    import numpy as np
    from PIL import Image
    from pxr import UsdShade
    blend=name.removeprefix("guardianfinish_endurance").removeprefix("hall ").removeprefix("scout ")
    blend={"belly":"graphite","edge":"machined","alloy":"machined","blackalloy":"titanium",
           "amber":"case","ink":"caseseal","bead":"rubber","etched":"ceramic","cable":"rubber"}.get(blend,blend)
    cut={"galvanized","zinc","machined","titanium","bronze","steel"}
    coat={"case","flank","graphite","pan","ivory","motor","paint","beam","frame","shutter",
          "door","gasket","line","store","blue","rubber","tread","caseseal","ceramic"}
    fibre={"wood","kraft","carton"}
    if blend not in cut|coat|fibre:
        return
    # Integer lattice periods and wrapped interpolation keep the texture seamless.
    rng=np.random.default_rng(851+sum(map(ord,name)))
    fine=rng.uniform(-.5,.5,(256,256))
    brushed=np.broadcast_to(rng.uniform(-.5,.5,(256,1)),fine.shape)
    y,x=np.indices(fine.shape)
    longitude=np.sin(2*np.pi*(7*y/256+.45*np.sin(2*np.pi*x/256)))
    optical=fine*.014
    if blend in cut:
        optical+=brushed*.018
        response=rough+brushed*.19+fine*.06
    elif blend in fibre:
        optical+=brushed*(.021 if blend=="wood" else .009)
        if blend=="wood":optical+=longitude*.026
        response=rough+fine*.12
    else:
        optical+=fine*.009
        response=rough+fine*.13
    rgb=np.clip(np.asarray(color)[None,None,:]+optical[:,:,None],0,1)
    albedo=folder/(key+"-albedo.png");surface=folder/(key+"-roughness.png")
    Image.fromarray((255*rgb).round().astype(np.uint8)).save(albedo)
    Image.fromarray((255*np.clip(response,.05,.99)).round().astype(np.uint8)).save(surface)
    shader=UsdShade.Shader.Get(stage,mat.GetPath().AppendChild("Surface"))
    texture_input(stage,mat,shader,"diffuseColor",albedo,True)
    texture_input(stage,mat,shader,"roughness",surface)


def pendant(stage, folder):
    from PIL import Image,ImageDraw
    from pxr import UsdShade
    from isaac_bridge.finish import material
    image=Image.new("RGB",(224,144),(20,37,40))
    d=ImageDraw.Draw(image)
    d.rectangle((0,0,223,22),fill=(38,73,79))
    d.text((8,5),"MILL   /   SETUP",fill=(206,222,214))
    d.line((145,26,145,124),fill=(56,84,85))
    for i in range(6):
        d.line((10+i*21,33,10+i*21,117),fill=(34,53,56))
    for i in range(5):
        d.line((10,33+i*21,137,33+i*21),fill=(34,53,56))
    d.line([(18,101),(42,86),(52,86),(52,58),(69,43),(106,43),(116,53),(116,78),(87,100),(57,100)],
           fill=(118,180,166),width=2)
    for j,label in enumerate(("AXES","TOOL","CLAMP")):
        d.text((152,35+j*24),label,fill=(186,192,179))
        d.rectangle((199,39+j*24,211,42+j*24),fill=(103,157,130))
    d.rectangle((0,127,224,143),fill=(36,59,62))
    d.text((8,128),"MANUAL    SETUP    DISPLAY",fill=(166,184,176))
    path=folder/"pendant.png";image.save(path)
    mat=material(stage,"PendantGlass",(.025,.058,.068),.20,.06)
    shader=UsdShade.Shader.Get(stage,mat.GetPath().AppendChild("Surface"))
    texture_input(stage,mat,shader,"diffuseColor",path,True)
    texture_input(stage,mat,shader,"emissiveColor",path,True)
    return mat


def machine_lights(stage,model):
    from pxr import Gf,Sdf,UsdLux
    import math
    lamps=0
    for item in model["instances"]:
        if model["materials"][item["material"]]["name"]!="motor":continue
        m=item["matrix"]
        dims=[math.dist((0,0,0),m[i:i+3]) for i in (0,4,8)]
        # Identify each enclosure's existing spindle-drive roof cover.
        if max(abs(a-b) for a,b in zip(dims,(.47,.48,.115)))>.0001:continue
        x,y=m[12]+.12,m[13]-.102
        lamp=UsdLux.RectLight.Define(stage,"/World/Studio/MachineTask%02d"%lamps)
        lamp.CreateWidthAttr(.39);lamp.CreateHeightAttr(.035)
        lamp.CreateIntensityAttr(28000.);lamp.CreateColorAttr((.91,.95,1.))
        lamp.AddTransformOp().Set(Gf.Matrix4d().SetLookAt(
            Gf.Vec3d(x+.09,y-.38,1.287),Gf.Vec3d(x-.04,y+.02,.76),Gf.Vec3d(0,0,1)).GetInverse())
        # A separate compact emitter inside the machine avoids the front door
        # header shadowing the collet or T-slots. Its position follows the same
        # authored mill fixture. The bright lens sits beneath the hood return.
        fill=UsdLux.SphereLight.Define(stage,"/World/Studio/EnclosureFill%02d"%lamps)
        fill.CreateRadiusAttr(.023)
        fill.CreateNormalizeAttr(True)
        fill.CreateIntensityAttr(535.)
        fill.CreateColorAttr((.95,.975,1.))
        fill.GetPrim().CreateAttribute("visibleInPrimaryRay",Sdf.ValueTypeNames.Bool).Set(False)
        fill.AddTranslateOp().Set(Gf.Vec3d(x+.18,y-.25,1.12))
        lamps+=1
    return lamps


def inspection_lights(stage,model):
    """Two screened task lamps illuminate the small inspection carrier inside its canyon."""
    from pxr import Gf,Sdf,UsdGeom,UsdLux
    import gzip,json
    from pathlib import Path
    source=model["sources"]["inspection"]
    root=Path(__file__).resolve().parents[1]
    data=json.loads(gzip.decompress((root/source["run_id"]/"poses.json.gz").read_bytes()))
    p=data["frames"][source["frame"]]["poses"][0]
    target=Gf.Vec3d(p[0]-5,p[1]-1.23,p[2]+.036)
    m=model["cameras"]["inspection"]["matrixWorld"]
    forward=Gf.Vec3d(m[8],m[9],0).GetNormalized()
    right=Gf.Vec3d(-forward[1],forward[0],0)
    group=UsdGeom.Xform.Define(stage,"/World/Studio/InspectionTask")
    for i,(depth,side,height,w,h,power,color) in enumerate((
            (.19,-.095,.23,.17,.069,3300.,(.96,.97,1.)),
            (-.14,.090,.21,.13,.041,3800.,(1.,.91,.77)))):
        pos=target+forward*depth+right*side+Gf.Vec3d(0,0,height)
        light=UsdLux.RectLight.Define(stage,group.GetPath().AppendChild("Lamp"+str(i)))
        light.CreateWidthAttr(w);light.CreateHeightAttr(h);light.CreateIntensityAttr(power)
        light.CreateColorAttr(color)
        light.GetPrim().CreateAttribute("visibleInPrimaryRay",Sdf.ValueTypeNames.Bool).Set(False)
        light.AddTransformOp().Set(Gf.Matrix4d().SetLookAt(pos,target,Gf.Vec3d(0,0,1)).GetInverse())
    return group
