"""Bake the floor-standing industrial Scout, in metres local to each recorded rigid link."""
import argparse
import gzip
import hashlib
import json
import math
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
REFERENCE=ROOT/"results/scout-pivot-grip/mechanism.json.gz"
SMALL=ROOT/"results/scout-pivot-grip/native/motion/geometry.json"
SCALE=(5.,4.25,5.)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def mesh_from_faces(faces):
    points=[];normals=[];indices=[]
    for face in faces:
        vectors=[[b-a for a,b in zip(face[0],corner)] for corner in face[1:3]]
        u,v=vectors
        n=[u[(i+1)%3]*v[(i+2)%3]-u[(i+2)%3]*v[(i+1)%3] for i in range(3)]
        d=math.sqrt(sum(x*x for x in n))
        if d<1.e-12:continue
        first=len(points)//3
        for p in face:
            points.extend(round(x,8) for x in p);normals.extend(round(x/d,8) for x in n)
        for k in range(1,len(face)-1):indices.extend((first,first+k,first+k+1))
    return dict(positions=points,normals=normals,indices=indices)


def produced_boxes(x,y,z,bevel,corner):
    h=z/2;r=min(bevel,z*.22,x*.08,y*.08)
    outline=[]
    for dz,inset in ((-h,r),(-h+r,0),(h-r,0),(h,r)):
        a=x/2-inset;b=y/2-inset;c=min(corner,a*.65,b*.65)
        ring=[]
        for fx,fy,start in ((a-c,b-c,0),(-a+c,b-c,90),(-a+c,-b+c,180),(a-c,-b+c,270)):
            for k in range(5):
                t=math.radians(start+90*k/4)
                ring.append((fx+c*math.cos(t),fy+c*math.sin(t),dz))
        outline.append(ring)
    n=len(outline[0]);faces=[list(reversed(outline[0])),outline[-1]]
    for a,b in zip(outline,outline[1:]):
        for i in range(n):
            j=(i+1)%n;faces.append([a[i],a[j],b[j],b[i]])
    return mesh_from_faces(faces)


def radial(profile,steps,wheel=False):
    """Turn the section about local +Y; tread recesses preserve the centre land."""
    pts=[];normals=[];indices=[]
    for i,(y,r) in enumerate(profile):
        prev=profile[max(0,i-1)];nxt=profile[min(len(profile)-1,i+1)]
        dy=nxt[0]-prev[0];dr=nxt[1]-prev[1];length=math.hypot(dy,dr) or 1.
        for k in range(steps):
            angle=math.tau*k/steps
            depth=0.
            if wheel and r>.105 and abs(y)>.008:
                phase=((angle/math.tau)*32+abs(y)*14)%1.
                depth = min(1,abs(y)*100)*.0033*max(0,1-abs(phase-.58)/.22)
            rr=r-depth;c,s=math.cos(angle),math.sin(angle)
            pts.extend((round(rr*c,8),round(y,8),round(rr*s,8)))
            normals.extend((round(dy*c/length,8),round(-dr/length,8),round(dy*s/length,8)))
    for i in range(len(profile)-1):
        for k in range(steps):
            j=(k+1)%steps;a=i*steps+k;b=(i+1)*steps+k
            indices.extend((a,b,i*steps+j,i*steps+j,b,(i+1)*steps+j))
    if wheel:
        for i in range(1,len(profile)-1):
            for k in range(steps):
                def pt(row,col):
                    at=(row*steps+(col%steps))*3
                    return pts[at:at+3]
                u=[b-a for a,b in zip(pt(i-1,k),pt(i+1,k))]
                v=[b-a for a,b in zip(pt(i,k-1),pt(i,k+1))]
                n=[u[(j+1)%3]*v[(j+2)%3]-u[(j+2)%3]*v[(j+1)%3] for j in range(3)]
                length=math.sqrt(sum(x*x for x in n))
                normals[(i*steps+k)*3:(i*steps+k)*3+3]=[round(x/length,8) for x in n]
    return dict(positions=pts,normals=normals,indices=indices)


def matrix(x,y,z,scale=(1,1,1),axis="Y"):
    rotations={"Y":((1,0,0),(0,1,0),(0,0,1)),"X":((0,-1,0),(1,0,0),(0,0,1)),
               "Z":((1,0,0),(0,0,1),(0,-1,0))}
    return [component for vector,k in zip(rotations[axis],scale) for component in (*[v*k for v in vector],0)]+[x,y,z,1]


def bake(folder):
    receipt=json.loads((folder/"receipt.json").read_bytes())
    physical_file=folder/"geometry.json"
    physical=json.loads(physical_file.read_bytes());old=json.loads(SMALL.read_bytes())
    assert receipt["model"]=="scout-industrial-pickup-v1" and receipt["mass_g"]==1000
    assert receipt["recorded_sha256"]["world.sdf"]==physical["world_sha256"]==sha(folder/"world.sdf")
    assert receipt["recorded_sha256"]["geometry.json"]==sha(physical_file)
    assert receipt["recorded_sha256"]["frames.ndjson.gz"]==sha(folder/"frames.ndjson.gz")
    parent=json.loads(gzip.decompress(REFERENCE.read_bytes()))
    real={r["name"]:r["visuals"] for r in physical["links"]}
    prior={r["name"]:r["visuals"] for r in old["links"]}
    instances=[];geometry={};materials={};joints={}
    shared=set(real)-{"floor","left","right","specimen","body"}
    for link in shared:
        assert len(real[link])==len(prior[link])
        for a,b in zip(real[link],prior[link],strict=True):
            assert a["name"]==b["name"] and a["type"]==b["type"]=="box"
            assert max(abs(x-y*k) for x,y,k in zip(a["size"],b["size"],SCALE))<1e-9
            assert max(abs(x-y*k) for x,y,k in zip(a["pose"][:3],b["pose"][:3],SCALE))<1e-9
            assert max(abs(x-y) for x,y in zip(a["pose"][3:],b["pose"][3:]))<1.e-9
    for item in parent["instances"]:
        if item["link"] in shared:
            mat=item["matrix"][:]
            for i in range(16):
                if i%4!=3:mat[i]=round(mat[i]*SCALE[i%4],10)
            instances.append({**item,"matrix":mat})
            geometry[item["geometry"]]=parent["geometry"][item["geometry"]]
            materials[item["material"]]=parent["materials"][item["material"]]
    for n,j in parent["joints"].items():
        joints[n]={**j,"distal_m":[round(v*k,9) for v,k in zip(j["distal_m"],SCALE)]}
    palette={
        "powder":("Industrial graphite powder coat","35454a",.37,.51),"service":("Industrial service grey","6c7979",.40,.46),
        "ivory":("Warm ivory access plate","c4cbc4",.39,.35),"charcoal":("Gasket and tire rubber","373a36",.76,.01),
        "silver":("Turned spindle bright steel","c1c7c5",.25,.82),"iron":("Black steel bearing cap","455254",.32,.70),
        "orange":("Safety orange cartridge","d97825",.43,.20),"rim":("Deep grey alloy rim","687472",.30,.75),
        "accent":("Amber enamel","d5a842",.47,.17),"glass":("Sensor glass","1d302f",.15,.32),
        "indicator":("Diagnostic status lens","82b39d",.21,.22),"print":("Engraved equipment id","323d40",.54,.22)}
    for k,(name,color,rough,metal) in palette.items():
        materials[k]=dict(name=name,color_srgb=[int(color[i:i+2],16)/255 for i in (0,2,4)],roughness=rough,metalness=metal,
                          emissive=[.010,.052,.028] if k=="indicator" else [0,0,0])
    geometry["servo_socket"]=radial([(-.5,0),(-.5,1),(.5,1),(.5,0)],6)
    geometry["round_boss"]=radial([(-.5,0),(-.5,.90),(-.38,1),(.35,1),(.5,.92),(.5,0)],48)
    def item(link,part,geo,mat,center,scale=(1,1,1),axis="Y"):
        instances.append(dict(link=link,part=part,geometry=geo,material=mat,matrix=matrix(*center,scale,axis)))
    def box(link,name,pt,dims,mat,edge=.003,corner=.010):
        g="formed_"+"_".join(str(x) for x in (*dims,edge,corner))
        if g not in geometry:geometry[g]=produced_boxes(*dims,edge,corner)
        item(link,name,g,mat,pt)
    def cylinder(link,name,pt,r,t,mat,axis="Y",hexagonal=False):
        item(link,name,"servo_socket" if hexagonal else "round_boss",mat,pt,(r,t,r),axis)

    tire=real["left"][0];r=tire["radius"];h=tire["length"]/2
    assert real["right"][0]["radius"]==r==.120 and h==.045 and tire["type"]=="cylinder"
    tyre_profile=[(-h,.071),(-h,.098),(-h+.001,.105),(-h+.004,.112),(-h+.010,.118),
                  (-h+.017,r),(-.017,r),(-.008,r),(0,r),(.008,r),(.017,r),(h-.017,r),
                  (h-.010,.118),(h-.004,.112),(h-.001,.105),(h,.098),(h,.071)]
    geometry["industrial_tyre"]=radial(tyre_profile,192,True)
    for side,link in ((1,"left"),(-1,"right")):
        item(link,"Moulded industrial cylindrical tyre","industrial_tyre","charcoal",(0,0,0))
        cylinder(link,"Closed powder coated wheel center",(0,0,0),.077,.081,"iron")
        cylinder(link,"Machined rim shoulder",(0,side*.041,0),.073,.006,"silver")
        cylinder(link,"Inset tapered hub dish",(0,side*.0423,0),.063,.004,"rim")
        cylinder(link,"Sealed drive bearing",(0,side*.044,0),.026,.0016,"iron")
        cylinder(link,"Drive spindle hex",(0,side*.0445,0),.015,.0010,"silver",hexagonal=True)
        for i in range(8):
            a=math.tau*i/8
            cylinder(link,"Hub bolt seat",(.051*math.cos(a),side*.0441,.051*math.sin(a)),.0051,.0014,"iron")
            cylinder(link,"Retained hub bolt",(.051*math.cos(a),side*.0447,.051*math.sin(a)),.0032,.0006,"silver",hexagonal=True)
        for i in range(5):
            a=math.tau*(i+.5)/5
            cylinder(link,"Service boss",(.035*math.cos(a),side*.0442,.035*math.sin(a)),.0062,.0013,"iron")
        # Fixed guards and their inboard mounting arms travel with the
        # chassis. Independent motor wheels spin inside a 5 mm clear bore.
        if "formed_guard" not in geometry:
            faces=[]
            profile=[(.125,-.039),(.126,-.043),(.130,-.043),(.136,-.039),
                     (.136,.039),(.130,.043),(.126,.043),(.125,.039)]
            rings=[]
            for step in range(49):
                angle=.27+(math.pi-.54)*step/48
                rings.append([(radius*math.cos(angle),yy,radius*math.sin(angle)) for radius,yy in profile])
            for previous,current in zip(rings,rings[1:]):
                for k in range(len(profile)):
                    n=(k+1)%len(profile)
                    faces.append([previous[k],previous[n],current[n],current[k]])
            faces.extend((rings[0],list(reversed(rings[-1]))))
            geometry["formed_guard"]=mesh_from_faces(faces)
        item("body","Fixed formed steel wheel guard","formed_guard","service",(0,side*.340,0))
        for x in (-.080,.080):
            box("body","Stepped mudguard bracket",(x,side*.291,.095),(.035,.070,.024),"iron",.002,.004)
    case=real["specimen"][0]["size"]
    assert case==[.135,.1275,.1]
    box("specimen","Cartridge / moulded housing",(0,0,-.0065),(.135,.1275,.087),"orange",.0015,.006)
    box("specimen","Gasket seam",(0,0,.03775),(.1338,.1263,.0015),"charcoal",.0003,.0055)
    box("specimen","Removable lipped lid",(0,0,.04425),(.135,.1275,.0115),"orange",.001,.0055)
    for x in (-.064,.064):
        for y in (-.032,.032):
            box("specimen","Inset lid catch",(x,y,.035),(.002,.010,.017),"iron",.0003,.001)
            box("specimen","Catch thumb",(x+math.copysign(.001,x),y,.035),(.001,.006,.009),"silver",.0002,.001)
    box("specimen","Recessed carry handle well",(0,0,.0494),(.068,.032,.001),"charcoal",.0002,.007)
    box("specimen","Flush handle",(0,0,.0497),(.054,.008,.0005),"iron",.0001,.003)
    # Welded rectangular hollow-section stiffeners under the outboard half
    # of the measured cantilever. Leave the wheel and jaw working zone open.
    p0=(.526,-.091);p1=(.910,-.396)
    dy,dz=p1[0]-p0[0],p1[1]-p0[1];length=math.hypot(dy,dz)
    n=(-dz/length*.018,dy/length*.018)
    outlines=[(p0[0]+n[0],p0[1]+n[1]),(p1[0]+n[0],p1[1]+n[1]),
              (p1[0]-n[0],p1[1]-n[1]),(p0[0]-n[0],p0[1]-n[1])]
    rim=[[(x,y,z) for y,z in outlines] for x in (-.019,.019)]
    geometry["station_brace"]=mesh_from_faces([rim[0],list(reversed(rim[1]))]+[
        [rim[0][i],rim[0][(i+1)%4],rim[1][(i+1)%4],rim[1][i]] for i in range(4)])
    item("source","Cantilever knee brace","station_brace","service",(0,0,0))
    box("source","Fixed station foot",(0,.935,-.5815),(.166,.133,.012),"iron",.002,.012)
    for x in (-.063,.063):
        for y in (.890,.980):
            cylinder("source","M10 floor anchor",(x,y,-.573),.009,.005,"silver","Z",True)
    box("source","Guide datum band",(0,.935,-.267),(.062,.053,.041),"accent",.001,.003)
    # Every exposed carry fitting remains under the 100 mm height and clear
    # of the flat +/-Y contact faces used by the physical sliding jaws.
    l="body";body=real[l][0]
    assert body["size"]==[.38,.544,.33] and body["pose"][2]==.185
    box(l,"Isolated bottom skid",(0,0,.041),(.351,.494,.042),"charcoal",.004,.032)
    box(l,"Cast battery and drive enclosure",(0,0,.133),(.367,.530,.171),"powder",.009,.036)
    box(l,"Lower perimeter impact rail",(0,0,.100),(.380,.544,.040),"charcoal",.004,.030)
    box(l,"Upper equipment plenum",(0,0,.258),(.371,.536,.153),"powder",.009,.038)
    box(l,"Perimeter service joint",(0,0,.301),(.376,.538,.008),"charcoal",.001,.031)
    box(l,"Formed shoulder deck",(0,0,.329),(.364,.523,.042),"service",.007,.032)
    # Two independent front service panels, real seals, screws and a signed
    # optical rail distinguish the floor version from the benchtop Scout.
    for y in (-.115,.115):
        box(l,"Front drawer gasket",(.185,y,.211),(.008,.205,.134),"charcoal",.002,.008)
        box(l,"Front drawer access",(.187,y,.211),(.005,.200,.129),"ivory",.001,.005)
        for yy in (-.086,.086):
            for zz in (.158,.262):
                cylinder(l,"Quarter turn inset",(.190,y+yy,zz),.0043,.001,"iron","X",True)
    box(l,"Flush optical scanner",(.188,-.070,.209),(.003,.152,.047),"iron",.0008,.009)
    for y in (-.118,-.025):
        cylinder(l,"Optical window ring",(.1896,y,.208),.014,.0014,"silver","X")
        cylinder(l,"Polarized dark window",(.1902,y,.208),.0105,.0007,"glass","X")
    for y in (-.187,.187):
        box(l,"Shoulder cover hardpoint",(-.118,y,.338),(.084,.103,.020),"iron",.003,.015)
        for x in (-.145,-.091):
            cylinder(l,"Foot fastener",(x,y,.348),.0048,.002,"silver","Z",True)
    for sign in (-1,1):
        box(l,"Driver filter panel",(0,sign*.267,.220),(.260,.006,.109),"service",.002,.010)
        for j in range(9):
            box(l,"Angled filtered ventilation",(-.096+j*.023,sign*.270,.227),(.007,.002,.058),"iron",.001,.002)
        box(l,"Replaceable rub strip",(0,sign*.271,.145),(.287,.002,.023),"accent",.0003,.003)
    for y in (-.195,.195):
        box(l,"Protected front bumper tip",(.183,y,.126),(.013,.096,.025),"service",.002,.008)
    for i in range(7):
        box(l,"Circulation intake",(.184,-.062+i*.019,.065),(.006,.006,.020),"iron",.001,.002)
    box(l,"Status diffuser",(.151,0,.3483),(.013,.173,.003),"indicator",.0005,.003)
    # Original single-line relief lettering. Each run is an inked stroke,
    # grouped on the front service door; no font runtime is required.
    glyphs={"L":["1000","1000","1000","1000","1111"],"O":["0110","1001","1001","1001","0110"],
            "A":["0110","1001","1111","1001","1001"],"D":["1110","1001","1001","1001","1110"],
            "W":["10001","10001","10101","10101","01010"],"I":["111","010","010","010","111"],
            "S":["0111","1000","0110","0001","1110"],"E":["1111","1000","1110","1000","1111"]}
    start_y=.048;unit=.0033
    for c in "LOADWISE":
        lines=glyphs[c]
        for row,line in enumerate(lines):
            col=0
            while col<len(line):
                if line[col]=="0":
                    col+=1;continue
                end=col+1
                while end<len(line) and line[end]=="1":end+=1
                box(l,"Enclosure maker mark",(.1898,start_y+(col+end)*unit/2,.217+(2-row)*unit),
                    (.0005,(end-col)*unit,.0033),"print",.00006,.0001)
                col=end
        start_y+=unit*(len(lines[0])+1)
    info=dict(schema="loadwise-scout-gripper-mechanism/1",model_id=receipt["model"],run_id=receipt["run_id"],units="m",
              frame="Gazebo link-local, xyzw poses, column-major matrices",joints=joints,
              source_geometry_sha256=sha(physical_file),source_world_sha256=physical["world_sha256"],
              source_poses_sha256=sha(folder/"frames.ndjson.gz"),source_receipt_sha256=sha(folder/"receipt.json"),
              source_mesh_sha256=sha(REFERENCE),case_size_m=case,wheel_size_m=[r,h*2],decision_owner=receipt["decision_owner"],
              hand_owner=receipt["hand_owner"],sources_sha256_lf={"operator_ui/bake_industrial_scout.py":hashlib.sha256(Path(__file__).read_bytes().replace(b"\r\n",b"\n")).hexdigest()},
              geometry=geometry,materials=materials,instances=instances)
    assert set(i["link"] for i in instances)==set(real)-{"floor"}
    return json.dumps(info,separators=(",",":"),sort_keys=True,allow_nan=False).encode()


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source",type=Path,default=ROOT/"results/scout-industrial-grip/native/motion")
    p.add_argument("--out",type=Path,default=ROOT/"results/scout-industrial-grip/mechanism.json.gz")
    p.add_argument("--check",action="store_true")
    args=p.parse_args();record=bake(args.source)
    if args.check:assert gzip.decompress(args.out.read_bytes())==record
    else:
        args.out.parent.mkdir(parents=True,exist_ok=True)
        args.out.write_bytes(gzip.compress(record,compresslevel=9,mtime=0))
    print(args.out,sha(args.out))
