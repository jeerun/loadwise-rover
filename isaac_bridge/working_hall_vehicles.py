"""Fit line-side service hardware to each recorded nine-link four-wheel carrier."""
import hashlib
import json
import math
from pathlib import Path

import numpy as np
from pxr import Gf, Sdf, Usd, UsdGeom, UsdShade, Vt

from isaac_bridge.endurance_vehicle import LINKS, stencil, surface
from isaac_bridge.factory_studio_finishes import texture_input
from isaac_bridge.finish import material, shell
from isaac_bridge.industrial_vehicle import cylinder
from isaac_bridge.scout_material_studio import normal_input
from sim.endurance import MODEL_ID, SPEC, model_sha256, parts


ROOT=Path(__file__).resolve().parents[1]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def tire(stage,path,radius,width,mat):
    """Smooth sidewalls and staggered tread channels cut inward from the true radius."""
    sections=[(-.5,.64),(-.5,.78),(-.490,.840),(-.467,.90),(-.423,.951),(-.355,.982),
              (-.295,.996),(-.245,1.),(-.205,1.),(-.165,1.),(-.125,1.),(-.085,1.),
              (-.045,1.),(0,1.),(.045,1.),(.085,1.),(.125,1.),(.165,1.),(.205,1.),
              (.245,1.),(.295,.996),(.355,.982),(.423,.951),(.467,.90),(.490,.840),(.5,.78),(.5,.64)]
    steps=288
    rings=[]
    for y,profile in sections:
        samples=[]
        for i in range(steps):
            theta=math.tau*i/steps
            crown=max(0.,min(1.,(.455-abs(y))/.09))*min(1.,abs(y)/.061)
            phase=(i*36/steps+abs(y)*1.43+(.5 if y>0 else 0.))%1.
            cut=max(0.,1.-abs(phase-.49)/.178)*crown*.0034
            groove=.0009*math.exp(-((abs(y)-.165)/.018)**2)
            r=radius*profile-cut-groove
            samples.append([r*math.cos(theta),y*width,r*math.sin(theta)])
        rings.append(samples)
    p=np.asarray(rings)
    circum=np.roll(p,-1,axis=1)-np.roll(p,1,axis=1)
    band=np.gradient(p,axis=0)
    n=np.cross(band,circum);n/=np.maximum(1e-12,np.linalg.norm(n,axis=-1,keepdims=True))
    faces=[]
    for row in range(len(sections)-1):
        for i in range(steps):
            a=row*steps+i;b=row*steps+(i+1)%steps
            faces.append([a,a+steps,b+steps,b])
    return surface(stage,path,p.reshape(-1,3).tolist(),faces,mat,n.reshape(-1,3).tolist())


def guard(stage,path,width,mat):
    points=[];faces=[]
    # Two returned lips and a softly curved crown sit at least 6 mm above
    # the contact radius. The swept piece stays on its steering knuckle.
    shape=[(.108,-.53),(.111,-.590),(.115,-.590),(.120,-.50),(.120,.50),(.115,.590),(.111,.590),(.108,.53)]
    for j in range(37):
        a=math.radians(30+j*(120/36))
        for r,y in shape:points.append((r*math.cos(a),width*y,r*math.sin(a)))
        if j:
            for i in range(len(shape)-1):
                n=(j-1)*len(shape)+i
                faces.append((n,n+1,n+1+len(shape),n+len(shape)))
    return surface(stage,path,points,faces,mat)


def loom(stage,path,positions,r,mat):
    pts=[];faces=[]
    vec=[Gf.Vec3d(*v) for v in positions]
    last=None
    for i,p in enumerate(vec):
        tangent=(vec[min(len(vec)-1,i+1)]-vec[max(0,i-1)]).GetNormalized()
        ref=last if last is not None else Gf.Vec3d(0,0,1)
        first=(ref-tangent*(ref*tangent)).GetNormalized()
        second=Gf.Cross(tangent,first);last=first
        for k in range(12):
            a=k*math.tau/12
            pts.append(tuple(p+r*(first*math.cos(a)+second*math.sin(a))))
            if i:
                j=(i-1)*12+k;j2=(i-1)*12+(k+1)%12
                faces.append((j,j2,j2+12,j+12))
    return surface(stage,path,pts,faces,mat)


def restraint(stage,path,cx,cy,ztop,ztray,half,anchor_y,mat,stitch):
    # Cargo is a fixed known configuration. Each strap spans two independent
    # tray anchors and lies over the supported transit-case lid.
    edge=half
    left,right=anchor_y
    route=[(left,ztray+.014),(left+.005,ztray+.023),
           (cy-edge-.004,ztop-.010),(cy-edge-.001,ztop-.003),(cy-edge+.006,ztop+.0007),
           (cy+edge-.006,ztop+.0007),(cy+edge+.001,ztop-.003),(cy+edge+.004,ztop-.010),
           (right-.005,ztray+.023),(right,ztray+.014)]
    for suffix,width,dx,lift,material_ in (("Web",.017,0,.0012,mat),("WovenEdgeL",.0015,-.006,.0017,stitch),
                                          ("WovenEdgeR",.0015,.006,.0017,stitch)):
        pts=[(cx+dx+s*width/2,y,z+lift) for y,z in route for s in (-1,1)]
        surface(stage,path+"/"+suffix,pts,[(2*i,2*i+1,2*i+3,2*i+2) for i in range(len(route)-1)],material_)
    return route


def finish_carrier(stage,root,profile,identifier,assets):
    if identifier not in ("a","b") or not str(root).endswith("Carrier_"+identifier):
        raise ValueError("The optical carrier needs its recorded A or B identity")
    if profile not in SPEC["profiles"] or not SPEC["profiles"][profile]:
        raise ValueError("Case restraints require a loaded Endurance profile")
    root=str(root).rstrip("/");rover=root+"/Rover";base=rover+"/base"
    registered=stage.GetPrimAtPath(rover)
    if not registered or registered.GetCustomDataByKey("canonical_sha256")!=model_sha256() or registered.GetCustomDataByKey("payload_profile")!=profile:
        raise ValueError("Finish requires the authored Endurance model and measured payload")
    original={k:UsdGeom.Xformable(stage.GetPrimAtPath(rover+"/"+k)).GetLocalTransformation() for k in LINKS}
    mat_root=Path(assets)/"factory-optics/rover-finish-v1"
    specs=json.loads((mat_root/"materials.json").read_bytes())
    palette={
        "boot":((.030,.034,.031),.74,.02,"rubber"),"graphite":((.053,.072,.069),.43,.3,"powder"),
        "satin":((.37,.435,.420),.38,.73,"brushed"),"bronze":((.48,.27,.09),.34,.69,"brushed"),
        "case":((.68,.27,.055) if identifier=="a" else (.032,.273,.289),.41,.28,"powder"),
        "web":((.115,.132,.119),.72,0,None),"edge":((.67,.62,.44),.77,0,None),
        "white":((.75,.79,.75),.5,.2,None),"window":((.017,.045,.056),.15,.33,None)}
    mats={};bound={}
    for key,(color,rough,metal,family) in palette.items():
        m=mats[key]=material(stage,"WorkingCarrier"+identifier.upper()+key.title(),color,rough,metal)
        if family:
            entry=specs["finishes"][family];shader=UsdShade.Shader.Get(stage,m.GetPath().AppendChild("Surface"))
            texture_input(stage,m,shader,"roughness",mat_root/entry["roughness"]["file"])
            normal_input(m,stage,shader,mat_root/entry["normal"]["file"])
            bound[str(m.GetPath())]=entry["tile_m"]
    radius=SPEC["wheel_radius_m"];width=SPEC["wheel_width_m"]
    hidden=[]
    def replace(path):
        prim=stage.GetPrimAtPath(path)
        if not prim:raise ValueError("Expected original optical part "+path)
        UsdGeom.Imageable(prim).MakeInvisible()
        hidden.append(path.removeprefix(rover+"/"))
    mounts=[]
    for tag in ("fl","fr","rl","rr"):
        w=rover+"/wheel_"+tag;k=rover+"/knuckle_"+tag;sign=1 if tag[1]=="l" else -1
        q=w+"/FactoryDrive";f=k+"/FactoryGuard";mounts.extend((q,f))
        for name in ("TubelessCarcass","DirectionalCrown","Sidewall"):replace(w+"/Rotating/"+name)
        replace(k+"/PressedGuard")
        tire(stage,q+"/CrownedTire",radius,width,mats["boot"])
        guard(stage,f+"/FormedCrown",width,mats["graphite"])
        for j,x in enumerate((-.049,.049)):
            z=math.sqrt(.119**2-x**2)
            shell(stage,f+f"/Reflector{j}",(x,sign*width*.54,z-.003),(.021,.0021,.0065),.0008,mats["edge"])
        for j in range(6):
            a=(j+.5)*math.tau/6
            center=(.040*math.cos(a),sign*(width/2+.0068),.040*math.sin(a))
            cylinder(stage,q+f"/CastRelief{j}",center,.0065,.0012,"Y",mats["graphite"])
        cylinder(stage,q+"/BearingBand",(0,sign*(width/2+.0108),0),.024,.002,"Y",mats["bronze"])
        cylinder(stage,q+"/HubCap",(0,sign*(width/2+.0126),0),.0175,.003,"Y",mats["graphite"])
        cylinder(stage,q+"/Spindle",(0,sign*(width/2+.0144),0),.0091,.0015,"Y",mats["satin"])
    q=base+"/FactoryService";mounts.append(q)
    for i,s in enumerate((-1,1)):
        y=s*.221
        shell(stage,q+f"/PortGasket{i}",(.107,y,.123),(.056,.007,.044),.002,mats["boot"])
        shell(stage,q+f"/TerminalPanel{i}",(.107,y+s*.0033,.123),(.050,.004,.037),.0012,mats["case"])
        cylinder(stage,q+f"/DataSocket{i}",(.116,y+s*.006,.124),.010,.004,"Y",mats["satin"])
        cylinder(stage,q+f"/DustCap{i}",(.116,y+s*.009,.124),.0087,.0025,"Y",mats["boot"])
        x=.215
        source=[(x-.040,s*.202,.153),(x-.017,s*.214,.151),(x+.006,s*.220,.146),
                (x+.023,s*.220,.136),(x+.042,s*.210,.126),(x+.071,s*.191,.121),(x+.087,s*.179,.118)]
        loom(stage,q+f"/ProtectedSensorHarness{i}",source,.0041,mats["boot"])
        for j,p in enumerate((source[0],source[-1])):
            shell(stage,q+f"/LoomGland{i}{j}",p,(.014,.016,.011),.002,mats["satin"])
        plate=q+f"/FleetPlate{i}"
        shell(stage,plate,(-.126,s*.223,.159),(.069,.0029,.025),.0012,mats["case"])
        stencil(stage,q+f"/FleetStencil{i}",identifier.upper()+" / 02",.015,
                lambda u,v:(-.126+s*(.032-u),s*.225,.1515+v),mats["white"])
        shell(stage,q+f"/ScannerWing{i}",(.506,s*.109,.169),(.042,.027,.035),.006,mats["graphite"])
        shell(stage,q+f"/WingAccent{i}",(.520,s*.111,.176),(.013,.018,.005),.0008,mats["case"])
    physical={p["name"]:p for p in parts(profile)}
    cargo=physical["cargo"];tray=physical["tray"]
    cx,cy,cz=cargo["center_m"];length,b,h=cargo["dimensions_m"]
    tray_z=tray["center_m"][2]+tray["dimensions_m"][2]/2
    case_path=base+"/CargoFixture/TransitCase"
    for i,sign in enumerate((-1,1)):
        replace(case_path+f"/AssetPlate{i}")
        replace(case_path+f"/MassStamp{i}")
        plate=q+f"/CaseData{i}"
        face=cx+sign*(length/2-.0039)
        shell(stage,plate+"/EtchedPanel",(face,cy,cz-.003),(.0015,.114,.043),.0006,mats["graphite"])
        x=face+sign*.0009
        for line,(word,size,z) in enumerate((("CARGO / "+identifier.upper(),.0040,.0095),
              (f"{cargo['mass_kg']:.0f} KG",.0094,-.0030),
              ("LOT "+identifier.upper()+" / 02",.0036,-.0170))):
            stencil(stage,plate+f"/Row{line}",word,size,
                    lambda u,v:(x,cy+sign*(-.044+u),cz+z+v),mats["white"])
        shell(stage,plate+"/Divider",(x,cy,cz-.007),(.00015,.086,.0007),.00005,mats["satin"])
        for j,side in enumerate((-1,1)):
            for k,tall in enumerate((-1,1)):
                cylinder(stage,plate+f"/Rivet{j}{k}",(x,cy+side*.052,cz-.003+tall*.016),
                         .00165,.0012,"X",mats["satin"])
        # Two inked upright arrows make the lift orientation readable at the fixture.
        for j in range(2):
            y=cy+sign*(.021+.009*j)
            vertices=[(x,y+sign*dy,cz+dz) for dy,dz in ((-.003,-.002),
                (-.0008,-.002),(-.0008,-.005),(.0008,-.005),(.0008,-.002),(.003,-.002),(0,.004))]
            surface(stage,plate+f"/UprightMark{j}",vertices,[list(range(7))],mats["edge"])
    rail=tray["dimensions_m"][1]/2-.022
    anchor_y=max(tray["center_m"][1]-rail,cy-b/2-.066),min(tray["center_m"][1]+rail,cy+b/2+.066)
    anchors=[]
    for j,x in enumerate((cx-.127,cx+.127)):
        belt=q+f"/TransitRestraint{j}"
        route=restraint(stage,belt,x,cy,cz+h/2,tray_z,b/2,anchor_y,mats["web"],mats["edge"])
        for i,(y,z) in enumerate((route[0],route[-1])):
            anchors.append([x,y,tray_z])
            shell(stage,belt+f"/AnchorPlate{i}",(x,y,tray_z+.002),(.044,.032,.004),.001,mats["satin"])
            cylinder(stage,belt+f"/CaptivePin{i}",(x,y,z),.0032,.025,"X",mats["bronze"])
            for k,s in enumerate((-1,1)):
                shell(stage,belt+f"/Clevis{i}{k}",(x+s*.013,y,z-.004),(.003,.013,.015),.001,mats["graphite"])
        shell(stage,belt+"/LidCinch",(x,cy-.081,cz+h/2+.0030),(.025,.032,.005),.0009,mats["satin"])
        shell(stage,belt+"/Recess",(x,cy-.082,cz+h/2+.006),(.015,.020,.0018),.0005,mats["graphite"])
    # Metric UVs on the added surfaces. Wheel crowns unwrap around their
    # true axle. Registered controls and wheel transforms remain untouched.
    count=0;uv_count=0
    for mount in mounts:
        for prim in Usd.PrimRange(stage.GetPrimAtPath(mount)):
            if not prim.IsA(UsdGeom.Mesh):continue
            count+=1
            m=UsdShade.MaterialBindingAPI(prim).ComputeBoundMaterial()[0]
            tile=bound.get(str(m.GetPath()))
            if not tile:continue
            mesh=UsdGeom.Mesh(prim);p=np.asarray(mesh.GetPointsAttr().Get())
            indices=np.asarray(mesh.GetFaceVertexIndicesAttr().Get())
            counts=mesh.GetFaceVertexCountsAttr().Get();coords=[];off=0
            for n in counts:
                v=p[indices[off:off+n]];off+=n
                normal=np.cross(v[1]-v[0],v[2]-v[0]);axis=np.argmax(abs(normal))
                if prim.GetName()=="CrownedTire" and axis!=1:
                    angle=np.unwrap(np.arctan2(v[:,2],v[:,0]))
                    uv=np.stack((angle*radius,v[:,1]),axis=1)
                else:uv=v[:,((1,2),(0,2),(0,1))[axis]]
                coords.extend((uv/tile).tolist())
            pv=UsdGeom.PrimvarsAPI(mesh).CreatePrimvar("st",Sdf.ValueTypeNames.TexCoord2fArray,UsdGeom.Tokens.faceVarying)
            pv.Set(Vt.Vec2fArray.FromNumpy(np.asarray(coords,dtype=np.float32)));uv_count+=1
    if any(UsdGeom.Xformable(stage.GetPrimAtPath(rover+"/"+k)).GetLocalTransformation()!=v for k,v in original.items()):
        raise ValueError("Optical work moved a measured link")
    return dict(model_id=MODEL_ID,model_sha256=model_sha256(),identifier=identifier,profile=profile,
                optical_source="isaac_bridge/endurance_vehicle.py",optical_source_sha256_lf=hashlib.sha256(
                    (ROOT/"isaac_bridge/endurance_vehicle.py").read_bytes().replace(b"\r\n",b"\n")).hexdigest(),
                finish_manifest_sha256=sha(mat_root/"materials.json"),moving_links=list(LINKS),
                tire_radius_m=radius,tire_width_m=width,guard_inner_radius_m=.108,restraint_anchors_m=anchors,
                cargo_mass_kg=cargo["mass_kg"],covered_original_parts=hidden,added_meshes=count,metric_mapped_meshes=uv_count)
