"""Dress the measured two-arm factory transfer with removable motor and harness covers."""
import argparse
import gzip
import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from operator_ui.bake_industrial_scout import matrix, mesh_from_faces, radial, sha
from operator_ui.bake_linear_scout import shell_rings
from operator_ui.check_shoulder_bearings import from_local
from scripts.provenance import source_sha256

STUDY = ROOT / "results/shoulder-transfer"
SOURCE = STUDY / "host-1ms"
OLD = ROOT / "results/scout-shoulder-v2"
OUTPUT = STUDY / "service-finish/mechanism.json.gz"


def closed_loft(rings):
    """Consistent outward winding on a tapered solid, including mirrored covers."""
    center = [sum(p[j] for row in rings for p in row) / sum(map(len, rings)) for j in range(3)]
    faces = [rings[0], rings[-1]]
    for a, b in zip(rings, rings[1:]):
        for k in range(len(a)):
            n = (k+1) % len(a)
            faces.append([a[k], a[n], b[n], b[k]])
    for i, face in enumerate(faces):
        u, v = ([p[j]-face[0][j] for j in range(3)] for p in face[1:3])
        normal = [u[(j+1)%3]*v[(j+2)%3]-u[(j+2)%3]*v[(j+1)%3] for j in range(3)]
        if sum(n*(q-c) for n,q,c in zip(normal,face[0],center)) < 0:
            faces[i] = list(reversed(face))
    return mesh_from_faces(faces)


def molded_arm(dx, dz, sections, outward=0):
    length = math.hypot(dx, dz)
    # Each row gives distance along the real joint axis, upper/lower web heights,
    # casting half-width and the centerline offset on the exposed side.
    rings = []
    for t, upper, lower, h, side_center in sections:
        profile = [(upper*.78,-h),(upper,-h*.65),(upper,h*.62),(upper*.70,h),
                   (-lower*.68,h),(-lower,h*.48),(-lower,-h*.50),(-lower*.75,-h)]
        rings.append([(t*dx - u*dz/length, y+side_center*outward,t*dz+u*dx/length) for u,y in profile])
    return closed_loft(rings)


def side_cover(outline, sign, start, end):
    cx = sum(x for x,z in outline)/len(outline)
    cz = sum(z for x,z in outline)/len(outline)
    return closed_loft([[(cx+(x-cx)*size,sgn*y,cz+(z-cz)*size) for x,z in outline]
                        for y,size,sgn in ((start,.96,sign),(start+.003,1,sign),(end-.002,1,sign),(end,.96,sign))])


def folded_cover(stations, sign):
    """Swept deck leaves a center service parting and a cutout behind each arm."""
    rings=[]
    for y,rear,front,base,crest in stations:
        rings.append([(x,sign*y,z) for x,z in ((rear+.013,base), (front-.032,base), (front-.005,base+.024),
                                               (front,crest-.020), (front-.025,crest-.002),
                                               (rear+.034,crest+.002),(rear,crest-.009),(rear,base+.014))])
    return closed_loft(rings)


def optical_band():
    rings=[]
    for y,reach,half in ((-.244,.154,.025),(-.211,.178,.034),(-.153,.190,.036),
                         (-.075,.196,.039),(.075,.196,.039),(.153,.190,.036),(.211,.178,.034),(.244,.154,.025)):
        z=.217
        rings.append([(x,y,z+v) for x,v in ((reach-.029,-half+.005),(reach-.008,-half),
                                              (reach,-half+.010),(reach,half-.007),(reach-.003,half),
                                              (reach-.033,half-.003))])
    return closed_loft(rings)


def bake():
    old = OLD/"mechanism.json.gz"
    art = json.loads(gzip.decompress(old.read_bytes()))
    record = json.loads((SOURCE/"receipt.json").read_bytes())
    geom = json.loads((SOURCE/"geometry.json").read_bytes())
    assert record["model"]==art["model_id"] and record["mode"]=="HOST REFERENCE"
    assert record["plant"]["specimen_mass_kg"]==1 and geom["world_sha256"]==sha(SOURCE/"world.sdf")
    for k in ("world.sdf","frames.ndjson.gz","geometry.json"):
        assert record["files_sha256"][k]==sha(SOURCE/k)
    previous_geometry = json.loads((OLD/"native/motion/geometry.json").read_bytes())
    previous = {x["name"]:x["visuals"] for x in previous_geometry["links"]}
    current = {x["name"]:x["visuals"] for x in geom["links"]}
    assert set(current)-set(previous)=={"receiver"} and all(current[k]==v for k,v in previous.items())
    geometry, materials = art["geometry"], art["materials"]
    coatings = {"work_cream":("Warm ceramic motor enamel","cbc9b8",.36,.27),
                "work_graphite":("Fine graphite powder finish","344144",.44,.34),
                "work_iron":("Recessed iron casting","202c31",.43,.46),
                "work_copper":("Burnt orange maintenance release","c76532",.41,.38),
                "work_alloy":("Glass bead blasted aluminium","929a95",.35,.75)}
    for key,(label,color,rough,metal) in coatings.items():
        materials[key]=dict(name=label,color_srgb=[int(color[i:i+2],16)/255 for i in (0,2,4)],roughness=rough,metalness=metal)
    art["material_families"]={k:("brushed" if k=="work_alloy" else "powder") for k in coatings}
    removed={"Cast battery and drive enclosure","Driver filter panel","Angled filtered ventilation","Replaceable rub strip",
           "Shortened shoulder casting","Hollow die-cast lower arm","Access cover gasket","Powder-coated access cover",
           "Countersunk cover screw","Encased motor supply","Cable keeper","Lateral sealed deck return","Wrist end cover",
           "Forward controller plenum","Front removable sealed lid","Front drawer access","Front drawer gasket",
           "Quarter turn inset","Flush optical scanner","Optical window ring","Polarized dark window","Enclosure maker mark",
           "Status diffuser","Wrist reducer"}
    art["instances"]=[i for i in art["instances"] if i["part"] not in removed]
    def add(link,name,key,mat,center=(0,0,0),scale=(1,1,1),axis="Y"):
        art["instances"].append(dict(link=link,part=name,geometry=key,material=mat,matrix=matrix(*center,scale,axis)))
    def screw(link,center,r,mat="iron"):
        add(link,"Captive service screw","servo_socket",mat,center,(r,.002,r))
    def seal(link,name,center,r,rin,width,mat):
        key=f"service-ring-{r}-{rin}-{width}"
        h=width/2; chamfer=min(.001,h*.45)
        geometry.setdefault(key,radial([(-h,rin),(-h,r-chamfer),(-h+chamfer,r),(h-chamfer,r),(h,r-chamfer),(h,rin),(-h,rin)],64))
        add(link,name,key,mat,center)
    geometry["work-base"]=shell_rings([(.021,.146,.227,.039,.041),(.045,.169,.245,.051,.049),
                                       (.087,.188,.269,.045,.050),(.145,.190,.268,.036,.040),
                                       (.203,.180,.252,.044,.045),(.226,.157,.232,.040,.047)])
    add("body","Deep-drawn drive cradle","work-base","work_graphite")
    geometry["visor"]=optical_band()
    add("body","Continuous recessed instrumentation bay","visor","work_iron")
    for y in [-.047,.047]:
        for part,key,x,r,thick in (("Counterbored optic housing","work_iron",.1965,.026,.004),
                                    ("Cut optical bezel","work_alloy",.199,.022,.002),
                                    ("Recessed dust seal","charcoal",.2005,.0198,.002),
                                    ("Coated instrument window","glass",.2012,.017,.0015)):
            add("body",part,"round_boss",key,(x,y,.218),(r,thick,r),"X")
    # Stepped bumper: two replaceable elastomer blocks protect the optical band.
    for sign in (1,-1):
        key="impact-"+str(sign)
        geometry[key]=folded_cover([(.083,.144,.198,.134,.160),(.109,.145,.200,.134,.162),
                                    (.173,.137,.192,.129,.161),(.220,.123,.166,.128,.154)],sign)
        add("body","Split replaceable front stop",key,"charcoal")
    upper_cover=[(-.183,.205),(-.170,.301),(-.139,.335),(-.087,.328),(-.026,.286),(.098,.253),
                 (.162,.210),(.145,.159),(.054,.146),(-.101,.155)]
    access=[(-.143,.208),(-.119,.272),(-.077,.274),(.050,.237),(.110,.203),(.089,.179),(-.088,.178)]
    for sign,side in ((1,"l"),(-1,"r")):
        upper,lower,wrist="upper_"+side,"lower_"+side,"wrist_"+side
        plate="shoulder-drive-"+side
        lid="swept-shoulder-hood-"+side
        geometry[lid]=folded_cover([(.003,-.117,.203,.213,.339),(.054,-.133,.204,.215,.342),
                                    (.133,-.124,.200,.220,.336),(.163,-.073,.194,.228,.327),
                                    (.217,-.069,.185,.225,.321),(.236,-.104,.173,.222,.316),
                                    (.252,-.131,.149,.216,.308),(.265,-.135,.126,.209,.287)],sign)
        add("body","Pressed shoulder cowl",lid,"work_cream")
        slot="lamp-"+side
        geometry[slot]=folded_cover([(.125,.182,.191,.238,.246),(.167,.177,.189,.237,.245),
                                     (.195,.166,.180,.233,.241)],sign)
        add("body","Flank position lamp",slot,"indicator")
        wrist_cover="wrist-cover-"+side
        geometry[wrist_cover]=molded_arm(.064,0,[(0,.021,.021,.020,0),(.26,.031,.026,.025,0),
            (.72,.030,.025,.025,0),(.97,.021,.017,.020,0)])
        add(wrist,"Cast wrist motor housing",wrist_cover,"work_cream")
        geometry[plate]=side_cover(upper_cover,sign,.238,.268)
        add("body","Shoulder gearbox outer fairing",plate,"work_cream")
        panel="motor-inset-"+side
        geometry[panel]=side_cover(access,sign,.268,.274)
        add("body","Rebated lower drive panel",panel,"work_graphite")
        cap="thumb-pull-"+side
        geometry[cap]=side_cover([(-.061,.220),(-.040,.239),(.041,.217),(.060,.203),(.048,.192),(-.050,.204)],sign,.274,.280)
        add("body","Orange inspection latch",cap,"work_copper")
        for x,z in ((-.110,.254),(.083,.204),(-.099,.191)):
            screw("body",(x,sign*.275,z),.0036,"work_alloy")
        # Fixed cap is outboard of the yoke. The outer yoke cheeks and journal
        # rotate on the actual lower pivot beneath the well in the service deck.
        seal("body","Lower shoulder reduction seal",(-.120,sign*.270,.205),.035,.026,.005,"work_iron")
        seal("body","Lower shoulder face ring",(-.120,sign*.273,.205),.027,.018,.003,"work_alloy")
        add("body","Reduction end cap","round_boss","work_graphite",(-.120,sign*.275,.205),(.017,.003,.017))
        for link,prefix,width in ((upper,"shoulder",.025),(lower,"forearm",.022)):
            dx,_,dz=art["joints"][link]["distal_m"]
            high=.042 if link==upper else .045
            sections=[(.04,.028,.031,width*.75,0),(.12,high,.038,width,0),(.28,high*1.03,.036,width,0),
                      (.65,high*.63,.023,width*.87,0),(.86,.025,.022,width*.84,0),(.95,.024,.020,width*.67,0)]
            key="enamel-"+link;geometry[key]=molded_arm(dx,dz,sections)
            add(link,"Tapered "+prefix+" motor casting",key,"work_cream")
            # The removable conduit skin bulges gradually out of the parent
            # casting and closes before either bearing service circle.
            key="channel-"+link
            geometry[key]=molded_arm(dx,dz,[(.16,.015,.013,.002,width*.96),(.23,.025,.018,.005,width),
                                      (.43,.020,.012,.006,width*.98),(.72,.010,.008,.004,width*.84),
                                      (.80,.006,.004,.002,width*.80)],sign)
            add(link,"Dark harness channel",key,"work_graphite")
            for t in (.25,.70):
                screw(link,(t*dx,sign*(width*(1 if t<.5 else .85)+.0055),t*dz),.0025,"work_alloy")
        for link,rad,lip,offset in ((upper,.034,.025,.040),(lower,.033,.025,.032)):
            seal(link,"Removable rotary cartridge ring",(0,sign*offset,0),rad,lip,.003,"work_iron")
            seal(link,"Service indicator bezel",(0,sign*(offset+.002),0),lip,.019,.003,"work_alloy")
        key="wrist-shield-"+side
        geometry[key]=side_cover([(-.014,-.020),(-.014,.016),(.008,.029),(.044,.029),(.056,.011),
                                  (.048,-.013),(.008,-.023)],sign,.0257,.0307)
        add(wrist,"Wrist drive cover",key,"work_cream")
        screw(wrist,(.011,sign*.031,0),.0028)
        for i in art["instances"]:
            if i["link"]=="riser_"+side and i["part"]=="Forked yoke cheek":i["material"]="work_graphite"
    used={i["geometry"] for i in art["instances"]}
    art["geometry"]={k:v for k,v in geometry.items() if k in used}
    assert {i["link"] for i in art["instances"]}==set(current)-{"floor","receiver"}
    frames=[json.loads(line) for line in gzip.decompress((SOURCE/"frames.ndjson.gz").read_bytes()).splitlines()]
    assert all(f["session_id"]==record["run_id"] for f in frames)
    gaps=[]
    for f in frames:
        poses=dict(zip(f["links"],f["poses"],strict=True))
        for hinge in art["deck_hinges"].values():
            gaps.append(math.dist(from_local(poses[hinge["parent"]],hinge["parent_pivot_xyz_m"]),
                                  from_local(poses[hinge["child"]],hinge["child_pivot_xyz_m"])))
    assert max(gaps)<1e-5
    art.update(run_id=record["run_id"],source_world_sha256=geom["world_sha256"],source_poses_sha256=sha(SOURCE/"frames.ndjson.gz"),
               source_geometry_sha256=sha(SOURCE/"geometry.json"),source_receipt_sha256=sha(SOURCE/"receipt.json"),
               source_mesh_sha256=sha(old),decision_owner=record["mode"],hand_owner="Gazebo host finite joint-effort control",
               registration=dict(frames=len(frames),physical_links=len(current),optical_groups=len(current)-2,
                                 maximum_shoulder_hinge_separation_m=max(gaps)))
    for path in (Path(__file__), ROOT/"operator_ui/bake_linear_scout.py",ROOT/"operator_ui/check_shoulder_bearings.py"):
        art["sources_sha256_lf"][path.relative_to(ROOT).as_posix()]=source_sha256(path)
    return art


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path,default=OUTPUT)
    parser.add_argument("--check",action="store_true")
    args=parser.parse_args();body=bake()
    if args.check:
        actual=json.loads(gzip.decompress(args.out.read_bytes()))
        assert actual==body, "Workcell assembly differs from measured source and recipe."
    else:
        args.out.parent.mkdir(parents=True,exist_ok=True)
        args.out.write_bytes(gzip.compress(json.dumps(body,sort_keys=True,separators=(",",":"),allow_nan=False).encode(),mtime=0))
    print(body["run_id"],body["registration"],sha(args.out))
