"""Original, instanced warehouse architecture for recorded visualization. All dimensions are metres."""
import random
from collections import defaultdict

from pxr import Gf, Sdf, UsdGeom, UsdShade, Vt


ROOT = "/World/IndustrialHall"
FINISHES = {
    # Linear reflectance, metallic fraction and roughness.
    "RackSteel": ((.052,.104,.130),.64,.38), "BeamOrange": ((.73,.135,.018),.38,.35),
    "BeamLip": ((.43,.070,.011),.34,.41), "Zinc": ((.36,.40,.40),.8,.36),
    "DarkIron": ((.065,.077,.079),.63,.52), "Structure": ((.34,.38,.37),.54,.51),
    "Purlin": ((.22,.27,.28),.65,.43), "Panel": ((.46,.49,.47),.25,.61),
    "PanelEdge": ((.33,.36,.35),.4,.55), "Concrete": ((.26,.28,.27),.02,.83),
    "Shutter": ((.39,.43,.43),.55,.51), "Rubber": ((.025,.029,.031),.01,.84),
    "Hazard": ((.80,.54,.035),.18,.44), "SignalGreen": ((.050,.40,.19),.1,.26),
    "WoodA": ((.39,.247,.125),.0,.79), "WoodB": ((.48,.32,.18),.0,.75),
    "WoodC": ((.31,.18,.085),.0,.83), "KraftA": ((.48,.30,.16),.0,.84),
    "KraftB": ((.56,.394,.225),.0,.76), "KraftC": ((.39,.259,.15),.0,.86),
    "Tape": ((.57,.39,.205),.02,.48), "Label": ((.70,.70,.63),.0,.72),
    "Tote": ((.085,.16,.194),.09,.45), "ToteRim": ((.135,.23,.268),.16,.35),
    "LightFace": ((.79,.81,.76),.05,.26),
}


def apply_environment(stage):
    if stage.GetPrimAtPath(ROOT):
        return
    UsdGeom.Xform.Define(stage, ROOT)
    batches = defaultdict(list)
    materials = {}
    for name,(rgb,metal,roughness) in FINISHES.items():
        material = UsdShade.Material.Define(stage, ROOT+"/Looks/"+name)
        shader = UsdShade.Shader.Define(stage,material.GetPath().AppendChild("Surface"))
        shader.CreateIdAttr("UsdPreviewSurface")
        shader.CreateInput("diffuseColor",Sdf.ValueTypeNames.Color3f).Set(Gf.Vec3f(*rgb))
        shader.CreateInput("metallic",Sdf.ValueTypeNames.Float).Set(metal)
        shader.CreateInput("roughness",Sdf.ValueTypeNames.Float).Set(roughness)
        if name == "LightFace":
            shader.CreateInput("emissiveColor",Sdf.ValueTypeNames.Color3f).Set(Gf.Vec3f(.9,1.,.96))
        material.CreateSurfaceOutput().ConnectToSource(shader.ConnectableAPI(),"surface")
        materials[name] = material

    identity = Gf.Quath(1.0)

    def box(group, finish, x,y,z, sx,sy,sz, orient=identity):
        batches[group].append((finish,(x,y,z),(sx,sy,sz),orient))

    def strut(group, finish, a,b, width,height):
        delta = Gf.Vec3d(*b)-Gf.Vec3d(*a)
        rotation = Gf.Rotation(Gf.Vec3d(1,0,0), delta.GetNormalized()).GetQuat()
        orient = Gf.Quath(rotation.GetReal(), Gf.Vec3h(*rotation.GetImaginary()))
        center = (Gf.Vec3d(*a)+Gf.Vec3d(*b))*.5
        box(group,finish,*center,delta.GetLength(),width,height,orient)

    def stored_load(group,x,y,z,front,rng):
        woods=("WoodA","WoodB","WoodC")
        for dy in (-.29,0.,.29):
            box(group,rng.choice(woods),x,y+dy,z+.022,1.04,.092,.044)
            for dx in (-.40,0.,.40):
                box(group,rng.choice(woods),x+dx,y+dy,z+.077,.14,.095,.068)
        for strip in range(6):
            box(group,rng.choice(woods),x-.442+strip*.177,y,z+.129,.135,.78,.036)
        base = z+.147
        if rng.random() < .23:
            for level in range(rng.randint(1,3)):
                height=.27
                box(group,"Tote",x,y,base+height*.5,.90,.66,height)
                box(group,"ToteRim",x,y,base+height-.014,.92,.68,.028)
                for dx in (-.36,.36):
                    box(group,"ToteRim",x+dx,y+front*.333,base+.13,.012,.011,.22)
                box(group,"Label",x+.19,y+front*.337,base+.16,.17,.007,.075)
                base+=height
            return
        for dx in (-.242,.242):
            high = rng.choice((.25,.30,.38,.46))
            copies = rng.choice((1,2,2,3))
            width = rng.uniform(.425,.46)
            depth = rng.uniform(.62,.72)
            for level in range(copies):
                bottom = base+high*level
                cx=x+dx+rng.uniform(-.009,.009)
                box(group,rng.choice(("KraftA","KraftB","KraftC")),cx,y,bottom+high*.5,width,depth,high)
                box(group,"Tape",cx,y,bottom+high+.00075,.041,depth,.0015)
                box(group,"Tape",cx,y+front*(depth/2+.001),bottom+high-.045,.041,.002,.09)
                if rng.random() < .43:
                    box(group,"Label",cx+.098,y+front*(depth/2+.002),bottom+.105,.103,.003,.066)

    # All rack components stay outside the playback lane including the turning apron.
    for group,y,front,seed in (("NorthRow",6.75,-1,73),("SouthRow",-3.54,1,29)):
        rng=random.Random(seed)
        bays=10
        pitch=2.78
        x0=-16.35
        for i in range(bays+1):
            x=x0+i*pitch
            for dy in (-.53,.53):
                box(group,"RackSteel",x,y+dy,2.86,.073,.080,5.72)
                box(group,"Zinc",x,y+dy,.013,.15,.15,.026)
                # Upright and foot guards carry fork-truck scrapes at aisle ends.
                if i in (0,4,bays):
                    box(group,"Hazard",x,y+dy,.25,.13,.125,.48)
                else:
                    box(group,"BeamLip",x,y+dy,.128,.085,.087,.23)
            for step in range(4):
                za=.26+step*1.35
                a,b=(y-.50,y+.50) if step%2==0 else (y+.50,y-.50)
                strut(group,"Zinc",(x,a,za),(x,b,za+1.35),.032,.046)
        for i in range(bays):
            center=x0+(i+.5)*pitch
            for tier,z in enumerate((.22,2.08,3.96)):
                for dy in (-.53,.53):
                    box(group,"BeamOrange",center,y+dy,z,pitch-.065,.065,.138)
                    box(group,"BeamLip",center,y+dy,z-.062,pitch-.076,.078,.020)
                for n in range(5):
                    box(group,"Zinc",center+(n-2)*.54,y,z+.05,.044,1.01,.053)
                for pallet in (-.66,.66):
                    if rng.random() > (.08 if tier < 2 else .17):
                        stored_load(group,center+pallet,y,z+.081,front,rng)
                # Inventory tags occupy the beam face, kept legible as objects at distance.
                box(group,"Label",center-.97,y+front*.565,z+.014,.19,.005,.067)

    # Exterior end wall with insulated dock portals, seals, bumpers and service boxes.
    box("Envelope","Panel",-20.15,1.6,4.12,.18,14.8,8.24)
    for ywall in (-5.32,8.39):
        box("Envelope","Panel", -3.4,ywall,4.12,33.35,.15,8.24)
        box("Envelope","Concrete",-3.4,ywall, .30,33.35,.21,.60)
        for i in range(44):
            box("Envelope","PanelEdge",-19.65+i*.75,ywall,4.43,.018,.176,7.57)
    for cy in (-2.12,2.12,6.20):
        x=-19.99
        box("DockDoors","DarkIron", x,cy,2.15,.20,3.39,4.30)
        box("DockDoors","Shutter", x+.126,cy,2.04,.065,3.10,4.04)
        for i in range(18):
            box("DockDoors","PanelEdge",x+.166,cy,.12+i*.217,.014,3.10,.016)
        for edge in (-1.61,1.61):
            box("DockDoors","Rubber",x+.12,cy+edge,2.05,.25,.17,4.04)
            box("DockDoors","Rubber",x+.23,cy+edge,.31,.26,.28,.50)
        box("DockDoors","Rubber",x+.12,cy,4.11,.26,3.30,.23)
        for edge in (-.78,0.,.78):
            box("DockDoors","DarkIron",x+.185,cy+edge,2.68,.016,.58,.21)
            box("DockDoors","ToteRim",x+.198,cy+edge,2.68,.012,.48,.145)
        box("DockDoors","SignalGreen",x+.12,cy+1.82,1.21,.12,.11,.18)
        box("DockDoors","Hazard",x+.14,cy+1.82,1.01,.14,.20,.18)
        box("DockDoors","Shutter",x+.12,cy,5.35,.16,1.71,.61)
        for g in range(6):
            box("DockDoors","Purlin",x+.22,cy,5.12+g*.085,.05,1.61,.029)
    for i in range(7):
        x=-19.1+5.24*i
        for y in (-5.12,8.17):
            box("Roof","Structure",x,y,3.93,.21,.21,7.86)
            box("Roof","Purlin",x,y-.116,3.93,.24,.027,7.86)
        # Open roof trusses preserve access for the overhead engineering camera.
        for z in (7.05,7.95):
            box("Roof","Structure",x,1.525,z,.138,13.28,.12)
        for j in range(8):
            a=-5.11+j*1.66
            za,zb=(7.1,7.89) if j%2==0 else (7.89,7.1)
            strut("Roof","Purlin",(x,a,za),(x,a+1.66,zb),.076,.082)
        if i%2==1:
            for light_y in (-.94,3.92):
                box("Roof","DarkIron",x,light_y,6.97,1.30,.31,.081)
                box("Roof","LightFace",x,light_y,6.921,1.22,.24,.016)
    for y in (-4.35,-1.,2.8,6.7):
        box("Roof","Purlin",-3.4,y,7.99,33.35,.092,.109)

    for group,batch in batches.items():
        instancer=UsdGeom.PointInstancer.Define(stage, f"{ROOT}/{group}/Components")
        palette=sorted({row[0] for row in batch})
        prototypes=[]
        for name in palette:
            path=instancer.GetPath().AppendChild("Part"+name)
            part=UsdGeom.Cube.Define(stage,path)
            part.CreateSizeAttr(1.)
            part.CreateDisplayColorAttr([Gf.Vec3f(*FINISHES[name][0])])
            UsdShade.MaterialBindingAPI.Apply(part.GetPrim()).Bind(materials[name])
            prototypes.append(path)
        instancer.CreatePrototypesRel().SetTargets(prototypes)
        by_name={name:i for i,name in enumerate(palette)}
        instancer.CreateProtoIndicesAttr(Vt.IntArray([by_name[item[0]] for item in batch]))
        instancer.CreatePositionsAttr(Vt.Vec3fArray([Gf.Vec3f(*item[1]) for item in batch]))
        instancer.CreateScalesAttr(Vt.Vec3fArray([Gf.Vec3f(*item[2]) for item in batch]))
        instancer.CreateOrientationsAttr(Vt.QuathArray([item[3] for item in batch]))
