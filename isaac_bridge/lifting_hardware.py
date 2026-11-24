"""Optical linkages for measured cargo-deck and fork-carriage replay (metres, Z up)."""
import math
from pxr import Gf, UsdGeom
from isaac_bridge.finish import bar, bind, material, shell
from isaac_bridge.industrial_vehicle import cylinder


def finish_set(stage):
    return {name: material(stage, "Lift"+name, rgb, rough, metal)
            for name, rgb, rough, metal in (
                ("Casting", (.117,.143,.145), .36,.47), ("Blade", (.34,.407,.414),.32,.60),
                ("Inner", (.146,.176,.183),.39,.55), ("Shoe", (.055,.068,.070),.42,.44),
                ("Nickel", (.44,.51,.52),.23,.85), ("Bronze", (.40,.234,.086),.36,.70),
                ("Ochre", (.54,.296,.055),.42,.35), ("Seal", (.014,.021,.023),.73,.04))}


def rocker(stage,path,length,width,finish):
    """Lightened plate with shaped bearing bosses and a cut-through longitudinal eye."""
    xz=[(-.010,-.011),(0,-.017),(.022,-.013),(.051,-.009),
        (length-.053,-.009),(length-.020,-.014),(length,-.017),(length+.011,-.011),
        (length+.016,0),(length+.010,.011),(length,.017),(length-.020,.014),
        (length-.054,.009),(.050,.009),(.021,.014),(0,.017),(-.011,.010),(-.016,0)]
    inset=[(.018,-.003),(.022,-.005),(.034,-.005),(.052,-.004),
           (length-.053,-.004),(length-.034,-.005),(length-.022,-.005),(length-.018,-.003),
           (length-.017,0),(length-.018,.003),(length-.022,.005),(length-.034,.005),
           (length-.053,.004),(.052,.004),(.034,.005),(.022,.005),(.018,.003),(.017,0)]
    # A broad forged web and rounded bearing islands read clearly even in the folded position.
    pts=[(x,y,z*(1.45 if ring is xz and .035<x<length-.035 else 1.13)) for ring,y in
         ((xz,-width*.5),(inset,-width*.5),(xz,width*.5),(inset,width*.5)) for x,z in ring]
    n=len(xz)
    faces=[]
    for i in range(n):
        j=(i+1)%n
        faces.extend(((i,j,j+n,i+n),(i+2*n,i+3*n,j+3*n,j+2*n),
                      (i,i+2*n,j+2*n,j),(i+n,j+n,j+3*n,i+3*n)))
    mesh=UsdGeom.Mesh.Define(stage,path)
    mesh.CreatePointsAttr(pts)
    mesh.CreateFaceVertexCountsAttr([4]*len(faces))
    mesh.CreateFaceVertexIndicesAttr([k for face in faces for k in face])
    mesh.CreateSubdivisionSchemeAttr("none")
    mesh.CreateDoubleSidedAttr(True)
    bind(mesh.GetPrim(),finish)


def mount(stage,path):
    frame=UsdGeom.Xform.Define(stage,path)
    return frame.AddTranslateOp(),frame.AddRotateYOp()


def pin(stage,path,side,m):
    op=UsdGeom.Xform.Define(stage,path).AddTranslateOp()
    cylinder(stage,path+"/Bush",(0,0,0),.0118,.041,"Y",m["Bronze"])
    cylinder(stage,path+"/Washer",(0,side*.0197,0),.0130,.003,"Y",m["Nickel"])
    cylinder(stage,path+"/Cap",(0,side*.0222,0),.0085,.003,"Y",m["Casting"])
    return op


class DeckLinkage:
    """Two paired pantographs, driven only by measured deck-to-base separation."""
    span=.320
    lower=.279
    pivot_x=-.155
    ys=(-.190,.065)

    def __init__(self,stage,base,tray):
        self.arms=[]
        self.pins=[]
        self.slides=[]
        self.top_shoes=[]
        m=finish_set(stage)
        root=base+"/LiftMount"
        UsdGeom.Xform.Define(stage,root)
        for side,y in enumerate(self.ys):
            tag=root+f"/Bank{side}"
            opath=tray+f"/Bank{side}"
            for support,stem,z in ((tag,tag,.267),(opath,opath,-.012)):
                shell(stage,stem+"Track",(.008,y if support==tag else y+.06,z),(.384,.040,.014),.003,m["Casting"])
                for edge in (-1,1):
                    shell(stage,stem+f"Edge{edge+1}",(.008,(y if support==tag else y+.06)+edge*.017,z+.005),
                          (.378,.005,.005),.0014,m["Nickel"])
            for j,x in enumerate((-.183,.181)):
                shell(stage,tag+f"Lug{j}",(x,y,.267),(.047,.047,.012),.003,m["Inner"])
                for sy in (-1,1):
                    cylinder(stage,tag+f"LugBolt{j}_{sy+1}",(x,y+sy*.017,.273),.0033,.002,"Z",m["Nickel"])
            slide=UsdGeom.Xform.Define(stage,tag+"LowerShoe").AddTranslateOp()
            shell(stage,tag+"LowerShoe/Foot",(0,0,-.004),(.047,.037,.016),.003,m["Inner"])
            shell(stage,tag+"LowerShoe/Gib",(0,0,-.008),(.054,.044,.005),.001,m["Bronze"])
            self.slides.append((y,slide))
            top=UsdGeom.Xform.Define(stage,opath+"UpperShoe").AddTranslateOp()
            shell(stage,opath+"UpperShoe/Gib",(0,0,-.001),(.050,.042,.012),.003,m["Bronze"])
            self.top_shoes.append((y+.06,top))
            for tier in (0,1):
                for cross in (0,1):
                    path=tag+f"Rocker{tier}{cross}"
                    pos,rot=mount(stage,path)
                    rocker(stage,path+"/Web",self.span,.014,m["Ochre" if cross==0 else "Blade"])
                    for end in (0,1):
                        cylinder(stage,path+f"/Eye{end}",(self.span*end,0,0),.014,.014,"Y",m["Casting"])
                    self.arms.append((y,tier,cross,pos,rot))
            for joint in ("bottomL","bottomR","middleL","middleR","topL","topR","crossLow","crossHigh"):
                self.pins.append((y,joint,pin(stage,tag+"/"+joint,-1 if side==0 else 1,m)))
        # Two side columns share transverse pivot shafts, lower rack, and a screw jack.
        for i,z in enumerate((.268,)):
            for k,x in enumerate((-.155,.155)):
                shell(stage,root+f"/BaseCross{i}{k}",(x,-.0625,z),(.038,.281,.014),.003,m["Casting"])
        self.yoke=UsdGeom.Xform.Define(stage,root+"/SliderCross").AddTranslateOp()
        cylinder(stage,root+"/SliderCross/Shaft",(0,0,0),.009,.249,"Y",m["Nickel"])
        shell(stage,root+"/SliderCross/LeadNut",(0,0,0),(.043,.053,.033),.005,m["Bronze"])
        cylinder(stage,root+"/LeadScrew",(.010,-.0625,.282),.0058,.363,"X",m["Nickel"])
        shell(stage,root+"/Transmission",(-.202,-.0625,.285),(.081,.077,.043),.007,m["Casting"])
        cylinder(stage,root+"/Motor",(-.179,.012,.283),.023,.106,"Y",m["Inner"])
        for k in range(6):
            cylinder(stage,root+f"/CoolingRing{k}",(-.179,-.025+k*.014,.283),.025,.004,"Y",m["Casting"])
        # A captive diagonal damper pivots with the lower stage. Both ends land
        # on measured-height linkage endpoints; the sleeve never changes length.
        self.damper=UsdGeom.Xform.Define(stage,root+"/DiagonallyMountedDamper").AddTransformOp()
        ram=root+"/DiagonallyMountedDamper"
        cylinder(stage,ram+"/LeverEye",(0,0,0),.018,.031,"Y",m["Casting"])
        cylinder(stage,ram+"/PressureTube",(0,0,.090),.021,.149,"Z",m["Blade"])
        cylinder(stage,ram+"/EndPlug",(0,0,.023),.024,.012,"Z",m["Casting"])
        cylinder(stage,ram+"/Gland",(0,0,.165),.023,.012,"Z",m["Bronze"])
        tube=UsdGeom.Xform.Define(stage,ram+"/ExposedShaft")
        self.piston=(tube.AddTranslateOp(),tube.AddScaleOp())
        cylinder(stage,ram+"/ExposedShaft/Rod",(0,0,0),.009,1,"Z",m["Nickel"])
        shell(stage,root+"/DamperMount",(.109,-.157,.277),(.053,.048,.028),.004,m["Casting"])
        self.ties=[]
        middle=UsdGeom.Xform.Define(stage,root+"/MiddleTrunnion")
        self.middle_tie=middle.AddTranslateOp()
        cylinder(stage,str(middle.GetPath())+"/CrossTube",(0,0,0),.010,.266,"Y",m["Blade"])
        shell(stage,str(middle.GetPath())+"/DamperClevis",(0,-.0945,0),(.032,.031,.031),.005,m["Casting"])
        for level in range(2):
            tie=UsdGeom.Xform.Define(stage,root+f"/ThroughShaft{level}")
            self.ties.append(tie.AddTranslateOp())
            cylinder(stage,str(tie.GetPath())+"/CrossTube",(0,0,0),.009,.257,"Y",m["Blade"])
            for s in (-1,1):
                cylinder(stage,str(tie.GetPath())+f"/Shoulder{s+1}",(0,s*.104,0),.012,.012,"Y",m["Nickel"])
        # Tray dimensions and actual cargo seating height agree with the measured rigid platform.
        shell(stage,tray+"/SteelPan",(0,0,-.003),(.478,.367,.025),.006,m["Casting"])
        shell(stage,tray+"/DeckSkin",(0,0,.009),(.480,.370,.014),.003,m["Blade"])
        for side in (-1,1):
            y=side*.177
            shell(stage,tray+f"/EdgeProtect{side+1}",(0,y,-.004),(.447,.012,.020),.003,m["Shoe"])
            for k in range(7):
                cylinder(stage,tray+f"/Rivet{side+1}_{k}",(-.195+k*.065,y,.0156),.0025,.001,"Z",m["Nickel"])
        for k,x in enumerate((-.177,.177)):
            shell(stage,tray+f"/Datum{k}",(x,.122,.0158),(.072,.013,.0004),.00016,m["Ochre"])

    def update(self,deck_z):
        half=(deck_z-.016-self.lower)*.5
        if not .020 < half < self.span:
            raise ValueError(f"Measured deck outruns optical scissor travel: {deck_z:.6f}")
        width=math.sqrt(self.span*self.span-half*half)
        tilt=math.degrees(math.atan2(half,width))
        x=self.pivot_x
        for y,tier,cross,pos,rot in self.arms:
            pos.Set((x,y+(.009 if cross else -.009),self.lower+(tier+cross)*half))
            rot.Set(tilt if cross else -tilt)
        nodes={"bottomL":(0,0),"bottomR":(1,0),"middleL":(0,1),"middleR":(1,1),
               "topL":(0,2),"topR":(1,2),"crossLow":(.5,.5),"crossHigh":(.5,1.5)}
        for y,joint,op in self.pins:
            dx,dz=nodes[joint]
            op.Set((x+dx*width,y,self.lower+dz*half))
        for y,op in self.slides:
            op.Set((x+width,y,self.lower))
        for y,op in self.top_shoes:
            op.Set((x+width,y,-.016))
        for tier,op in enumerate(self.ties):
            op.Set((x+.5*width,-.0625,self.lower+(tier+.5)*half))
        self.middle_tie.Set((x,-.0625,self.lower+half))
        self.yoke.Set((x+width,-.0625,self.lower))
        a=Gf.Vec3d(.109,-.157,.279)
        travel=Gf.Vec3d(x,-.157,self.lower+half)-a
        length=travel.GetLength()
        self.damper.Set(Gf.Matrix4d().SetRotate(Gf.Rotation(Gf.Vec3d(0,0,1),travel.GetNormalized())).SetTranslateOnly(a))
        exposed=length-.165
        self.piston[0].Set((0,0,.165+exposed*.5))
        self.piston[1].Set((1,1,exposed))


class ForkGuides:
    """Carriage, roller races and telescoping sleeves following the measured prismatic link."""
    def __init__(self,stage,base,fork):
        self.rods=[]
        m=finish_set(stage)
        for i,y in enumerate((-.185,.185)):
            b=base+f"/LiftGuides{i}"
            f=fork+f"/CarriageShoes{i}"
            shell(stage,b+"/Foot",(.300,y,.252),(.111,.068,.029),.006,m["Casting"])
            bar(stage,b+"/Heel",(.212,y,.259),(.291,y,.433),.028,.030,m["Casting"])
            shell(stage,b+"/Spine",(.285,y,.571),(.045,.061,.652),.006,m["Blade"])
            for j,s in enumerate((-1,1)):
                shell(stage,b+f"/Flange{j}",(.312,y+s*.024,.576),(.054,.012,.644),.003,m["Inner"])
                shell(stage,b+f"/Race{j}",(.338,y+s*.024,.565),(.004,.009,.611),.0014,m["Nickel"])
            shell(stage,f+"/Carrier",(.354,y,.141),(.046,.057,.139),.005,m["Casting"])
            for j,z in enumerate((.097,.178)):
                cylinder(stage,f+f"/Bearing{j}",(.337,y,z),.015,.057,"Y",m["Inner"])
                cylinder(stage,f+f"/Axle{j}",(.337,y,z),.008,.061,"Y",m["Nickel"])
            for j,x in enumerate((.265,.320)):
                cylinder(stage,b+f"/Stud{j}",(x,y,.268),.0045,.003,"Z",m["Nickel"])
        shell(stage,base+"/OverheadHeader",(.299,0,.880),(.074,.423,.049),.008,m["Casting"])
        shell(stage,base+"/HeaderTrim",(.335,0,.880),(.004,.312,.018),.0017,m["Ochre"])
        for i,y in enumerate((-.117,.117)):
            b=base+f"/Ram{i}"
            f=fork+f"/Pickup{i}"
            cylinder(stage,b+"/Barrel",(.309,y,.753),.019,.21,"Z",m["Inner"])
            cylinder(stage,b+"/Gland",(.309,y,.651),.021,.020,"Z",m["Bronze"])
            shell(stage,f+"/LowerClevis",(.323,y,.181),(.045,.036,.033),.004,m["Casting"])
            cylinder(stage,f+"/Pin",(.309,y,.184),.008,.043,"Y",m["Nickel"])
            for seg,r,finish in ((0,.013,"Blade"),(1,.009,"Nickel")):
                group=UsdGeom.Xform.Define(stage,b+f"/Stage{seg}")
                pos=group.AddTranslateOp()
                scale=group.AddScaleOp()
                cylinder(stage,str(group.GetPath())+"/Rod",(0,0,0),r,1.,"Z",m[finish])
                self.rods.append((y,seg,pos,scale))

    def update(self,fork_relative_z):
        bottom=.184+fork_relative_z
        gap=.643-bottom
        if not .0 < gap < .51:
            raise ValueError(f"Invalid measured mast extension: {fork_relative_z:.4f}")
        for y,seg,pos,scale in self.rods:
            pos.Set((.309,y,.643-gap*(.25 if seg==0 else .75)))
            scale.Set((1,1,gap*.502))
