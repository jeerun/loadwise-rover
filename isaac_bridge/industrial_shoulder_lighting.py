"""Factory access shutter and post-exposure visibility checks for the two real bearings."""
from pxr import Gf, Sdf, Usd, UsdGeom, UsdLux, UsdShade
from isaac_bridge.finish import bind, material, shell


def assembly_backdrop(stage):
    root="/World/LineSide/GuardedServiceCell"
    UsdGeom.Xform.Define(stage,root)
    coating=material(stage,"AccessPanel",(.085,.122,.123),.54,.36)
    metal=material(stage,"FoldedEdge",(.20,.245,.239),.40,.68)
    gasket=material(stage,"AccessSeal",(.029,.035,.035),.72,.04)
    glass=material(stage,"ServiceGlass",(.118,.194,.202),.24,.24)
    def plate(name,x,y,z,dims,mat,bevel=.003):
        shell(stage,root+"/"+name,(x,y,z),dims,bevel,mat)
    cx,cy=-2.62,2.21
    plate("Toe",cx,cy,.070,(.21,1.63,.140),gasket)
    plate("Frame",cx,cy,1.101,(.168,1.72,1.976),metal,.008)
    for j,offset in enumerate((-.419,.419)):
        y=cy+offset
        plate("Seal"+str(j),cx+.088,y,1.092,(.014,.835,1.918),gasket)
        plate("SlidingLeaf"+str(j),cx+.097,y,1.085,(.017,.817,1.887),coating,.007)
        plate("WiredWindow"+str(j),cx+.109,y,1.778,(.009,.648,.318),gasket,.012)
        plate("Glazing"+str(j),cx+.114,y,1.778,(.004,.621,.289),glass,.009)
        plate("HandleFoot"+str(j),cx+.119,cy+(-1 if j==0 else 1)*.058,1.08,(.042,.032,.123),metal)
        plate("Handle"+str(j),cx+.143,cy+(-1 if j==0 else 1)*.058,1.08,(.014,.016,.147),gasket)
    plate("Header",cx+.073,cy,2.104,(.188,1.82,.098),coating,.008)
    light=UsdLux.RectLight.Define(stage,root+"/BearingFill")
    light.CreateWidthAttr(.52);light.CreateHeightAttr(1.27);light.CreateIntensityAttr(2600.)
    light.CreateColorAttr((.91,.97,1.0))
    light.GetPrim().CreateAttribute("visibleInPrimaryRay",Sdf.ValueTypeNames.Bool).Set(False)
    light.AddTransformOp().Set(Gf.Matrix4d().SetLookAt(Gf.Vec3d(1.32,-1.13,1.98),Gf.Vec3d(0,0,.51),Gf.Vec3d(0,0,1)).GetInverse())


def check_pins(stage,asset,ops,frame,beauty,sensor,expose,dimensions):
    import numpy as np
    camera=UsdGeom.Camera.Get(stage,"/World/PickupCamera").GetCamera(Usd.TimeCode.Default()).frustum
    vp=np.array(camera.ComputeViewMatrix())@np.array(camera.ComputeProjectionMatrix())
    result={};original=[]
    for side,tint in (("l",(.001,2.5,2.5)),("r",(2.5,.001,2.5))):
        optical_index=list(asset["materials"]).index("deck_pin_"+side)
        key="/World/GuardianFinish/GripFinish%03d"%optical_index
        marker=material(stage,"BearingWitness"+side,(.004,.004,.004),.85,0,tint)
        found=[]
        for prim in ops["upper_"+side].GetAttr().GetPrim().GetChildren():
            binding=UsdShade.MaterialBindingAPI(prim).ComputeBoundMaterial()[0]
            if str(binding.GetPath())==key:
                found.append(prim);original.append((prim,binding));bind(prim,marker)
        if not found:raise ValueError("No optically surveyed physical endcap for "+side)
    prod,rgb=sensor(dimensions)
    try:tagged,_=expose(rgb,dimensions,48)
    finally:
        for prim,mat in original:bind(prim,mat)
        rgb.detach([prod]);prod.destroy()
    r,g,b=tagged.astype(np.int16).transpose(2,0,1)
    for side,signal in (("l",(b-r>40)&(g-r>42)),("r",(b-g>40)&(r-g>42))):
        xyz=frame["poses"][frame["links"].index("upper_"+side)][:3]
        edges=np.array([[xyz[0]+i*.050,xyz[1]+j*.055,xyz[2]+k*.050,1] for i in (-1,1) for j in (-1,1) for k in (-1,1)])
        def project(points):
            p=points@vp
            return (p[:,:2]/p[:,3,None]*[.5,-.5]+.5)*dimensions
        xy=project(edges)
        lo=np.clip(np.floor(xy.min(axis=0)).astype(int),0,dimensions)
        hi=np.clip(np.ceil(xy.max(axis=0)).astype(int),0,dimensions)
        signal=signal&(b>100)&(b-beauty[:,:,2]>35)
        n=int(signal[lo[1]:hi[1],lo[0]:hi[0]].sum())
        result[side]=dict(visible_pixels=n,projected_box_xy=[lo.tolist(),hi.tolist()],
                          pin_world_m=xyz,projected_center_px=project(np.array([[*xyz,1.]]))[0].tolist())
        if n<70:raise ValueError("Real recessed deck pin hidden on "+side+": "+str(n)+" pixels")
    return result
