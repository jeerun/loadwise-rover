"""Original optical dressing for the 2 g rotary-arm Scout's metrology workcell."""
import math

from pxr import Gf, Sdf, UsdGeom, UsdLux, UsdShade, Vt
from isaac_bridge.finish import bind, block, material, shell


ROOT = "/World/InspectionBench"
PLATE_X, PLATE_Y = -.045, .030
PITCH = .032
NX, NY = 16, 17


def bored_plate(stage, alloy):
    """One closed 16 mm tooling plate. Countersinks and bores have real depth."""
    points, faces = [], []

    def face(vertices):
        start = len(points)
        points.extend(vertices)
        faces.append(list(range(start, len(points))))

    def join(a, b):
        for i in range(len(a)):
            j = (i + 1) % len(a)
            face([a[i], a[j], b[j], b[i]])

    hole_count = 0
    for row in range(NX):
        x = PLATE_X + (row - (NX - 1)/2) * PITCH
        for col in range(NY):
            y = PLATE_Y + (col - (NY - 1)/2) * PITCH
            a = PITCH / 2
            rectangle = [(x-a,y-a,0),(x+a,y-a,0),(x+a,y+a,0),(x-a,y+a,0)]
            # A smooth central landing gives both wheels the actual z=0 plane.
            if -.097 < x < .130 and -.135 < y < .245:
                face(rectangle)
                face([(i,j,-.016) for i,j,_ in reversed(rectangle)])
                continue
            hole_count += 1
            outer, edge, bore, back, under = [], [], [], [], []
            for k in range(32):
                angle = math.pi/4 + math.tau*k/32
                c, s = math.cos(angle), math.sin(angle)
                r = a/max(abs(c), abs(s))
                outer.append((x+r*c, y+r*s, 0))
                edge.append((x+.00265*c, y+.00265*s, 0))
                bore.append((x+.00202*c, y+.00202*s, -.00068))
                back.append((x+.00202*c, y+.00202*s, -.016))
                under.append((x+r*c, y+r*s, -.016))
            join(outer,edge)
            join(edge,bore)
            join(bore,back)
            join(back,under)
    x0, x1 = PLATE_X-NX*PITCH/2, PLATE_X+NX*PITCH/2
    y0, y1 = PLATE_Y-NY*PITCH/2, PLATE_Y+NY*PITCH/2
    outline = [(x0,y0),(x1,y0),(x1,y1),(x0,y1)]
    join([(x,y,-.016) for x,y in outline], [(x,y,0.) for x,y in outline])
    mesh = UsdGeom.Mesh.Define(stage,ROOT+"/JigPlate")
    mesh.CreatePointsAttr(points)
    mesh.CreateFaceVertexCountsAttr([len(row) for row in faces])
    mesh.CreateFaceVertexIndicesAttr([i for row in faces for i in row])
    mesh.CreateSubdivisionSchemeAttr("none")
    UsdGeom.PrimvarsAPI(mesh).CreatePrimvar("st", Sdf.ValueTypeNames.TexCoord2fArray, "vertex").Set(
        Vt.Vec2fArray([(x/.085,y/.085) for x,y,_ in points]))
    bind(mesh.GetPrim(),alloy)
    return hole_count


def dress(stage, textures):
    import numpy as np
    from PIL import Image,ImageDraw,ImageFont
    from isaac_bridge.factory_studio_finishes import texture_input
    old = stage.GetPrimAtPath("/World/ServiceCell")
    UsdGeom.Imageable(old).MakeInvisible()
    UsdGeom.Xformable(stage.GetPrimAtPath("/World/Floor")).AddTranslateOp().Set((0,0,-.205))
    UsdGeom.Xform.Define(stage,ROOT)
    alloy = material(stage,"BenchFacedAluminium",(.33,.35,.34),.38,.68)
    suede = material(stage,"FaceMilledPlate",(.33,.35,.34),.38,.70)
    field=np.indices((512,512))
    x,y=field[1],field[0]
    # Fine, directional tooling marks stay on the planar faces of the fixture.
    seed=np.random.default_rng(9315)
    grain=np.broadcast_to(seed.normal(0,.026,(512,1)),(512,512))
    grooves=.026*np.sin(2*np.pi*(y*83/512 + .24*np.cos(2*np.pi*x/512)))
    texture_path=textures/"machined-rough.png"
    Image.fromarray((np.clip(.38+grain+grooves,.23,.62)*255).astype("uint8")).save(texture_path)
    shader=UsdShade.Shader.Get(stage,suede.GetPath().AppendChild("Surface"))
    texture_input(stage,suede,shader,"roughness",texture_path)
    bright = material(stage,"TurnedStainless",(.66,.67,.62),.24,.85)
    steel = material(stage,"GroundToolSteel",(.19,.215,.218),.29,.78)
    black = material(stage,"CarbonatedSteel",(.034,.047,.052),.46,.48)
    rubber = material(stage,"LevellingRubber",(.021,.025,.025),.76,.04)
    sage = material(stage,"EquipmentEnamel",(.107,.207,.192),.48,.17)
    polymer = material(stage,"StoragePolymer",(.061,.119,.137),.49,.04)
    label = material(stage,"BenchLabel",(.55,.56,.49),.76,.02)

    def part(name,center,size,mat,radius=.0012):
        shell(stage,ROOT+"/"+name,center,size,radius,mat)

    def round_part(name,x,y,z,r,h,mat,axis="Z"):
        pin=UsdGeom.Cylinder.Define(stage,ROOT+"/"+name)
        pin.CreateRadiusAttr(r);pin.CreateHeightAttr(h);pin.CreateAxisAttr(axis)
        pin.AddTranslateOp().Set(Gf.Vec3d(x,y,z));bind(pin.GetPrim(),mat)

    def tag(name,center,width,height,words):
        image=Image.new("RGB",(256,64),(179,183,161))
        canvas=ImageDraw.Draw(image)
        try:
            font=ImageFont.load_default(size=29)
        except TypeError:
            font=ImageFont.load_default()
        canvas.text((10,8),words,fill=(34,45,42),font=font)
        canvas.line((12,54,240,54),fill=(82,88,73),width=2)
        path=textures/(name+".png");image.save(path)
        mat=material(stage,"Stamp"+name,(.38,.39,.32),.72)
        texture_input(stage,mat,UsdShade.Shader.Get(stage,mat.GetPath().AppendChild("Surface")),"diffuseColor",path,True)
        x,y,z=center
        mesh=UsdGeom.Mesh.Define(stage,ROOT+"/"+name)
        mesh.CreatePointsAttr([(x,y-width/2,z-height/2),(x,y+width/2,z-height/2),
                               (x,y+width/2,z+height/2),(x,y-width/2,z+height/2)])
        mesh.CreateFaceVertexCountsAttr([4]);mesh.CreateFaceVertexIndicesAttr([0,1,2,3])
        mesh.CreateSubdivisionSchemeAttr("none")
        UsdGeom.PrimvarsAPI(mesh).CreatePrimvar("st",Sdf.ValueTypeNames.TexCoord2fArray,"vertex").Set(
            [(0,0),(1,0),(1,1),(0,1)])
        bind(mesh.GetPrim(),mat)

    def extrusion(name,center,size,axis):
        part(name,center,size,alloy)
        x,y,z=center;dx,dy,dz=size
        if axis=="Y":
            for off in (-.006,.006):
                part(name+"Slit"+str(int(10+off*1000)),(x+dx/2+.0001,y,z+off),(.0003,dy-.003,.0021),black)
            part(name+"Crown",(x,y,z+dz/2+.0001),(.003,dy-.003,.0003),black)
        else:
            for side in (-1,1):
                part(name+"Channel"+str(side+1),(x+side*(dx/2+.0001),y,z),(.0003,.0032,dz-.003),black)
            part(name+"Web",(x,y-dy/2-.0001,z),(.003, .0003,dz-.003),black)

    hole_count=bored_plate(stage,suede)
    part("Subplate",(PLATE_X,PLATE_Y,-.023),(.505,.54,.012),black,.003)
    for i,x in enumerate((-.265,.173)):
        extrusion(f"LowerRail{i}",(x,.035,-.045),(.027,.499,.031),"Y")
        for j,y in enumerate((-.203,.267)):
            name=f"Mount{i}{j}"
            extrusion(name+"Column",(x,y,-.103),(.030,.030,.113),"Z")
            round_part(name+"Stem",x,y,-.17,.0048,.028,bright)
            round_part(name+"Collar",x,y,-.176,.012,.005,black)
            round_part(name+"Foot",x,y,-.194,.023,.021,rubber)
    # Independently fixed fixture base at the recorded stand (x=.061,y=.220).
    part("FixtureShoe",(.061,.220,.0028),(.046,.043,.0056),black)
    for i,x in enumerate((.044,.078)):
        for j,y in enumerate((.204,.236)):
            round_part(f"MountWasher{i}{j}",x,y,.0062,.0029,.0007,bright)
            round_part(f"MountHead{i}{j}",x,y,.0070,.00205,.0012,steel)
            round_part(f"MountSocket{i}{j}",x,y,.0076,.0009,.00015,black)
    # Inlaid metric index from 0..100 mm, safely outside the wheel envelope.
    part("IndexStrip",(.143,+.048,.00035),(.008,.112,.0007),bright)
    for i in range(51):
        length=.0053 if i%5==0 else .0023
        part("Tick"+str(i),(.139+length/2,-.002+i*.002,.00076),(length,.00026,.00012),black)
    # Open, low parts bins on a small second bench behind the subject.
    for i,x in enumerate((-.40,-.53)):
        for j,y in enumerate((-.13,.28)):
            extrusion(f"Stand{i}{j}",(x,y,-.090),(.018,.018,.19),"Z")
            round_part(f"StandFoot{i}{j}",x,y,-.197,.018,.016,rubber)
    part("StagingSurface",(-.465,.081,.015),(.205,.50,.019),steel,.002)
    extrusion("BenchRail",(-.354,.081,-.004),(.022,.50,.023),"Y")
    for i,y in enumerate((-.084,.020,.124,.228)):
        x=-.432;name="Bin"+str(i)
        part(name+"Floor",(x,y,.032),(.105,.092,.007),polymer,.002)
        part(name+"Back",(x-.050,y,.059),(.005,.092,.060),polymer,.002)
        for side in (-1,1):
            part(name+"Side"+str(side+1),(x,y+side*.043,.054),(.105,.005,.048),polymer,.002)
        part(name+"Lip",(x+.050,y,.045),(.005,.087,.026),polymer,.002)
        part(name+"Pocket",(x+.053,y,.045),(.0007,.050,.012),black)
        part(name+"Tag",(x+.0535,y,.045),(.0004,.044,.008),label)
        tag(name+"Print",(x+.0538,y,.045),.043,.0078,("04  COLLET","07  BUSH","08  PIN","12  FERRULE")[i])
        for n in range(5+i):
            yy=y-.027+(n%4)*.016
            xx=x-.025+(n//4)*.034
            round_part(name+"Ferrule"+str(n),xx,yy,.043,.004,.019,bright)
            round_part(name+"Bore"+str(n),xx,yy,.0525,.0021,.0002,black)
    # Back station: switch cabinet, tactile handle and brushed inspection head.
    for i,y in enumerate((-.30,.46)):
        extrusion("GuardUpright"+str(i),(-.675,y,.037),(.036,.036,.46),"Z")
    part("StationBack",(-.695,.080,.088),(.025,.89,.51),sage,.005)
    # The next bay continues the wall through the right edge of this lens.
    part("StationSecondBay",(-.707,.941,.086),(.044,.831,.50),sage,.005)
    part("BoxReturn",(-.682,.529,.070),(.013,.028,.46),alloy)
    part("NextAccessPanel",(-.682,.873,.113),(.007,.584,.348),black,.004)
    part("NextHatch",(-.678,.873,.113),(.006,.571,.335),steel,.004)
    for k in range(3):
        part("GripRidge"+str(k),(-.673,.665,.066+k*.010),(.009,.068,.005),black)
    part("RearWorkSurface",(-.472,.529,.014),(.201,.401,.024),black,.003)
    extrusion("RearWorkRail",(-.363,.529,-.001),(.017,.40,.022),"Y")
    for j in range(2):
        extrusion("RearWorkFoot"+str(j),(-.461,.384+j*.291,-.090),(.030,.030,.194),"Z")
    mounting=UsdGeom.Xform.Define(stage,ROOT+"/Comparator")
    mounting.AddTranslateOp().Set((0,.172,-.008))
    part("Comparator/Base",(-.447,.434,.046),(.100,.106,.024),steel,.003)
    round_part("Comparator/Column",-.470,.455,.110,.009,.114,bright)
    part("Comparator/Mount",(-.441,.449,.149),(.075,.028,.023),black,.002)
    round_part("Comparator/Bezel",-.414,.440,.146,.022,.013,steel,axis="X")
    round_part("Comparator/Face",-.4069,.440,.146,.0195,.0011,label,axis="X")
    for k in range(13):
        angle=math.tau*k/16
        part("Comparator/Tick"+str(k),(-.4061,.440+.015*math.cos(angle),.146+.015*math.sin(angle)),
             (.0004,.0012,.0012),black,.0001)
    from isaac_bridge.finish import bar
    bar(stage,ROOT+"/Comparator/Needle",(-.4059,.440,.146),(-.4059,.449,.155),.0006,.0010,black)
    round_part("Comparator/ProbeRod",-.410,.438,.097,.0016,.040,bright)
    part("EnclosureSeam",(-.680,.080,.082),(.0015,.007,.47),rubber)
    for i,y in enumerate((-.22,-.00,.20,.40)):
        for j in range(5):
            part(f"Louvre{i}{j}",(-.680,y+.009*j,.141),(.005,.0032,.068),steel)
    rim=UsdLux.RectLight.Get(stage,"/World/Task1")
    rim.CreateWidthAttr(.37);rim.CreateHeightAttr(.115);rim.CreateIntensityAttr(6800.)
    from pxr import Usd
    bounds=UsdGeom.BBoxCache(Usd.TimeCode.Default(),[UsdGeom.Tokens.default_])
    def world_box(path):
        return bounds.ComputeWorldBound(stage.GetPrimAtPath(ROOT+path)).ComputeAlignedRange()
    mount_box=world_box("/Comparator/Base")
    deck_box=world_box("/RearWorkSurface")
    seat_gap=mount_box.GetMin()[2]-deck_box.GetMax()[2]
    if (abs(seat_gap)>1.e-6 or any(mount_box.GetMin()[i]<deck_box.GetMin()[i]
                                or mount_box.GetMax()[i]>deck_box.GetMax()[i] for i in (0,1))):
        raise ValueError("The optical comparator must rest directly inside its work surface")
    return dict(name="Precision sample inspection bench",origin="Original procedural optical dressing",
                plate_top_m=0.0,plate_thickness_m=.016,bore_pitch_m=PITCH,
                bored_position_count=hole_count,rule_tick_pitch_m=.002,
                metric_rule_span_m=.100,staging_bins=4,source_fixture_base_center_xy_m=[.061,.220],
                comparator_base_z_m=mount_box.GetMin()[2],comparator_bench_top_z_m=deck_box.GetMax()[2],
                comparator_support_gap_m=seat_gap)
