"""Warehouse receiving station and fixed inspection lenses for the parts carrier."""
import base64
import math
from pathlib import Path

from pxr import Gf, Usd, UsdGeom, UsdLux

from isaac_bridge.finish import block,material,shell
from isaac_bridge.industrial_gallery import quad,textured


def test_bay(stage,cache):
    from operator_ui.export_studio_assets import texture_images
    cache=Path(cache);cache.mkdir(parents=True,exist_ok=True)
    textures=texture_images()
    for key in ('epoxy-srgb','epoxy-roughness','epoxy-normal'):
        (cache/(key+'.png')).write_bytes(base64.b64decode(textures[key].split(',',1)[1]))
    from isaac_bridge.industrial_racks import apply_environment
    from isaac_bridge.endurance_vehicle import stencil
    apply_environment(stage)
    floor=textured(stage,'ReceivingFloor',{'diffuseColor':cache/'epoxy-srgb.png','roughness':cache/'epoxy-roughness.png',
                                          'normal':cache/'epoxy-normal.png'})
    quad(stage,'/World/Bay/PouredFloor',[(-26,-8,0),(17,-8,0),(17,11,0),(-26,11,0)],floor,((0,0),(21.5,0),(21.5,9.5),(0,9.5)))
    ink=material(stage,'ReceivingGraphite',(.027,.037,.042),.43,.20)
    zinc=material(stage,'ReceivingZinc',(.32,.35,.34),.34,.72)
    paint=material(stage,'ReceivingWhite',(.69,.72,.67),.58)
    amber=material(stage,'ReceivingAmber',(.62,.30,.045),.56)
    for j,x in enumerate(range(-24,18,4)):
        block(stage,f'/World/Bay/ExpansionX{j}',(x,1.5,.00025),(.006,19,.0003),ink)
    for j,y in enumerate(range(-7,12,4)):
        block(stage,f'/World/Bay/ExpansionY{j}',(-4.5,y,.00034),(43,.006,.0003),ink)
    for j,x in enumerate(range(-19,12)):
        block(stage,f'/World/Bay/AisleEdge{j}',(x,-1.0,.0006),(.60,.032,.0004),amber)
    for j,yy in enumerate((4.22,4.32)):
        block(stage,f'/World/Bay/DockLine{j}',(5.45,yy,.00065),(1.24,.041,.0004),paint)
    # The receiving station is only visual architecture. It is outside the
    # swept delivery path and never adds obstacles to a recorded trial.
    for j,(x,y,title) in enumerate(((-2.2,5.98,'RECEIVING'),(6.6,5.98,'LINE SIDE'))):
        path=f'/World/Bay/Station{j}'
        shell(stage,path+'/Board',(x,y,1.53),(1.31,.034,.29),.010,ink)
        block(stage,path+'/Accent',(x-.610,y-.019,1.53),(.032,.003,.19),amber)
        stencil(stage,path+'/Lettering',title,.118,
                lambda u,v:(x-.51+u,y-.0181,1.475+v),paint)
        for k,side in enumerate((-.51,.51)):
            block(stage,path+f'/Stand{k}',(x+side,y+.010,.72),(.036,.036,1.44),zinc)
            shell(stage,path+f'/Foot{k}',(x+side,y+.010,.006),(.12,.102,.012),.002,ink)
    # Warehouse clerestory and overhead work lighting reveal tyre contact,
    # access-door seams, rack bearings, and the removable parts tote.
    dome=UsdLux.DomeLight.Define(stage,'/World/Lights/Ambient');dome.CreateIntensityAttr(320.)
    dome.CreateColorAttr((.84,.90,1.))
    sun=UsdLux.DistantLight.Define(stage,'/World/Lights/WindowKey');sun.CreateIntensityAttr(900.)
    sun.CreateColorAttr((1.,.90,.76));sun.CreateAngleAttr(3.5)
    sun.AddTransformOp().Set(Gf.Matrix4d().SetLookAt(Gf.Vec3d(4,-6,9),Gf.Vec3d(0,0,0),Gf.Vec3d(0,0,1)).GetInverse())
    for i,(eye,at,width,height,power,tint) in enumerate((
            ((1,-3.1,3.6),(0,0,.12),2.8,1.2,1300,(.86,.93,1.)),
            ((-2,2.9,3),(1,0,.3),3.9,.55,2750,(1.,.82,.67)),
            ((5,-2.7,3.2),(5.0,1,.4),3.1,1.1,1450,(.89,.94,1.)),
            ((1.8,-2.65,1.15),(1.8,.6,.16),4.75,1.0,1650,(.82,.91,1.)),
            ((6.25,-1.65,1.50),(4.8,1.1,.2),2.9,1.20,1500,(.88,.94,1.)),
            ((7,5.7,3.5),(5.1,3.3,.35),2.8,1.0,1700,(1.,.84,.70)))):
        lamp=UsdLux.RectLight.Define(stage,f'/World/Lights/Softbox{i}')
        lamp.CreateWidthAttr(width);lamp.CreateHeightAttr(height);lamp.CreateColorAttr(tint);lamp.CreateIntensityAttr(power)
        lamp.AddTransformOp().Set(Gf.Matrix4d().SetLookAt(Gf.Vec3d(*eye),Gf.Vec3d(*at),Gf.Vec3d(0,0,1)).GetInverse())


def aim(stage,base,view,inspection_height=None):
    cam=UsdGeom.Camera.Get(stage,'/World/EnduranceCamera')
    if not cam:
        cam=UsdGeom.Camera.Define(stage,'/World/EnduranceCamera')
        cam.AddTransformOp();cam.CreateHorizontalApertureAttr(36);cam.CreateVerticalApertureAttr(20.25)
        cam.CreateClippingRangeAttr((.024,100))
    x,y,z,qx,qy,qz,qw=base
    yaw=math.atan2(2*(qw*qz+qx*qy),1-2*(qy*qy+qz*qz))
    def point(forward,left,height):
        return Gf.Vec3d(x+forward*math.cos(yaw)-left*math.sin(yaw),
                        y+forward*math.sin(yaw)+left*math.cos(yaw),z+height)
    if view=='fall':
        # At the contact limit the rack projects sideways. Frame all nine
        # composed links from the opposite aisle so the side structure is seen.
        bb=UsdGeom.BBoxCache(Usd.TimeCode.Default(),['default','render'])
        bounds=bb.ComputeWorldBound(stage.GetPrimAtPath('/World/Rover')).ComputeAlignedBox()
        target=(bounds.GetMin()+bounds.GetMax())*.5
        offset=Gf.Vec3d(.41*math.cos(yaw)-2.55*math.sin(yaw),
                        .41*math.sin(yaw)+2.55*math.cos(yaw),.66)
        cam.GetOrderedXformOps()[0].Set(Gf.Matrix4d().SetLookAt(target+offset,target,Gf.Vec3d(0,0,1)).GetInverse())
        cam.GetFocalLengthAttr().Set(44)
        return
    height=.389 if inspection_height is None else inspection_height
    if view=='crossing':
        # One world-space camera photographs both independently driven policies.
        # The entire approach to the bend and the drop-off of the high load fit.
        eye=Gf.Vec3d(6.90,-2.65,1.90);target=Gf.Vec3d(4.02,1.0,.31)
        cam.GetOrderedXformOps()[0].Set(Gf.Matrix4d().SetLookAt(eye,target,Gf.Vec3d(0,0,1)).GetInverse())
        cam.GetFocalLengthAttr().Set(25.5)
        return
    layouts={'hero':((1.82,-2.43,.77+height),(.005,-.01,height-.022),48),
             'side':((.22,-2.68,.34+height),(-.005,-.02,height-.018),48),
             'overhead':((.05,-.03,2.47),(-.002,0,.18),48)}
    e,t,focal=layouts[view]
    up=Gf.Vec3d(-math.sin(yaw),math.cos(yaw),0) if view=='overhead' else Gf.Vec3d(0,0,1)
    cam.GetOrderedXformOps()[0].Set(Gf.Matrix4d().SetLookAt(point(*e),point(*t),up).GetInverse())
    cam.GetFocalLengthAttr().Set(focal)
