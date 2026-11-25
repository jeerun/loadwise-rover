"""Optical receiving hall around the measured two-carrier passing fixture (metres, Z up)."""
from collections import Counter
import math
from pathlib import Path
import random

from pxr import Gf, Sdf, UsdGeom, UsdShade
from isaac_bridge.finish import bar, bind, block, material, shell
from isaac_bridge.industrial_gallery import quad, textured

ROOT = "/World/WorkingHall"
ASSETS = Path(__file__).resolve().parents[1] / "assets/factory-optics"


class Shop:
    def __init__(self, stage):
        self.stage = stage
        self.count = Counter()
        self.section = "Envelope"
        self.mats = {}
        UsdGeom.Xform.Define(stage, ROOT)
        palette = {
            "ivory": ((.65,.67,.62), .48, .18), "wall": ((.48,.52,.50), .66, .12),
            "channel": ((.25,.31,.32), .39,.63), "zinc": ((.49,.53,.52),.32,.81),
            "iron": ((.052,.075,.082),.45,.52), "black": ((.027,.031,.03),.72,.04),
            "blue": ((.043,.141,.196),.39,.46), "beam": ((.72,.150,.021),.39,.36),
            "yellow": ((.78,.46,.045),.48,.23), "white": ((.73,.72,.64),.57,.03),
            "kraft": ((.40,.248,.119),.78,0), "kraft2": ((.50,.333,.176),.81,0),
            "kraft3": ((.39,.293,.193),.8,0), "tape": ((.32,.218,.119),.39,.05),
            "tote": ((.040,.120,.128),.42,.05), "belt": ((.059,.068,.059),.74,.08),
            "roller": ((.48,.49,.46),.24,.84), "tag": ((.77,.756,.65),.67,0),
            "green": ((.095,.36,.182),.25,.12), "red": ((.58,.038,.023),.38,.16),
            "window": ((.51,.65,.68),.28,.2), "glass": ((.063,.121,.138),.19,.34),
        }
        for key,(rgb,rough,metal) in palette.items():
            glow = (.65,.82,.90) if key == "window" else None
            self.mats[key] = material(stage,"WorkingHall_"+key,rgb,rough,metal,glow)
        self.mats["wood"] = textured(stage,"WorkingHallTimber",{"diffuseColor": ASSETS/"plywood_diff_1k.jpg"})
        self.mats["concrete"] = textured(stage,"WorkingHallSlab",{
            "diffuseColor": ASSETS/"workcell-print/sealed-slab.jpg",
            "roughness": ASSETS/"workcell-print/sealed-roughness.png",
            "normal": ASSETS/"concrete_floor_02_nor_gl_1k.jpg"})
        normal = UsdShade.Shader.Get(stage,self.mats["concrete"].GetPath().AppendChild("MapNormal"))
        normal.GetInput("scale").Set((.42,.42,2.,1.))
        normal.GetInput("bias").Set((-.21,-.21,-1.,0.))
        for key,r in (("wood",.74),):
            shader = UsdShade.Shader.Get(stage,self.mats[key].GetPath().AppendChild("Surface"))
            shader.CreateInput("roughness",Sdf.ValueTypeNames.Float).Set(r)

    def path(self, name):
        self.count[self.section] += 1
        return f"{ROOT}/{self.section}/{name}_{self.count[self.section]}"

    def box(self, part, c, dims, surface, bevel=0):
        path = self.path(part)
        if bevel:
            shell(self.stage,path,c,dims,bevel,self.mats[surface])
        else:
            block(self.stage,path,c,dims,self.mats[surface])

    def tube(self, part, c, axis, radius, width, surface):
        cyl = UsdGeom.Cylinder.Define(self.stage,self.path(part))
        cyl.CreateAxisAttr(axis); cyl.CreateRadiusAttr(radius); cyl.CreateHeightAttr(width)
        cyl.AddTranslateOp().Set(Gf.Vec3d(*c))
        bind(cyl.GetPrim(),self.mats[surface])

    def rod(self, part, a, b, w, h, finish):
        bar(self.stage,self.path(part),a,b,w,h,self.mats[finish])

    def label(self, part, x,y,z, width,height, art):
        # Labels face the aisle (-Y). Artwork is original and shared across bins.
        if art not in self.mats:
            self.mats[art] = textured(self.stage,"WorkingHallPrint_"+art,
                                        {"diffuseColor": ASSETS/"workcell-print"/(art+".png")})
        quad(self.stage,self.path(part),[(x-width/2,y,z-height/2),(x+width/2,y,z-height/2),
             (x+width/2,y,z+height/2),(x-width/2,y,z+height/2)],self.mats[art],
             ((0,0),(1,0),(1,1),(0,1)))

    def plank(self, part, x,y,z, w,d,h):
        # Map veneer over each broad face in metres; avoid a single solid beige pallet.
        self.box(part,(x,y,z),(w,d,h),"kraft3",.002)
        for axis in ("front","top","side"):
            a,b,c=w/2,d/2,h/2
            if axis=="front":
                pts=[(x-a,y-b-.0002,z-c),(x+a,y-b-.0002,z-c),(x+a,y-b-.0002,z+c),(x-a,y-b-.0002,z+c)];u,v=w,h
            elif axis=="side":
                pts=[(x+a+.0002,y-b,z-c),(x+a+.0002,y+b,z-c),(x+a+.0002,y+b,z+c),(x+a+.0002,y-b,z+c)];u,v=d,h
            else:
                pts=[(x-a,y-b,z+c+.0002),(x+a,y-b,z+c+.0002),(x+a,y+b,z+c+.0002),(x-a,y+b,z+c+.0002)];u,v=w,d
            offset=(x*13.7+y*7.3+z*3.4)%1
            quad(self.stage,self.path("Veneer"),pts,self.mats["wood"],((offset,0),(offset+u,0),(offset+u,v),(offset,v)))

    def cable(self, name, points, radius, surface):
        c = UsdGeom.BasisCurves.Define(self.stage,self.path(name))
        c.CreateTypeAttr("cubic"); c.CreateBasisAttr("bspline"); c.CreateWrapAttr("nonperiodic")
        pts=[points[0],points[0],*points,points[-1],points[-1]]
        c.CreateCurveVertexCountsAttr([len(pts)]);c.CreatePointsAttr(pts);c.CreateWidthsAttr([2*radius])
        c.SetWidthsInterpolation("constant");bind(c.GetPrim(),self.mats[surface])


def building(s):
    s.section="Building"
    quad(s.stage,s.path("JointedSlab"),[(-10.5,-5.5,0),(10.5,-5.5,0),(10.5,5.7,0),(-10.5,5.7,0)],
         s.mats["concrete"],((0,0),(8.75,0),(8.75,4.67),(0,4.67)))
    for x in (-8.65,-4.75,-.85,3.05,6.95):
        s.box("SawCut",(x,.1,.00013),(.005,11,.0002),"iron")
    for y in (-3.60,2.25):
        s.box("SawCut",(0,y,.00014),(21,.006,.0002),"iron")
    for y in (1.16,-2.36):
        s.box("AisleEdge",(0,y,.0004),(17.8,.042,.0004),"yellow")
    s.box("NorthWall",(0,5.63,2.83),(21,.14,5.66),"wall")
    s.box("NorthPlinth",(0,5.53,.26),(21,.10,.52),"channel")
    s.box("EastWall",(10.46,.08,2.76),(.12,11.02,5.52),"wall")
    s.box("WestWall",(-10.46,.08,2.76),(.12,11.02,5.52),"ivory")
    for i in range(-48,49):
        s.box("CladdingSeam",(i*.212,5.548,2.84),(.014,.028,4.62),"wall")
    for x in (-8.,-4.,0.,4.,8.):
        s.box("ClerestoryFrame",(x,5.49,4.14),(3.74,.11,1.19),"iron")
        for j in range(4):
            s.box("DaylightGlass",(x-1.382+j*.92,5.424,4.14),(.881,.012,1.06),"window")
        s.box("SteelMullion",(x,5.406,4.1),(3.74,.028,.043),"channel")
    for x in (-9.6,-6.4,-3.2,0,3.2,6.4,9.6):
        s.box("ColumnWeb",(x,5.18,2.53),(.075,.2,5.06),"zinc")
        for y in (5.04,5.32):s.box("ColumnFlange",(x,y,2.53),(.25,.036,5.06),"channel")
        s.box("ColumnBase",(x,5.15,.017),(.39,.44,.034),"iron")
        s.box("BottomChord",(x,0,4.75),(.075,10.75,.094),"ivory")
        s.box("Rafter",(x,0,5.44),(.125,10.75,.12),"ivory")
        for k in range(10):
            y=-5.36+k*1.073
            s.rod("WarrenWeb",(x,y,4.8 if k%2==0 else 5.39),
                  (x,y+1.073,5.39 if k%2==0 else 4.8),.047,.045,"ivory")
    for y in (-4.7,-1.8,1.1,4.0):s.box("Purlin",(0,y,5.53),(20.8,.085,.092),"channel")
    # A panelled loading door with bump seals and inset vision strips.
    s.box("DoorReveal",(-10.34,.20,1.91),(.14,3.44,3.82),"iron")
    for i in range(13):
        s.box("DoorSlat",(-10.25,.20,.145+i*.28),(.07,3.2,.268),"channel",.007)
    for yy in (-.83,.16,1.15):
        s.box("DoorVision",(-10.2,yy,1.83),(.027,.74,.178),"glass",.012)
    # East receiving portal. A segmented shutter, two inset lites and rubber
    # dock seals break up the wall behind the induction machine.
    ydoor = 1.22
    s.box("EastDockOpening",(10.32,ydoor,1.70),(.18,3.38,3.4),"iron")
    for i in range(13):
        s.box("EastDockSection",(10.19,ydoor,.128+i*.246),(.075,3.08,.233),"channel",.013)
    for yy in (ydoor-.92,ydoor,ydoor+.92):
        s.box("GlazingGasket",(10.141,yy,1.60),(.025,.718,.174),"black",.010)
        s.box("RecessedGlass",(10.122,yy,1.60),(.013,.64,.123),"glass",.009)
    for yy in (ydoor-1.68,ydoor+1.68):
        s.box("InflatableSeal",(10.13,yy,1.54),(.23,.19,3.08),"black",.035)
        s.box("DockBuffer",(10.02,yy,.298),(.22,.26,.56),"black",.033)
    s.box("DockHood",(10.09,ydoor,3.28),(.28,3.58,.23),"black",.03)
    for yy in (-3.70,-1.95,3.91,5.09):
        s.box("WallPilaster",(10.30,yy,2.68),(.17,.142,5.36),"channel")
    for j in range(4):
        yy=-2.26+j*.13
        s.tube("RigidConduit",(10.27,yy,1.43),"Z",.023,2.81,"zinc")
        s.tube("ConduitCollar",(10.27,yy,.83),"Z",.034,.038,"iron")
    s.box("DoorPendant",(10.18,3.39,1.04),(.18,.19,.29),"yellow",.015)
    for j,mat in enumerate(("green","red")):
        s.tube("DoorButton",(10.079,3.39,1.086-j*.083),"X",.026,.03,mat)
    for x in (-6.4,0,6.4):
        for ylamp in (-1.1,2.3):
            s.box("TrunkLight",(x,ylamp,4.40),(1.57,.146,.065),"channel",.007)
            s.box("Diffuser",(x,ylamp,4.361),(1.50,.125,.013),"window",.004)
            for dx in (-.52,.52):s.rod("Hanger",(x+dx,ylamp,4.43),(x,ylamp,4.71),.006,.006,"iron")
    for y in (-1.62,2.0):
        s.tube("DockBollard",(-9.93,y,.41),"Z",.065,.82,"yellow")
        s.tube("BollardBand",(-9.93,y,.59),"Z",.067,.075,"black")


def pallet(s,x,y,z):
    for dy in (-.36,0,.36):
        s.plank("FootBoard",x,y+dy,z+.013,1.10,.105,.026)
        for dx in (-.45,0,.45):s.box("PalletBlock",(x+dx,y+dy,z+.064),(.135,.106,.076),"kraft3",.002)
    for dx in (-.48,-.288,-.096,.096,.288,.48):
        s.plank("DeckBoard",x+dx,y,z+.116,.157,.84,.028)
    return z+.130


def carton(s,x,y,z,w,d,h,tint,rng):
    s.box("Carton",(x,y,z+h/2),(w,d,h),tint,.012)
    s.box("GummedTape",(x+.035,y,z+h+.0008),(.041,d-.003,.0015),"tape")
    s.box("TapeFold",(x+.035,y-d/2-.001,z+h-.026),(.041,.0015,.052),"tape")
    s.label("Waybill",x-.11*w,y-d/2-.002,z+.55*h,min(.155,w*.4),min(.078,h*.35),rng.choice(("freight","parts")))
    s.box("BottomSeam",(x,y-d/2-.0005,z+.009),(w-.018,.001,.004),"tape")


def stores(s):
    rng=random.Random(443)
    s.section="PalletStores"; y=3.72; first=-8.9; span=2.44
    for i in range(6):
        x=first+i*span
        for yy in (y-.55,y+.55):
            s.box("Upright",(x,yy,1.76),(.086,.082,3.52),"blue",.004)
            s.box("AnchorPlate",(x,yy,.012),(.17,.18,.024),"zinc",.004)
            for k in range(22):
                s.box("BeamSlot",(x,yy-.042, .16+k*.15),(.021,.002,.031),"iron",.0015)
            if yy<y:
                s.box("UprightProtector",(x,yy-.045,.184),(.125,.15,.363),"yellow",.008)
        for k in range(3):
            s.rod("FrameBrace",(x,y-.50,.36+k*.93),(x,y+.5,1.23+k*.93),.038,.026,"zinc")
            s.rod("FrameBrace",(x,y+.50,.36+k*.93),(x,y-.5,1.23+k*.93),.038,.026,"zinc")
    for i in range(5):
        x=first+(i+.5)*span
        for k,z in enumerate((.16,1.37,2.57)):
            for yy in (y-.55,y+.55):
                s.box("Beam",(x,yy,z),(span-.082,.083,.119),"beam",.004)
                s.box("RolledLip",(x,yy-.008,z+.054),(span-.092,.095,.012),"beam")
            for dx in (-.60,.60):
                if (i,k,dx) in ((3,1,.60),(0,2,-.60)):continue
                xc=x+dx; top=pallet(s,xc,y,z+.060)
                kind=(i+k+int(dx>0))%5
                if kind==0:
                    s.plank("ExportCase",xc,y,top+.315,1.00,.73,.63)
                    for xx in (xc-.38,xc+.38):
                        s.plank("CaseBatten",xx,y-.378,top+.315,.073,.032,.63)
                        s.box("CaseStrap",(xx,y,top+.632),(.016,.75,.002),"iron")
                    s.label("CaseMark",xc,y-.369,top+.36,.22,.11,"parts")
                elif kind==1:
                    for j in range(2):
                        b=top+.16+j*.312
                        s.box("TransitBin",(xc,y,b),(.995,.72,.30),"tote",.018)
                        s.box("ReturnLip",(xc,y,b+.132),(1.025,.75,.039),"tote",.007)
                        for col in range(7):
                            s.box("MouldedRib",(xc-.45+col*.15,y-.367,b),(.016,.016,.23),"tote",.002)
                        s.label("StockCard",xc-.20,y-.373,b,.15,.073,"freight")
                else:
                    for row in range(2 if kind!=4 else 1):
                        for col in range(2):
                            ww=.47+rng.uniform(-.022,.024);hh=.286
                            carton(s,xc+(col-.5)*.508,y+(.02 if col==1 else -.015),top+row*hh,
                                   ww,.64,hh,rng.choice(("kraft","kraft2","kraft3")),rng)
            s.label("LocationTag",x-.83,y-.594,z,.20,.085,"bin")
        if i in (1,3):
            s.box("AisleBoard",(x, y-.63,3.32),(.53,.034,.64),"iron",.006)
            s.label("Location",x,y-.649,3.32,.50,.60,"aisle"+str(i))


def receiving_line(s):
    s.section="RollerInduction"; y=2.54; start=4.12; end=8.28; mid=(start+end)/2
    for yy in (y-.335,y+.335):
        s.box("FoldedRail",(mid,yy,.730),(end-start,.046,.15),"blue",.004)
        s.box("ReturnFlange",(mid,yy,.657),(end-start,.082,.014),"zinc")
        for x in (4.36,6.20,8.04):
            s.box("WeldedLeg",(x,yy,.356),(.069,.061,.595),"channel",.003)
            s.tube("LevelingScrew",(x,yy,.047),"Z",.017,.072,"zinc")
            s.tube("Footpad",(x,yy,.013),"Z",.06,.024,"black")
            s.rod("KneeBrace",(x,yy,.44),(x+.19,yy,.65),.024,.027,"zinc")
    for i in range(60):
        x=start+.055+i*.0686
        s.tube("Roller",(x,y,.797),"Y",.0275,.622,"roller")
        s.tube("Axle",(x,y-.361,.797),"Y",.008,.012,"zinc")
    s.box("ReductionGear",(4.78,y-.45,.588),(.19,.20,.169),"blue",.012)
    s.tube("DriveMotor",(4.79,y-.445,.47),"X",.098,.255,"iron")
    for i in range(9):
        s.tube("MotorFin",(4.68+i*.026,y-.445,.47),"X",.106,.009,"channel")
    for x in (4.28,7.91):
        s.box("PhotoEyeBracket",(x,y-.362,.86),(.028,.035,.16),"zinc")
        s.box("PhotoEye",(x,y-.363,.938),(.073,.033,.047),"iron",.003)
        s.cable("SensorLead",[(x,y-.37,.93),(x+.04,y-.40,.81),(x+.10,y-.39,.64),(x+.26,y-.36,.63)],.004,"black")
    # Rail guide posts and trays give a visible interface to the receiving axes.
    for yy in (y-.258,y+.258):
        s.tube("ProductGuide",(mid,yy,.929),"X",.013,3.93,"zinc")
        for xx in (4.32,5.55,6.83,8.04):
            s.box("GuidePost",(xx,yy,.86),(.021,.025,.146),"iron")
    s.box("LineCabinet",(7.93,3.72,.73),(1.01,.53,1.42),"ivory",.018)
    for x in (7.69,8.17):
        s.box("AccessDoor",(x,3.444,.75),(.45,.034,1.30),"wall",.009)
        s.box("TwistLatch",(x+.145,3.418,.79),(.027,.023,.101),"iron",.005)
    for i in range(9):s.box("Louver",(7.69,3.423,.36+i*.033),(.26,.014,.009),"channel")
    s.cable("Conduit",[(7.94,3.53,.052),(7.86,3.28,.035),(7.52,3.13,.035),(7.40,2.93,.21),(7.36,2.89,.63)],.016,"iron")
    # Guarded inspection head at the exit. Stock can enter through the open conveyor mouth.
    for x in (6.60,7.34):
        for yy in (y-.394,y+.394):s.box("GuardPost",(x,yy,1.146),(.045,.045,.78),"zinc",.002)
    s.box("HeadBridge",(6.97,y,1.543),(.83,.87,.10),"ivory",.012)
    s.box("TopHood",(6.97,y+.06,1.651),(.55,.47,.15),"wall",.018)
    for i in range(11):s.box("SideGuardWire",(6.63+i*.065,y-.393,1.16),(.006,.006,.635),"iron")
    for i in range(9):s.box("SideGuardWire",(6.97,y-.393,.871+i*.074),(.69,.006,.006),"iron")
    s.box("ScanHead",(6.97,y,1.419),(.23,.23,.139),"channel",.009)
    s.tube("ScannerLens",(6.97,y,1.332),"Z",.054,.042,"glass")
    s.tube("StackLightStem",(7.34,y-.33,1.708),"Z",.017,.243,"zinc")
    for z,mat in ((1.859,"green"),(1.916,"yellow"),(1.973,"red")):
        s.tube("StackLens",(7.34,y-.33,z),"Z",.042,.052,mat)
    carton(s,5.32,y,.825,.47,.40,.318,"kraft2",random.Random(8))
    s.box("LinePlacard",(5.17,y-.370,.737),(.53,.012,.115),"ivory")
    s.label("LineNumber",5.17,y-.378,.738,.51,.10,"line")


def build(stage):
    """Add an inert set around the untouched six barriers and original twin vehicle poses."""
    if stage.GetPrimAtPath(ROOT):
        raise ValueError("Working hall already built on this stage")
    s=Shop(stage);building(s);stores(s);receiving_line(s)
    return {"units":"m","up_axis":"Z","root":ROOT,"dimensions_m":[21.,11.2,5.66],
            "authored_parts":dict(s.count),"mode":"Optical surroundings of the recorded flat passing fixture",
            "stationary_equipment":["selective pallet rack","roller induction conveyor","inspection arch","drive cabinet"],
            "surface_assets":[p.relative_to(ASSETS.parent.parent).as_posix() for p in
                              [ASSETS/"concrete_floor_02_diff_1k.jpg",ASSETS/"concrete_floor_02_nor_gl_1k.jpg",
                               ASSETS/"plywood_diff_1k.jpg",*sorted((ASSETS/"workcell-print").glob("*.*"))]]}
