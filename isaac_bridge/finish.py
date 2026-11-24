"""Original optical detailing for the inert LoadWise recorded warehouse stage."""
import math

from pxr import Gf, Sdf, Usd, UsdGeom, UsdPhysics, UsdShade


LOOKS = "/World/GuardianFinish"
BASE = "/World/Rover/base"
BAY = "/World/LoadingBay"


def material(stage, name, color, roughness, metal=0.0, emission=None):
    mat = UsdShade.Material.Define(stage, LOOKS + "/" + name)
    shader = UsdShade.Shader.Define(stage, mat.GetPath().AppendChild("Surface"))
    shader.CreateIdAttr("UsdPreviewSurface")
    shader.CreateInput("diffuseColor", Sdf.ValueTypeNames.Color3f).Set(color)
    shader.CreateInput("roughness", Sdf.ValueTypeNames.Float).Set(roughness)
    shader.CreateInput("metallic", Sdf.ValueTypeNames.Float).Set(metal)
    if emission:
        shader.CreateInput("emissiveColor", Sdf.ValueTypeNames.Color3f).Set(emission)
    mat.CreateSurfaceOutput().ConnectToSource(shader.ConnectableAPI(), "surface")
    return mat


def bind(prim, mat):
    UsdShade.MaterialBindingAPI.Apply(prim).Bind(mat)


def block(stage, path, center, size, mat):
    cube = UsdGeom.Cube.Define(stage, path)
    cube.CreateSizeAttr(1)
    cube.AddTranslateOp().Set(Gf.Vec3d(*center))
    cube.AddScaleOp().Set(Gf.Vec3f(*size))
    bind(cube.GetPrim(), mat)
    return cube


def shell(stage, path, center, size, radius, mat):
    """Four octagonal rings form a closed case with bevels on every edge."""
    a, b, h = (v/2 for v in size)
    r = min(radius, a/3, b/3, h/3)
    points, faces = [], []
    for z, inset in ((-h, r), (-h+r, 0), (h-r, 0), (h, r)):
        x, y, c = a-inset, b-inset, r*(1.5 if inset == 0 else .9)
        corners = ((-x+c,-y),(x-c,-y),(x,-y+c),(x,y-c),
                   (x-c,y),(-x+c,y),(-x,y-c),(-x,-y+c))
        points.extend((center[0]+xx,center[1]+yy,center[2]+z) for xx,yy in corners)
    faces.append(list(reversed(range(8))))
    for ring in range(3):
        for i in range(8):
            n = (i+1) % 8
            faces.append([8*ring+i,8*ring+n,8*(ring+1)+n,8*(ring+1)+i])
    faces.append(list(range(24,32)))
    mesh = UsdGeom.Mesh.Define(stage, path)
    mesh.CreatePointsAttr(points)
    mesh.CreateFaceVertexCountsAttr([len(f) for f in faces])
    mesh.CreateFaceVertexIndicesAttr([j for f in faces for j in f])
    mesh.CreateSubdivisionSchemeAttr("none")
    bind(mesh.GetPrim(), mat)


def bar(stage, path, a, b, width, depth, mat):
    delta = Gf.Vec3d(*b) - Gf.Vec3d(*a)
    direction = delta.GetNormalized()
    cube = UsdGeom.Cube.Define(stage, path)
    cube.CreateSizeAttr(1)
    cube.AddTranslateOp().Set((Gf.Vec3d(*a)+Gf.Vec3d(*b))/2)
    cube.AddOrientOp().Set(Gf.Quatf(Gf.Rotation(Gf.Vec3d(0,0,1), direction).GetQuat()))
    cube.AddScaleOp().Set(Gf.Vec3f(width,depth,delta.GetLength()))
    bind(cube.GetPrim(), mat)


def floor(stage):
    """Vertex-interpolated epoxy mottling, sampled at 16 cm in world space."""
    mat = material(stage,"Epoxy",(0.18,0.19,0.18),0.83)
    shader = UsdShade.Shader(stage.GetPrimAtPath(mat.GetPath().AppendChild("Surface")))
    reader = UsdShade.Shader.Define(stage,mat.GetPath().AppendChild("Aggregate"))
    reader.CreateIdAttr("UsdPrimvarReader_float3")
    reader.CreateInput("varname", Sdf.ValueTypeNames.Token).Set("displayColor")
    reader.CreateOutput("result",Sdf.ValueTypeNames.Float3)
    shader.GetInput("diffuseColor").ConnectToSource(reader.ConnectableAPI(),"result")
    nx, ny, pitch = 122, 96, .16
    pts, colors, ids = [], [], []
    for j in range(ny):
        for i in range(nx):
            x,y = -7+i*pitch,-6+j*pitch
            # Local aggregate is subtle; broader polishing bands follow the aisle.
            mottling = (.007*math.sin(.91*x+math.sin(1.32*y)) + .003*math.sin(3.2*x+4.7*y)
                        + .003*math.sin(i*23.17+j*17.69) + .002*math.cos(2.4*y))
            colors.append((.202+mottling,.217+mottling,.210+mottling))
            pts.append((x,y,.000015))
            if i+1 < nx and j+1 < ny:
                n = j*nx + i
                ids.extend((n,n+1,n+nx+1,n+nx))
    geom = UsdGeom.Mesh.Define(stage,BAY + "/EpoxySurface")
    geom.CreatePointsAttr(pts)
    geom.CreateFaceVertexCountsAttr([4]*(len(ids)//4))
    geom.CreateFaceVertexIndicesAttr(ids)
    geom.CreateSubdivisionSchemeAttr("none")
    geom.CreateDisplayColorPrimvar("vertex").Set(colors)
    bind(geom.GetPrim(), mat)


def apply_finish(stage):
    """Apply the look once to the session layer of a recorded, disabled-physics stage."""
    world = stage.GetPrimAtPath("/World")
    mode = world.GetAttribute("loadwise:mode").Get() if world else None
    if mode != "RECORDED REPLAY" or any(p.IsA(UsdPhysics.Scene) for p in stage.Traverse()):
        raise ValueError("Guardian finish requires the inert recorded-replay stage")
    if stage.GetPrimAtPath(LOOKS):
        return
    with Usd.EditContext(stage,stage.GetSessionLayer()):
        UsdGeom.Scope.Define(stage,LOOKS)
        graphite = material(stage,"PowderCoat",(.052,.074,.082),.38,.35)
        silver = material(stage,"MachinedEdge",(.39,.44,.44),.32,.78)
        rubber = material(stage,"Elastomer",(.020,.026,.027),.77)
        amber = material(stage,"CargoAmber",(.67,.275,.042),.47,.06)
        lid = material(stage,"CargoLid",(.84,.389,.058),.41,.08)
        dark = material(stage,"DarkAlloy",(.11,.14,.14),.43,.66)
        paper = material(stage,"Paper",(.64,.60,.49),.78)
        ink = material(stage,"Print",(.075,.083,.080),.69)
        glass = material(stage,"TranslucentPanel",(.46,.60,.62),.31,.11,(.52,.67,.72))
        lamp = material(stage,"OpalLED",(.84,.89,.83),.32,0,(2.0,2.2,1.94))
        floor(stage)

        deck = stage.GetPrimAtPath(BASE + "/deck")
        UsdGeom.Imageable(deck).CreateVisibilityAttr("invisible")
        shell(stage,BASE+"/CastChassis",(0,0,.19),(.64,.4,.14),.014,graphite)
        shell(stage,BASE+"/BellySeal",(0,0,.137),(.625,.402,.014),.004,rubber)
        shell(stage,BASE+"/ServiceCover",(-.065,0,.262),(.39,.333,.008),.004,dark)
        cargo = stage.GetPrimAtPath(BASE+"/cargo")
        if cargo:
            cx,cy,cz = cargo.GetAttribute("xformOp:translate").Get()
            UsdGeom.Imageable(cargo).CreateVisibilityAttr("invisible")
            shell(stage,BASE+"/TransitCase",(cx,cy,cz-.004),(.38,.25,.152),.009,amber)
            shell(stage,BASE+"/CaseGasket",(cx,cy,cz+.053),(.382,.252,.009),.003,rubber)
            shell(stage,BASE+"/CaseLid",(cx,cy,cz+.067),(.384,.254,.026),.007,lid)
            for side in (-1,1):
                y=cy+side*.128
                for idx,x in enumerate((cx-.117,cx+.117)):
                    stem=BASE+f"/Latch{side+1}_{idx}"
                    shell(stage,stem,(x,y,cz+.043),(.033,.007,.039),.002,dark)
                    block(stage,stem+"Pin",(x,y+side*.004,cz+.051),(.022,.004,.007),silver)
                if cz-.08 > .35:
                    bar(stage,BASE+f"/RackDiagonal{side+1}",(-.127,cy+side*.069,.264),
                        (.127,cy+side*.069,cz-.082),.010,.012,dark)
        for side in (-1,1):
            y=side*.203
            # A single debossed three-stroke diamond badge on the side cover.
            block(stage,BASE+f"/BadgePlate{side+1}",(.084,y,.188),(.081,.003,.038),rubber)
            for k in range(3):
                center=.064+.014*k
                bar(stage,BASE+f"/Insignia{side+1}_{k}",(center-.005,y+side*.0025,.177),
                    (center+.008,y+side*.0025,.198),.005,.0025,lid)
        for corner in ("fl","fr","rl","rr"):
            side=1 if corner[1]=="l" else -1
            hub=UsdGeom.Cylinder.Define(stage,f"/World/Rover/wheel_{corner}/AxleCap")
            hub.CreateAxisAttr("Y")
            hub.CreateRadiusAttr(.011)
            hub.CreateHeightAttr(.004)
            hub.AddTranslateOp().Set(Gf.Vec3d(0,side*.027,0))
            bind(hub.GetPrim(),dark)

        for i in range(6):
            x=-3.6+i*2.25
            y=7.435
            block(stage,BAY+f"/WindowFrame{i}",(x,y,3.45),(2.06,.032,.81),dark)
            for j in range(3):
                block(stage,BAY+f"/Glass{i}_{j}",(x+(j-1)*.663,y-.022,3.45),(.63,.017,.68),glass)
            block(stage,BAY+f"/LightBody{i}",(x,6.25,3.15),(1.35,.11,.057),graphite)
            block(stage,BAY+f"/LightLens{i}",(x,6.25,3.115),(1.24,.069,.012),lamp)
            for j in range(2):
                for level,z in enumerate((.19,1.38)):
                    h=.55+((i+j+level)%3)*.12
                    bx=x+(j-.5)*.88
                    stem=BAY+f"/Rack{i}/Parcel{level}_{j}"
                    block(stage,stem+"Tape",(bx,6.39,z+.043+h+.0007),(.048,.735,.0012),paper)
                    # Narrow front packing slip, one bar below two dark print lines.
                    front=6.019
                    mid=z+.043+h*.57
                    block(stage,stem+"Slip",(bx+.19,front,mid),(.122,.002,.077),paper)
                    for k,stripe in enumerate((.074,.049)):
                        block(stage,stem+f"Print{k}",(bx+.177,front-.0016,mid+.012-.019*k),
                              (stripe,.001,.004),ink)
