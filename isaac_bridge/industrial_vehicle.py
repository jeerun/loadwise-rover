"""Display-only sensor, wheel and service details for the original inert recorded AMR."""
import math

from pxr import Gf, UsdGeom

from isaac_bridge.finish import BASE, bar, bind, block, material, shell


def cylinder(stage, path, position, radius, length, axis, finish):
    # Local tessellation keeps the optical circles round at product-shot distance.
    def xyz(x,y,z):
        return {"X":(z,x,y),"Y":(y,z,x),"Z":(x,y,z)}[axis]
    points,normals,faces=[],[],[]
    count=48 if radius>.007 else 24
    bevel=min(radius*.07,length*.22)
    for height,r,angle in ((-length/2,radius-bevel,-math.pi/2),(-length/2+bevel,radius,0.),
                           (length/2-bevel,radius,0.),(length/2,radius-bevel,math.pi/2)):
        for k in range(count):
            a=2*math.pi*k/count
            displacement=xyz(r*math.cos(a),r*math.sin(a),height)
            points.append(tuple(v+t for v,t in zip(displacement,position)))
            normals.append(xyz(math.cos(a)*math.cos(angle),math.sin(a)*math.cos(angle),math.sin(angle)))
    faces.append(list(reversed(range(count))))
    for j in range(3):
        for k in range(count):
            n=(k+1)%count
            faces.append([j*count+k,j*count+n,(j+1)*count+n,(j+1)*count+k])
    faces.append(list(range(3*count,4*count)))
    part=UsdGeom.Mesh.Define(stage,path)
    part.CreatePointsAttr(points);part.CreateFaceVertexCountsAttr([len(f) for f in faces])
    part.CreateFaceVertexIndicesAttr([i for f in faces for i in f]);part.CreateSubdivisionSchemeAttr("none")
    part.CreateNormalsAttr(normals);part.SetNormalsInterpolation("vertex");bind(part.GetPrim(),finish)
    return part


def molded_guard(stage,path,side,mat):
    # A stamped, open-bottom crown over the carrying knuckle. The tire rolls below it.
    points,indices=[],[]
    for i in range(19):
        a=math.radians(32+i*116/18)
        for r,y in ((.090,-.024),(.093,-.024),(.093,.025),(.090,.025)):
            points.append((r*math.cos(a),side*y,r*math.sin(a)))
        if i:
            for j in range(4):
                q=[(i-1)*4+j,(i-1)*4+(j+1)%4,i*4+(j+1)%4,i*4+j]
                indices.extend(q)
    obj=UsdGeom.Mesh.Define(stage,path)
    obj.CreatePointsAttr(points);obj.CreateFaceVertexCountsAttr([4]*(len(indices)//4))
    obj.CreateFaceVertexIndicesAttr(indices);obj.CreateDoubleSidedAttr(True)
    obj.CreateSubdivisionSchemeAttr("none");bind(obj.GetPrim(),mat)


def tire(stage, stem, sidewall, cleat):
    """Crowned, siped tire on the recorded spin link, bounded by the real 80 mm tire radius."""
    UsdGeom.Imageable(stage.GetPrimAtPath(stem+"/RenderTread")).MakeInvisible()
    # The carcass closes the bottom of each narrow circumferential groove.
    cylinder(stage,stem+"/Carcass",(0,0,0),.0778,.043,"Y",sidewall)
    points,faces=[],[]
    count=38
    for k in range(count):
        theta=2*math.pi*k/count
        for hand in (-1,1):
            start=len(points)
            layers=((.00055,.0800,.000),(.0075,.0800,.023),(.016,.0798,.058),(.021,.0786,.080))
            for y,r,shift in layers:
                for angle,radius in ((-.056,r-.0025),(-.052,r),(.052,r),(.056,r-.0025)):
                    a=theta+shift+angle
                    points.append((radius*math.cos(a),hand*y,radius*math.sin(a)))
            for j in range(len(layers)-1):
                for n in range(3):
                    a=start+4*j+n
                    faces.append([a,a+1,a+5,a+4])
            faces.extend(([start,start+1,start+2,start+3],[start+12,start+13,start+14,start+15]))
    mesh=UsdGeom.Mesh.Define(stage,stem+"/ChevronBlocks")
    mesh.CreatePointsAttr(points);mesh.CreateFaceVertexCountsAttr([4]*len(faces))
    mesh.CreateFaceVertexIndicesAttr([idx for f in faces for idx in f]);mesh.CreateSubdivisionSchemeAttr("none")
    mesh.CreateDoubleSidedAttr(True);bind(mesh.GetPrim(),cleat)
    for sign in (-1,1):
        for edge,r in enumerate((.0495,.064)):
            pts,indices=[],[]
            for i in range(72):
                a=2*math.pi*i/72
                for j in range(5):
                    b=2*math.pi*j/5
                    ring=r+.0011*math.cos(b)
                    pts.append((ring*math.cos(a),sign*(.0215+.0011*math.sin(b)),ring*math.sin(a)))
                    indices.extend((i*5+j,((i+1)%72)*5+j,((i+1)%72)*5+(j+1)%5,i*5+(j+1)%5))
            ring=UsdGeom.Mesh.Define(stage,stem+f"/RimLine{sign+1}_{edge}")
            ring.CreatePointsAttr(pts);ring.CreateFaceVertexCountsAttr([4]*(len(indices)//4))
            ring.CreateFaceVertexIndicesAttr(indices);ring.CreateSubdivisionSchemeAttr("none");ring.CreateDoubleSidedAttr(True)
            bind(ring.GetPrim(),cleat)


def command_panel(stage, mats):
    dark, silver, rubber, glass, cyan, red, yellow, gold = mats
    group=BASE+"/Service"
    UsdGeom.Xform.Define(stage, group)
    for name in ("Scanner", "ScannerWindow"):
        UsdGeom.Imageable(stage.GetPrimAtPath(BASE+"/"+name)).MakeInvisible()
    # Protective recess, machined bezel and separate circular optical elements.
    shell(stage,group+"/FrontSeal",(.322,0,.195),(.012,.313,.089),.005,rubber)
    shell(stage,group+"/FrontFrame",(.327,0,.195),(.015,.306,.080),.005,dark)
    shell(stage,group+"/Window",(.335,0,.195),(.002,.267,.049),.001,glass)
    shell(stage,group+"/BumperSpine",(.321,0,.143),(.033,.351,.033),.006,dark)
    shell(stage,group+"/BumperLip",(.331,0,.135),(.014,.332,.014),.004,rubber)
    for i,y in enumerate((-.153,-.094,.094,.153)):
        cylinder(stage,group+f"/BumperPin{i}",(.339,y,.146),.0036,.003,"X",silver)
    for i,y in enumerate((-.083,.020,.075)):
        stem=group+f"/Optic{i}"
        for suffix,x,rad,depth,mat in (("Seat",.336,.020,.003,silver),("Ring",.338,.017,.004,dark),
                                       ("Lens",.3405,.012,.002,glass),("Inner",.3417,.0063,.0012,cyan)):
            cylinder(stage,stem+suffix,(x,y,.196),rad,depth,"X",mat)
        cylinder(stage,stem+"Reflection",(.3424,y+.003,.200),.0016,.0007,"X",silver)
    for i,y in enumerate((-.140,.140)):
        for j,z in enumerate((.165,.225)):
            cylinder(stage,group+f"/FaceScrew{i}{j}",(.336,y,z),.004,.002,"X",silver)
            block(stage,group+f"/FaceSlot{i}{j}",(.3372,y,z),(.0006,.0045,.001),rubber)
    # Sealed top-mounted scanner and a guarded mushroom actuator, clear of the payload.
    for name,z,r,h,mat in (("Plinth",.266,.046,.015,dark),("Collar",.277,.039,.010,silver),
                            ("OpticsBand",.295,.039,.029,glass),("Lip",.311,.042,.005,rubber),
                            ("Cap",.317,.041,.010,dark),("Index",.323,.024,.002,silver)):
        cylinder(stage,group+"/Scanner"+name,(.237,.099,z),r,h,"Z",mat)
    for i in range(8):
        a=2*math.pi*i/8
        cylinder(stage,group+f"/ScanBolt{i}",(.237+.034*math.cos(a),.099+.034*math.sin(a),.323),.0019,.002,"Z",rubber)
    for name,z,r,h,mat in (("Guard",.265,.033,.005,yellow),("Mount",.271,.021,.009,dark),
                            ("Stem",.280,.016,.012,red),("Mushroom",.291,.026,.015,red),("Top",.299,.021,.004,red)):
        cylinder(stage,group+"/EStop"+name,(.239,-.110,z),r,h,"Z",mat)
    # Front corner bumpers stay within the existing tire sweep. Status windows
    # are optical housings; a gallery photograph does not encode runtime state in them.
    for j,sign in enumerate((-1,1)):
        shell(stage,group+f"/Corner{j}",(.272,sign*.190,.138),(.098,.039,.029),.007,rubber)
        shell(stage,group+f"/LampBody{j}",(.319,sign*.159,.245),(.012,.061,.021),.003,dark)
        shell(stage,group+f"/LampDiffuser{j}",(.326,sign*.159,.245),(.0018,.053,.010),.001,cyan)
        for k in range(4):
            block(stage,group+f"/LampDivider{j}{k}",(.327,sign*.159+(k-1.5)*.011,.245),(.001,.002,.012),dark)
        shell(stage,group+f"/RubStrip{j}",(-.080,sign*.202,.147),(.350,.009,.018),.004,rubber)
        for k in range(8):
            x=-.242+k*.020
            block(stage,group+f"/CoolSlot{j}{k}",(x,sign*.204,.181),(.009,.003,.020),rubber)
        for k,x in enumerate((-.268,-.184,.046,.197,.274)):
            cylinder(stage,group+f"/SeamBolt{j}{k}",(x,sign*.202,.232),.004,.004,"Y",silver)
    for j,y in enumerate((-.164,.164)):
        for k,x in enumerate((-.26,-.10,.10,.27)):
            cylinder(stage,group+f"/DeckScrew{j}{k}",(x,y,.2605),.0042,.003,"Z",silver)
            block(stage,group+f"/Slot{j}{k}",(x,y,.2622),(.004,.001,.0005),rubber)


def apply_vehicle(stage, profile):
    if stage.GetPrimAtPath("/World").GetAttribute("loadwise:mode").Get()!="RECORDED REPLAY":
        raise ValueError("Vehicle photography requires an inert replay")
    dark=material(stage,"WorkshopGraphite",(.034,.045,.051),.32,.45)
    silver=material(stage,"Pewter",(.35,.40,.43),.24,.77)
    rubber=material(stage,"MoldedEPDM",(.010,.013,.015),.79)
    glass=material(stage,"SmokedLens",(.014,.036,.043),.105,.28)
    cyan=material(stage,"OpticalBlue",(.071,.26,.30),.21,.31,(.06,.18,.20))
    red=material(stage,"StopRed",(.53,.027,.018),.38)
    yellow=material(stage,"GuardPaint",(.83,.51,.05),.5)
    gold=material(stage,"CastAmber",(.49,.245,.040),.46,.16)
    tire_face=material(stage,"IndustrialTread",(.027,.030,.030),.76)
    tire_side=material(stage,"TireCarcass",(.014,.018,.018),.58)
    command_panel(stage,(dark,silver,rubber,glass,cyan,red,yellow,gold))
    coat=material(stage,"CeramicGraphite",(.105,.133,.138),.37,.22)
    bind(stage.GetPrimAtPath(BASE+"/CastChassis"),coat)
    if profile=="low_centered":
        for name in ("RackLip0","RackLip1","CargoRib0","CargoRib1","CargoRib2","CargoRib3"):
            UsdGeom.Imageable(stage.GetPrimAtPath(BASE+"/"+name)).MakeInvisible()
    cargo=stage.GetPrimAtPath(BASE+"/cargo").GetAttribute("xformOp:translate").Get()
    cx,cy,cz=cargo
    for j,sign in enumerate((-1,1)):
        y=cy+sign*.1268
        for k,x in enumerate((-.169,-.145,-.050,-.034,.034,.050,.145,.169)):
            shell(stage,BASE+f"/CaseFlute{j}{k}",(cx+x,y,cz-.013),(.007,.004,.073),.0012,gold)
        for k,x in enumerate((-.157,.157)):
            shell(stage,BASE+f"/FootBracket{j}{k}",(cx+x,cy+sign*.118,cz-.077),(.047,.025,.012),.003,rubber)
        for k,x in enumerate((-.152,.152)):
            cylinder(stage,BASE+f"/LidScrew{j}{k}",(cx+x,cy+sign*.104,cz+.081),.0025,.002,"Z",silver)
    for tag in ("fl","fr","rl","rr"):
        side = 1 if tag[1]=="l" else -1
        front = 1 if tag[0]=="f" else -1
        stem = "/World/Rover/wheel_"+tag
        tire(stage,stem,tire_side,tire_face)
        knuckle = "/World/Rover/knuckle_"+tag
        # All tire and rim details rotate with the measured wheel. The hub carrier
        # belongs to the measured steering knuckle and the cast bracket to the base.
        shell(stage,knuckle+"/Yoke",(-front*.008,-side*.020,.019),(.041,.025,.042),.006,dark)
        molded_guard(stage,knuckle+"/TireGuard",side,coat)
        bar(stage,BASE+"/Strut"+tag,(front*.270,side*.166,.144),(front*.333,side*.209,.095),.027,.028,dark)
        cylinder(stage,stem+"/RimLip",(0,side*.025,0),.038,.002,"Y",silver)
        cylinder(stage,stem+"/HubInsert",(0,side*.027,0),.031,.002,"Y",dark)
        cylinder(stage,stem+"/AxleNut",(0,side*.029,0),.0085,.005,"Y",silver)
        cylinder(stage,stem+"/MotorShell",(0,-side*.026,0),.039,.006,"Y",dark)
        cylinder(stage,stem+"/MotorSeal",(0,-side*.0295,0),.034,.003,"Y",rubber)
        cylinder(stage,stem+"/MotorAxle",(0,-side*.033,0),.019,.006,"Y",silver)
        for k in range(6):
            a=2*math.pi*k/6
            x,z=.022*math.cos(a),.022*math.sin(a)
            cylinder(stage,stem+f"/Retainer{k}",(x,side*.028,z),.0034,.004,"Y",silver)
