"""Replace service skins on the recorded carrier with a sealed duplex scanner and task lamps."""
import math

import numpy as np
from pxr import Usd, UsdGeom

from isaac_bridge.endurance_vehicle import LINKS, side_plate, surface
from isaac_bridge.finish import material, shell
from isaac_bridge.industrial_vehicle import cylinder
from isaac_bridge.working_hall_vehicles import loom
from sim.endurance import model_sha256


def pressing(stage,path,stations,finish):
    """Loft radiused transverse sheet profiles, with independent planar end caps."""
    rings=[]
    for x,half,bottom,top,r in stations:
        ring=[]
        for sy,sz,degrees in ((1,1,0),(-1,1,90),(-1,-1,180),(1,-1,270)):
            cy=sy*(half-r);cz=top-r if sz>0 else bottom+r
            for j in range(7):
                a=math.radians(degrees+15*j)
                ring.append((x,cy+r*math.cos(a),cz+r*math.sin(a)))
        rings.append(ring)
    p=np.asarray(rings)
    tangent=np.roll(p,-1,axis=1)-np.roll(p,1,axis=1)
    hull=np.cross(tangent,np.gradient(p,axis=0))
    hull/=np.maximum(np.linalg.norm(hull,axis=-1,keepdims=True),1e-12)
    count=len(rings[0]);verts=p.reshape(-1,3).tolist();normals=hull.reshape(-1,3).tolist()
    faces=[]
    for j in range(len(rings)-1):
        for k in range(count):
            a=j*count+k;b=j*count+(k+1)%count
            faces.append((a,b,b+count,a+count))
    for ring,sign in ((rings[0],-1),(rings[-1],1)):
        offset=len(verts);verts.extend(ring);normals.extend([(sign,0.,0.)]*count)
        faces.append([offset+i for i in (range(count) if sign>0 else reversed(range(count)))])
    return surface(stage,path,verts,faces,finish,normals)


def swept_panel(stage,path,profiles,finish):
    """Form a plate whose leading edge and height both turn around the machine."""
    loops=[]
    for y,back,tip,low,high in profiles:
        d=min(.013,(tip-back)*.19); h=min(.006,(high-low)*.22)
        outline=((back,low+h),(back+d,low),(tip-d,low),(tip-.003,low+h*.8),
                 (tip,low+h*1.8),(tip,high-h),(tip-d*.70,high),(back+d,high-h*.24),(back,high-h))
        loops.append([(x,y,z) for x,z in outline])
    p=np.asarray(loops)
    n=p.shape[1];verts=[];normals=[];faces=[]
    for j in range(n):
        edge=p[:,(j+1)%n]-p[:,j]
        tangent=np.gradient((p[:,j]+p[:,(j+1)%n])*.5,axis=0)
        ns=np.cross(tangent,edge);ns/=np.maximum(np.linalg.norm(ns,axis=1,keepdims=True),1e-12)
        start=len(verts)
        for i in range(len(p)):
            verts.extend((p[i,j].tolist(),p[i,(j+1)%n].tolist()))
            normals.extend((ns[i].tolist(),ns[i].tolist()))
            if i:
                a=start+2*(i-1);faces.append([a,a+2,a+3,a+1])
    for plane,sign in ((p[0],-1),(p[-1],1)):
        start=len(verts);verts.extend(plane.tolist());normals.extend([(0.,sign,0.)]*n)
        faces.append([start+i for i in (range(n) if sign<0 else reversed(range(n)))])
    return surface(stage,path,verts,faces,finish,normals)


def mirror_profiles(half):
    return [(-y,*rest) for y,*rest in reversed(half[1:])]+half


def fit_front_module(stage,root):
    rover=str(root).rstrip("/")+"/Rover"
    datum=stage.GetPrimAtPath(rover)
    if not datum or datum.GetCustomDataByKey("canonical_sha256")!=model_sha256():
        raise ValueError("Expected an Endurance carrier with the model-bound link frames")
    origins={name:UsdGeom.Xformable(stage.GetPrimAtPath(rover+"/"+name)).GetLocalTransformation() for name in LINKS}
    base=rover+"/base";parent=base+"/WorkcellBody"
    if not stage.GetPrimAtPath(base+"/FactoryService"):
        raise ValueError("Install the tyre, clamp and service assembly before its front module")
    hide_paths=["Carrier/Front/Frame","Carrier/Front/Header","Carrier/Front/RemovableLid","Carrier/FrontScannerWindow",
                "Carrier/DockMarkPlate","Carrier/Front/ShockBumper","Carrier/Front/ImpactRetainer"]
    hide_paths += ["Carrier/"+p.GetName() for p in stage.GetPrimAtPath(base+"/Carrier").GetChildren()
                   if p.GetName().startswith(("DockPrint","ScannerLens","ScannerBezel","FrontMarker"))]
    hide_paths += ["Carrier/Front/"+p.GetName() for p in stage.GetPrimAtPath(base+"/Carrier/Front").GetChildren()
                   if p.GetName().startswith(("CoverScrew","Socket"))]
    for i in range(2):hide_paths+=["FactoryService/ScannerWing"+str(i),"FactoryService/WingAccent"+str(i)]
    for name in hide_paths:
        prim=stage.GetPrimAtPath(base+"/"+name)
        if not prim:raise ValueError("Missing archival optical surface "+name)
        UsdGeom.Imageable(prim).MakeInvisible()
    ceramic=material(stage,"CellCastEnamel",(.63,.62,.52),.39,.33)
    graphite=material(stage,"CellPressedGraphite",(.048,.066,.070),.37,.54)
    dark=material(stage,"CellShadowGap",(.016,.021,.023),.67,.11)
    rubber=material(stage,"CellCornerRubber",(.029,.031,.029),.73,.025)
    satin=material(stage,"CellBeadBlast",(.33,.38,.38),.36,.78)
    glass=material(stage,"CellSensorGlass",(.021,.052,.071),.13,.37)
    blue=material(stage,"CellOpticalCoating",(.028,.128,.182),.14,.56)
    lamp=material(stage,"CellWorkingLight",(.90,.90,.76),.22,.19,(1.80,1.72,1.34))
    turn=material(stage,"CellIndicator",(.80,.259,.025),.30,.20,(1.00,.219,.012))
    shell_sections=[(.184,.113,.166,.196,.011),(.211,.135,.155,.211,.017),
           (.284,.146,.149,.222,.024),(.416,.146,.147,.216,.024),
           (.484,.140,.148,.205,.020),(.518,.127,.147,.188,.014)]
    pressing(stage,parent+"/EnamelCowl",shell_sections,ceramic)
    pressing(stage,parent+"/ServiceGasket",[(.237,.100,.203,.218,.006),(.281,.118,.210,.2235,.006),
            (.415,.118,.204,.2175,.006),(.468,.108,.194,.209,.006)],dark)
    pressing(stage,parent+"/ServiceLid",[(.243,.097,.207,.220,.005),(.282,.113,.214,.227,.005),
            (.414,.114,.208,.221,.005),(.462,.105,.200,.2125,.005)],graphite)
    # The crash beam ends under a separately replaceable pair of rubber shoes.
    # At its shoulders the cantilevered enamel brow sweeps 64 mm back and
    # drops 21 mm, exposing a recessed binocular cassette between its lamps.
    swept_panel(stage,parent+"/CrushBeam",mirror_profiles([
        (0,.203,.548,.073,.123),(.061,.204,.547,.072,.123),(.111,.212,.536,.071,.121),
        (.138,.236,.518,.076,.119),(.147,.273,.478,.081,.118)]),graphite)
    swept_panel(stage,parent+"/DeepBrow",mirror_profiles([
        (0,.419,.560,.177,.210),(.036,.421,.558,.177,.208),(.066,.425,.553,.175,.206),
        (.093,.429,.541,.172,.203),(.117,.431,.526,.168,.199),
        (.137,.438,.509,.161,.192),(.148,.455,.496,.158,.189)]),ceramic)
    swept_panel(stage,parent+"/OpticalWell",mirror_profiles([
        (0,.474,.540,.115,.179),(.050,.474,.539,.116,.178),(.074,.474,.537,.117,.176),
        (.097,.476,.530,.119,.173),(.120,.473,.517,.123,.171),
        (.141,.463,.493,.124,.165)]),graphite)
    shell(stage,parent+"/SmokedOpticDoor",(.5416,0,.1518),(.003,.114,.045),.006,glass)
    for j,side in enumerate((-1,1)):
        y=side*.026
        cylinders=(("Mount",.5435,.0185,.0030,satin),("Gasket",.5453,.0162,.0016,dark),
                   ("Barrel",.547,.0138,.0022,graphite),("CoatedLens",.5485,.0118,.0011,blue),
                   ("Pupil",.5494,.0058,.0007,glass))
        for name,x,r,depth,finish in cylinders:
            cylinder(stage,parent+f"/Optic{j}"+name,(x,y,.1518),r,depth,"X",finish)
        # Thermally coupled light cartridge and a protective perimeter. The
        # bent guide continues along the outer cheek to the side repeater.
        cheek=[(y*side,b,t,lo,hi) for y,b,t,lo,hi in (
            (.065,.516,.538,.144,.168),(.084,.511,.536,.143,.167),
            (.102,.504,.530,.142,.165),(.120,.496,.519,.142,.163),(.134,.487,.507,.142,.159))]
        swept_panel(stage,parent+f"/LightCartridge{j}",sorted(cheek),dark)
        path=[(.5397,side*.068,.163),(.5384,side*.083,.162),(.5345,side*.094,.161),
              (.529,side*.105,.159),(.5182,side*.122,.155),(.508,side*.133,.151)]
        loom(stage,parent+f"/WhiteGuide{j}",path,.00275,lamp)
        loom(stage,parent+f"/TaskOptic{j}",[(.5392,side*.073,.151),
              (.5374,side*.083,.150),(.5340,side*.092,.149)],.0020,lamp)
        loom(stage,parent+f"/CornerRepeater{j}",[(.507,side*.134,.148),
              (.500,side*.138,.146),(.4932,side*.141,.145)],.0021,turn)
        lower=[(y*side,b,t,lo,hi) for y,b,t,lo,hi in (
            (.037,.520,.550,.084,.113),(.052,.521,.561,.072,.116),
            (.076,.517,.564,.068,.118),(.107,.509,.551,.070,.118),
            (.134,.493,.536,.077,.119),(.146,.471,.508,.084,.120))]
        swept_panel(stage,parent+f"/ImpactShoe{j}",sorted(lower),rubber)
        cylinder(stage,parent+f"/JawRetainer{j}",(.5488,side*.023,.098),.006,.002,"X",satin)
        cylinder(stage,parent+f"/RetainerSocket{j}",(.5500,side*.023,.098),.003,.0008,"X",dark)
        # Small cap retainers and a marked service pull are visible from above.
        for k,(x,z) in enumerate(((.276,.224),(.422,.219))):
            cylinder(stage,parent+f"/LidFastener{j}{k}",(x,side*.094,z),.004,.0015,"Z",satin)
        loom(stage,parent+f"/BumperReflector{j}",[(.5622,side*.072,.105),(.5630,side*.077,.105),
             (.560,side*.084,.105)],.0015,satin)
        panel=parent+f"/ServiceShoulder{j}"
        outline=[(-.228,.161),(-.202,.181),(.205,.182),(.239,.172),(.262,.157),
                 (.242,.143),(.167,.146),(.137,.155),(-.155,.155),(-.183,.147),(-.226,.147)]
        side_plate(stage,panel,outline,side*.219,.007,ceramic)
        shell(stage,parent+f"/BatteryGrip{j}",(-.026,side*.225,.145),(.113,.008,.011),.002,graphite)
        shell(stage,parent+f"/BatteryWitness{j}",(-.068,side*.2295,.145),(.014,.0015,.006),.0003,turn)
    shell(stage,parent+"/AccessPull",(.301,0,.226),(.038,.052,.004),.001,turn)
    for i in range(3):
        shell(stage,parent+f"/PullGrip{i}",(.293+i*.007,0,.2284),(.0018,.033,.0014),.0004,graphite)
    # The moulded lips yaw with the knuckles, independent of tyre rotation.
    for tag in ("fl","fr","rl","rr"):
        sign=1 if tag.endswith("l") else -1
        knuckle=rover+"/knuckle_"+tag+"/WorkcellArch"
        points=[];faces=[]
        for i in range(45):
            a=math.radians(27+126*i/44)
            for radius,y in ((.111,.038),(.115,.041),(.1205,.041),(.122,.0335),(.122,.0255)):
                points.append((radius*math.cos(a),sign*y,radius*math.sin(a)))
            if i:
                for j in range(4):
                    k=(i-1)*5+j
                    f=[k,k+5,k+6,k+1];faces.append(f if sign>0 else f[::-1])
        surface(stage,knuckle+"/ReturnedLip",points,faces,ceramic)
    for name,m in origins.items():
        if UsdGeom.Xformable(stage.GetPrimAtPath(rover+"/"+name)).GetLocalTransformation()!=m:
            raise ValueError("Bodywork altered a physical pose")
    return {"family":"LoadWise service front / duplex inspection optics","datum_sha256":model_sha256(),
            "front_skin_bounds_x_m":[.184,.565],"lens_centers_m":[[.5485,-.026,.1518],[.5485,.026,.1518]],
            "brow_center_and_shoulder_tip_m":[[.560,0,.210],[.496,.148,.189]],
            "guard_min_radius_m":.111,"wheel_radius_m":.100,"optical_only":True,
            "hidden_archival_surfaces":hide_paths,"optical_body_prims":sum(1 for _ in Usd.PrimRange(stage.GetPrimAtPath(parent))),
            "moving_links":list(LINKS),"trim_links":["base","knuckle_fl","knuckle_fr","knuckle_rl","knuckle_rr"]}
