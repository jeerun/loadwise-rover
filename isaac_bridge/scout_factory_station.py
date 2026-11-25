"""Meter-scale optical kit for the industrial Scout's flat-floor handling experiment."""
import math

from pxr import Gf, Sdf, UsdGeom, UsdLux, UsdShade
from isaac_bridge.factory_studio_finishes import texture_input
from isaac_bridge.finish import bar, bind, block, material, shell
from isaac_bridge.industrial_racks import apply_environment


STATION = "/World/LineSide"


def station(stage, temporary):
    from PIL import Image, ImageDraw, ImageFont
    apply_environment(stage)
    UsdGeom.Imageable(stage.GetPrimAtPath("/World/ServiceCell")).MakeInvisible()
    for i in range(3):
        UsdLux.RectLight.Get(stage,f"/World/Task{i}").CreateIntensityAttr(0)
    UsdGeom.Xform.Define(stage, STATION)
    def finish(name, rgb, roughness, metal=0):
        return material(stage, "Cell3"+name, rgb,roughness,metal)
    painted=finish("MineralGreen",(.124,.221,.198),.42,.15)
    zinc=finish("Galvanized",(.40,.45,.44),.37,.75)
    silver=finish("SatinAlloy",(.53,.55,.51),.31,.72)
    dark=finish("Graphite",(.045,.061,.065),.46,.44)
    seam=finish("Elastomer",(.022,.028,.029),.72,.02)
    ivory=finish("Shell",(.49,.51,.46),.59,.06)
    blue=finish("BinBlue",(.083,.17,.20),.52,.04)
    kraft=finish("Chipboard",(.42,.29,.166),.86,.01)
    amber=finish("Signal",(.66,.315,.055),.46,.12)
    glazing=finish("WiredGlass",(.116,.180,.18),.24,.22)
    def box(name,center,size,mat,bevel=.003):
        shell(stage,STATION+"/"+name,center,size,bevel,mat)
    def cyl(name,center,radius,length,mat,axis="Z"):
        part=UsdGeom.Cylinder.Define(stage,STATION+"/"+name)
        part.CreateRadiusAttr(radius);part.CreateHeightAttr(length);part.CreateAxisAttr(axis)
        part.AddTranslateOp().Set(Gf.Vec3d(*center));bind(part.GetPrim(),mat)
    def plate(name,center,width,height,title,sub,face=ivory):
        image=Image.new("RGB",(640,160),(222,220,192));draw=ImageDraw.Draw(image)
        try:
            large=ImageFont.load_default(size=61);small=ImageFont.load_default(size=26)
        except TypeError:
            large=small=ImageFont.load_default()
        draw.rectangle((0,0,12,160),fill=(195,101,40))
        draw.text((32,6),title,font=large,fill=(36,46,42))
        draw.line((34,90,606,90),width=2,fill=(82,99,85))
        draw.text((36,100),sub,font=small,fill=(50,61,53))
        path=temporary/(name+".png");image.save(path)
        mat=finish("Label"+name,(.48,.49,.40),.69)
        texture_input(stage,mat,UsdShade.Shader.Get(stage,mat.GetPath().AppendChild("Surface")),"diffuseColor",path,True)
        x,y,z=center
        box(name+"Carriage",(x-.002,y,z),(.003,width+.009,height+.008),face)
        geo=UsdGeom.Mesh.Define(stage,STATION+"/"+name+"Ink")
        geo.CreatePointsAttr([(x,y-width/2,z-height/2),(x,y+width/2,z-height/2),
                              (x,y+width/2,z+height/2),(x,y-width/2,z+height/2)])
        geo.CreateFaceVertexCountsAttr([4]);geo.CreateFaceVertexIndicesAttr([0,1,2,3])
        UsdGeom.PrimvarsAPI(geo).CreatePrimvar("st",Sdf.ValueTypeNames.TexCoord2fArray,"vertex").Set([(0,0),(1,0),(1,1),(0,1)])
        geo.CreateSubdivisionSchemeAttr("none");bind(geo.GetPrim(),mat)

    # A real-size personnel door and the hardware around it provide familiar
    # references for a 240 mm tyre and a 600 mm material delivery surface.
    wx,wy=-3.28,-.26
    box("WallUnderWindow",(wx,wy,.42),(.11,3.30,.84),ivory,.006)
    box("WallSide",(wx,wy-.69,1.62),(.11,1.91,1.57),ivory,.006)
    box("WallHead",(wx,wy+.946,2.22),(.11,1.36,.37),ivory,.006)
    dy=.657
    box("DoorFrame",(wx+.074,dy,1.026),(.058,1.042,2.052),dark,.006)
    box("DoorSeal",(wx+.106,dy,1.025),(.011,.979,2.020),seam)
    box("DoorLeaf",(wx+.116,dy,1.022),(.019,.947,2.016),painted,.004)
    box("KickPlate",(wx+.130,dy,.170),(.007,.813,.235),zinc,.006)
    box("WindowReveal",(wx+.133,dy,1.504),(.013,.438,.495),dark,.011)
    box("SafetyGlass",(wx+.140,dy,1.504),(.006,.405,.464),glazing,.009)
    for k in range(7):
        yy=dy-.170+k*.057
        box("WindowWire"+str(k),(wx+.144,yy,1.504),(.001,.001,.461),zinc)
    box("HandleRose",(wx+.141,dy-.355,1.018),(.012,.043,.162),silver)
    cyl("HandleStem",(wx+.164,dy-.355,1.049),.012,.046,silver,"X")
    cyl("Lever",(wx+.189,dy-.307,1.049),.008,.115,silver,"Y")
    for k,z in enumerate((.235,1.030,1.824)):
        cyl("Hinge"+str(k),(wx+.130,dy+.481,z),.011,.115,zinc)
    plate("DoorID",(wx+.141,dy,1.94),.271,.073,"ASSEMBLY","CELL ACCESS")
    # ESD workbench. Levelled feet and the slotted support rail are exposed
    # on the nearer end instead of disappearing into a solid decorative box.
    cx,cy=-1.62,3.62
    box("BenchTop",(cx,cy,.876),(.76,1.68,.048),dark,.008)
    box("BenchSurface",(cx,cy,.897),(.741,1.66,.006),painted,.004)
    for i,x in enumerate((cx-.300,cx+.300)):
        box("Apron"+str(i),(x,cy,.795),(.044,1.52,.070),zinc)
        for j,y in enumerate((cy-.735,cy+.735)):
            key=f"Foot{i}{j}"
            box(key+"Upright",(x,y,.435),(.044,.044,.755),zinc)
            for side in (-1,1):
                box(key+"Key"+str(side+1),(x+.0223,y+side*.009,.435),(.0008,.004,.74),dark)
            cyl(key+"Stem",(x,y,.057),.009,.050,silver)
            cyl(key+"Seat",(x,y,.014),.039,.027,seam)
        box("Stretcher"+str(i),(x,cy,.162),(.033,1.48,.039),dark)
    box("BenchCrossbrace",(cx,cy-.735,.163),(.599,.035,.038),dark)
    box("Cabinet",(cx,cy-.467,.548),(.565,.435,.470),painted,.012)
    for i in range(3):
        z=.408+i*.131
        box("Drawer"+str(i),(cx+.287,cy-.467,z),(.018,.410,.121),ivory,.005)
        box("Pull"+str(i),(cx+.304,cy-.467,z+.036),(.020,.194,.018),dark)
    # Exchange bins are open to the camera. Ferrules and carton spacers in
    # the compartments give the parts a believable range of sizes.
    for j in range(3):
        x,y=cx+.075,cy-.515+j*.468
        name="Bin"+str(j)
        box(name+"Base",(x,y,.913),(.34,.394,.026),blue)
        box(name+"Back",(x-.159,y,1.019),(.016,.392,.206),blue)
        box(name+"Front",(x+.161,y,.956),(.012,.393,.080),blue)
        for side in (-1,1):
            box(name+"Rib"+str(side+1),(x,y+side*.192,.995),(.334,.012,.158),blue)
        for k in range(4):
            yy=y-.139+k*.091
            if j==1:
                box(name+"Pad"+str(k),(x,yy,.963),(.175,.067,.081),kraft)
            else:
                cyl(name+"Bushing"+str(k),(x,yy,.961),.021,.069,silver)
                cyl(name+"Socket"+str(k),(x,yy,.996),.012,.001,dark)
        plate(name+"Tag",(x+.169,y,.960),.165,.044,("BUSHES","SPACERS","SLEEVES")[j],"KITTING / 03",dark)
    # The cabinet cable enters a gland and follows the back wall of this
    # station. Its entire visible run is outside the flat pickup experiment.
    box("Disconnect",(cx+.168,cy+.70,.628),(.196,.145,.254),ivory,.012)
    box("Panel",(cx+.272,cy+.70,.63),(.011,.122,.201),dark)
    cyl("Switch",(cx+.284,cy+.70,.653),.031,.020,amber,"X")
    cable=UsdGeom.BasisCurves.Define(stage,STATION+"/MachineLead")
    cable.CreateTypeAttr("cubic");cable.CreateBasisAttr("catmullRom");cable.CreateWrapAttr("nonperiodic")
    pts=[(cx+.18,cy+.69,.52),(cx+.18,cy+.69,.52),(cx+.18,cy+.69,.42),
         (cx+.12,cy+.73,.25),(cx+.05,cy+.755,.13),(cx-.02,cy+.751,.11),
         (cx-.115,cy+.747,.117),(cx-.255,cy+.744,.165),(cx-.30,cy+.732,.18),(cx-.30,cy+.732,.18)]
    cable.CreateCurveVertexCountsAttr([len(pts)]);cable.CreatePointsAttr(pts);cable.CreateWidthsAttr([.014])
    cable.SetWidthsInterpolation("constant");bind(cable.GetPrim(),seam)
    for k,p in enumerate((pts[1],pts[-2])):
        cyl("CableGland"+str(k),p,.012,.021,dark)
    # Mark an exterior staging lane on the scanned concrete with an opening
    # for access to the pickup stand.
    for i,x in enumerate((-2.65,-1.73,-.81,.11,1.03)):
        block(stage,STATION+"/AisleDash"+str(i),(x,2.48,.00015),(.65,.042,.0003),amber)
    # Wide industrial task sources and the real shop radiance probe supply
    # broad sky reflections, soft directional contact shadows and rim light.
    target=Gf.Vec3d(.08,0,.47)
    lamps=[((1.2,-2.8,3.3),2.6,1.38,11200.,(.99,.96,.91)),
           ((-2.1,1.9,3.1),1.20,2.90,9200.,(.86,.93,1.)),
           ((1.4,2.5,2.7),1.15,1.00,3600.,(.98,.98,.94))]
    for i,(pos,width,height,power,tint) in enumerate(lamps):
        light=UsdLux.RectLight.Define(stage,STATION+"/Softbox"+str(i))
        light.CreateWidthAttr(width);light.CreateHeightAttr(height);light.CreateColorAttr(tint);light.CreateIntensityAttr(power)
        light.GetPrim().CreateAttribute("visibleInPrimaryRay",Sdf.ValueTypeNames.Bool).Set(False)
        light.AddTransformOp().Set(Gf.Matrix4d().SetLookAt(Gf.Vec3d(*pos),target,Gf.Vec3d(0,0,1)).GetInverse())
    return dict(name="Line-side kitting and assembly",authored_geometry="Original optical dressing",
                door_leaf_height_m=2.016,work_surface_top_m=.900,bin_inside_width_m=.380,
                workstation_center_xy_m=[cx,cy],floor_height_m=0.,observed_contact="Gazebo raw source and robot")
