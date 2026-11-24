"""Visual design of the removable raised-offset rack on the inert recorded stage."""
from pxr import Gf, Usd, UsdGeom, UsdPhysics

from isaac_bridge.finish import BASE, bar, bind, material, shell
from isaac_bridge.industrial_vehicle import cylinder
from sim.parameters import SPEC


SCOPE = BASE + "/RackCassette"
OLD = ("UprightLFront", "UprightLRear", "UprightRFront", "UprightRRear", "RackDiagonal0", "RackDiagonal2")

# Each cheek is a single solid with a through-opening. Coordinates are longitudinal
# position and height in metres, starting at the lower rear casting shoulder.
OUTLINE = ((-.153,.281), (.132,.281), (.144,.300), (.077,.410),
           (.069,.709), (.148,.812), (.148,.853), (-.149,.853),
           (-.155,.816), (-.080,.704), (-.098,.438), (-.162,.318))
WINDOW = ((-.088,.346), (.076,.346), (.078,.355), (.036,.426),
          (.033,.717), (.087,.793), (.084,.800), (-.083,.800),
          (-.088,.792), (-.044,.705), (-.060,.423), (-.091,.356))


def rail_y(z, side):
    # The seat leans toward the known offset of the box; the feet remain on the deck.
    y0, y1 = (-.146,-.212) if side == "R" else (.059,-.046)
    return y0 + (y1-y0)*(z-.281)/(.853-.281)


def front_x(z):
    fold=((.299,.130),(.411,.072),(.713,.064),(.817,.135))
    for (za,xa),(zb,xb) in zip(fold,fold[1:]):
        if z<=zb:
            return xa+(xb-xa)*(z-za)/(zb-za)
    return fold[-1][1]


def nose_web(stage, path, mat):
    """Brake-formed front diaphragm. The two cutouts have real inward-facing walls."""
    rows=((.316,-.62,.62),(.339,-.60,.60),(.351,-.75,.70),(.386,-.64,.71),
          (.411,-.52,.69),(.466,-.30,.59),(.477,-.23,.49),(.493,-.25,.49),
          (.606,-.58,.26),(.618,-.55,.28),(.633,-.64,.40),(.704,-.68,.63),
          (.713,-.68,.66),(.773,-.70,.71),(.787,-.60,.62),(.810,-.60,.62))
    # Narrow re-entrant radii are represented by brake flats on the upper
    # and lower corners. A solid central island joins the two side rails.
    openings={2,3,4,5,6,9,10,11,12,13}
    vertices=[]
    for z,left,right in rows:
        yr,yl=rail_y(z,"R"),rail_y(z,"L")
        for u in (-1.04,left,right,1.04):
            vertices.append((front_x(z)+.013, (yr+yl)/2 + u*(yl-yr)/2,z))
    faces=[]
    for i in range(len(rows)-1):
        for j in range(3):
            if j==1 and i in openings:
                continue
            a=4*i+j
            faces.append((a,a+1,a+5,a+4))
    count=len(vertices)
    faces_out=list(faces)
    faces_out.extend(tuple(count+v for v in reversed(f)) for f in faces)
    perimeter={}
    for face in faces:
        for a,b in zip(face,face[1:]+face[:1]):
            if (b,a) in perimeter:
                del perimeter[(b,a)]
            else:
                perimeter[(a,b)]=True
    faces_out.extend((b,a,a+count,b+count) for a,b in perimeter)
    points=vertices+[(x-.014,y,z) for x,y,z in vertices]
    mesh=UsdGeom.Mesh.Define(stage,path)
    mesh.CreatePointsAttr(points)
    mesh.CreateFaceVertexCountsAttr([4]*len(faces_out))
    mesh.CreateFaceVertexIndicesAttr([k for f in faces_out for k in f])
    mesh.CreateSubdivisionSchemeAttr("none")
    bind(mesh.GetPrim(),mat)


def cheek(stage, path, side, mat):
    """Closed annulus with a front and a back bevel around the entire aperture."""
    def scaled(loop, sx, sz):
        return [(x*sx, .566 + (z-.566)*sz) for x,z in loop]
    # The intermediate rings retain a real cut edge around the window and a
    # narrow light-catching brake at each lip; no black polygons fake an opening.
    rings = ((-.012, scaled(OUTLINE,.975,.987)), (-.009,OUTLINE),
             (.009,OUTLINE), (.012,scaled(OUTLINE,.975,.987)),
             (.012,scaled(WINDOW,1.04,1.015)), (.009,WINDOW),
             (-.009,WINDOW), (-.012,scaled(WINDOW,1.04,1.015)))
    n = len(OUTLINE)
    points = [(x,rail_y(z,side)+offset,z) for offset,loop in rings for x,z in loop]
    faces = []
    for k in range(len(rings)):
        current, nxt = n*k, n*((k+1)%len(rings))
        for i in range(n):
            j=(i+1)%n
            faces.append([current+i,nxt+i,nxt+j,current+j])
    mesh = UsdGeom.Mesh.Define(stage,path)
    mesh.CreatePointsAttr(points)
    mesh.CreateFaceVertexCountsAttr([len(f) for f in faces])
    mesh.CreateFaceVertexIndicesAttr([index for face in faces for index in face])
    mesh.CreateDoubleSidedAttr(True)
    mesh.CreateSubdivisionSchemeAttr("none")
    bind(mesh.GetPrim(),mat)


def snapshot(stage):
    xf = UsdGeom.XformCache()
    paths = {"base":BASE, "cargo":BASE+"/cargo"}
    paths.update({f"wheel_{tag}":f"/World/Rover/wheel_{tag}" for tag in ("fl","fr","rl","rr")})
    result={}
    for name, path in paths.items():
        mat=xf.GetLocalToWorldTransform(stage.GetPrimAtPath(path))
        q=mat.RemoveScaleShear().ExtractRotationQuat().GetNormalized()
        result[name]=[*mat.ExtractTranslation(),*q.GetImaginary(),q.GetReal()]
    return result


def install(stage):
    base = stage.GetPrimAtPath(BASE)
    cargo = stage.GetPrimAtPath(BASE+"/cargo")
    center = list(cargo.GetAttribute("xformOp:translate").Get())
    if (stage.GetEditTarget().GetLayer() != stage.GetSessionLayer()
            or stage.GetPrimAtPath("/World").GetAttribute("loadwise:mode").Get() != "RECORDED REPLAY"
            or any(abs(a-b)>1e-6 for a,b in zip(center,SPEC["profiles"]["raised_offset"]))
            or any(p.IsA(UsdPhysics.Scene) for p in stage.Traverse())):
        raise ValueError("The cassette finish requires the frozen raised-offset display stage")
    before = snapshot(stage)
    hidden = []
    for name in OLD:
        path=BASE+"/"+name
        prim=stage.GetPrimAtPath(path)
        if not prim:
            raise ValueError("Expected original rack geometry at "+path)
        UsdGeom.Imageable(prim).MakeInvisible()
        hidden.append(path)
    group=UsdGeom.Xform.Define(stage,SCOPE).GetPrim()
    coat=material(stage,"CassetteEnamel",(.093,.126,.132),.37,.39)
    zinc=material(stage,"RolledNickel",(.37,.41,.40),.31,.73)
    black=material(stage,"CassetteGraphite",(.031,.043,.048),.45,.40)
    amber=material(stage,"CassetteOxide",(.60,.249,.045),.41,.25)
    socket=material(stage,"CaptiveSocket",(.044,.047,.045),.47,.70)
    satin=material(stage,"DiaphragmAlloy",(.217,.243,.235),.39,.60)

    def piece(name):
        return SCOPE+"/"+name

    deck=SPEC["base"]["center_m"][2]+SPEC["base"]["dimensions_m"][2]/2
    floor=center[2]-SPEC["payload"]["dimensions_m"][2]/2
    shell(stage,piece("TopPan"),(center[0],center[1],floor-.014),(.389,.256,.028),.007,black)
    nose_web(stage,piece("ShearWeb"),satin)
    # The service plate echoes the original three-stroke mark on the drive base.
    z=.545
    mid=(rail_y(z,"L")+rail_y(z,"R"))/2
    shell(stage,piece("ServicePlate"),(front_x(z)+.016,mid,z),(.006,.134,.071),.005,black)
    for index in range(3):
        y=mid+.031-.018*index
        bar(stage,piece("ServiceMark"+str(index)),(front_x(z)+.020,y-.009,z-.015),
            (front_x(z)+.020,y+.005,z+.015),.006,.006,amber)
    for side in (-1,1):
        cylinder(stage,piece("PlateScrew"+str(side+1)),(front_x(z)+.019,mid+side*.058,z),
                 .0033,.004,"X",zinc)
    # Cross-ties and pilot bosses are seated on the two side castings. The crate
    # itself retains its original dimensions, pose, lid and latch hardware.
    for end, x in (("A",-.121),("B",.120)):
        shell(stage,piece("CrossTie"+end),(x,-.079,.306),(.029,.213,.035),.005,black)
        shell(stage,piece("CrownBeam"+end),(x,center[1],floor-.035),(.040,.242,.032),.005,coat)
    for side,sgn in (("R",-1),("L",1)):
        y=rail_y(.281,side)
        shell(stage,piece("Foot"+side),(-.003,y,deck+.011),(.353,.082,.022),.008,black)
        shell(stage,piece("Shoe"+side),(-.005,y,.291),(.317,.046,.033),.006,coat)
        cheek(stage,piece("Cheek"+side),side,coat)
        # Folded returns on the leading and trailing edges expose the section
        # depth in three-quarter view. Sloped shoulders feed the broad anchors.
        for prefix, edges in (("Leading",[(.128,.299),(.070,.411),(.062,.713),(.133,.817)]),
                              ("Trailing",[(-.151,.312),(-.090,.441),(-.072,.706),(-.142,.819)])):
            for n,((a,z),(b,h)) in enumerate(zip(edges,edges[1:])):
                bar(stage,piece(prefix+side+str(n)),(a,rail_y(z,side)-sgn*.004,z),
                    (b,rail_y(h,side)-sgn*.004,h),.014,.045,black)
        # A short replaceable wear strip on the outer sloping face; the line
        # terminates at the two fasteners rather than spanning the entire mast.
        z0,z1=.464,.651
        bar(stage,piece("Witness"+side),(.054,rail_y(z0,side)+sgn*.0135,z0),
            (.051,rail_y(z1,side)+sgn*.0135,z1),.009,.003,amber)
        for n,(x,z) in enumerate(((-.123,.316),(.110,.313),(-.116,.826),(.114,.824),(.054,z0),(.051,z1))):
            radius=.007 if n<4 else .0026
            yo=rail_y(z,side)+sgn*.014
            cylinder(stage,piece(f"Washer{side}{n}"),(x,yo,z),radius,.005,"Y",zinc)
            cylinder(stage,piece(f"Socket{side}{n}"),(x,yo+sgn*.003,z),radius*.54,.003,"Y",socket)
        for n,x in enumerate((-.149,.141)):
            # These cap screws enter the visible anchor footprint on the top deck.
            for j,oy in enumerate((-.027,.027)):
                cylinder(stage,piece(f"Anchor{side}{n}{j}"),(x,y+oy,deck+.024),.006,.006,"Z",zinc)
                cylinder(stage,piece(f"AnchorSocket{side}{n}{j}"),(x,y+oy,deck+.027),.003,.001,"Z",socket)
        shell(stage,piece("TrayLip"+side),(-.002,center[1]+sgn*.126,floor-.017),
              (.358,.004,.012),.002,zinc)

    # Keep the verifier independent of design constants: read back the composed
    # USD bounds of every member in the rover base frame after authoring the mesh.
    cache=UsdGeom.BBoxCache(Usd.TimeCode.Default(),[UsdGeom.Tokens.default_])
    bounds,schemas={},set()
    for prim in Usd.PrimRange(group):
        schemas.update(prim.GetAppliedSchemas())
        if prim.IsA(UsdGeom.Boundable):
            limits=cache.ComputeRelativeBound(prim,base).ComputeAlignedRange()
            bounds[str(prim.GetPath())]=[list(limits.GetMin()),list(limits.GetMax())]
    after=snapshot(stage)
    if after!=before:
        raise ValueError("The optical layer moved a recorded link")
    return dict(scope=SCOPE,part_bounds_m=bounds,hidden_prims=hidden,poses_before=before,poses_after=after,
                applied_schemas=sorted(schemas),payload_center_m=center,deck_top_m=deck,payload_underside_m=floor,
                hidden_status={path:str(UsdGeom.Imageable(stage.GetPrimAtPath(path)).ComputeVisibility()) for path in hidden})
